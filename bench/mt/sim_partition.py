#!/usr/bin/env python3
"""Replay candidate contiguous slice partitions against a recorded MT trace.

Model per settle phase (one settle call in the frozen model):

* groups run in ascending id order inside their slice;
* a same-slice activation is absorbed in the same pass;
* a cross-slice activation is absorbed in the same pass only if the producer
  finishes before the consumer slice reaches the target group ("optimistic",
  the model in MT-PROGRAM section 4.6); the strict variant defers every
  cross-slice activation to the next pass, which is what a drain-at-pass-start
  inbox does without per-group polling;
* each pass is one barrier; the phase ends when no group is active.

Wall model: n_cycles * (serial pre+commit ns) + barriers * barrier ns
            + 0.1441 ns * sum over passes of the slowest slice's active ops.

Usage:
  python3 bench/mt/sim_partition.py --dag bench/results/mt/dag.json \
      --full-trace out/mt/trace_full_count.bin \
      --prefix-trace out/mt/trace_prefix_200k.bin \
      --out bench/results/mt/partition_sim.json [--all-cycles] [--sample 20000]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from trace_active import read_trace  # noqa: E402

WORD = 8
OP_NS = 0.1441
SERIAL_NS = 452.0
DEFAULT_BARRIER_NS = {"2": 100.0, "4": 220.0, "8": 420.0}
BASELINE_WALL = 6.111


def word_boundaries(n, t, weights, cap=None, cross=None):
    n_words = (n + WORD - 1) // WORD
    w = np.asarray(weights, dtype=np.float64)
    ww = np.array([w[i * WORD:(i + 1) * WORD].sum()
                   for i in range(n_words)])
    if cross is None:
        inf = float("inf")
        dp = [[inf] * (n_words + 1) for _ in range(t + 1)]
        cut = [[0] * (n_words + 1) for _ in range(t + 1)]
        dp[0][0] = 0.0
        for k in range(1, t + 1):
            for i in range(k, n_words + 1):
                seg = 0.0
                for j in range(i - 1, k - 2, -1):
                    seg += ww[j]
                    val = max(dp[k - 1][j], seg)
                    if val < dp[k][i]:
                        dp[k][i] = val
                        cut[k][i] = j
        bounds = [n_words]
        i = n_words
        for k in range(t, 0, -1):
            i = cut[k][i]
            bounds.append(i)
        bounds = list(reversed(bounds))
        ranges = [(a * WORD, min(n, b * WORD))
                  for a, b in zip(bounds, bounds[1:])]
        loads = [float(ww[a:b].sum()) for a, b in zip(bounds, bounds[1:])]
        return ranges, loads, None

    cs = np.asarray(cross, dtype=np.float64)

    def seg_cross(a, b):
        lo, hi = a * WORD, min(n, b * WORD)
        return float(cs[lo:hi].sum())

    inf = float("inf")
    dp = [[inf] * (n_words + 1) for _ in range(t + 1)]
    cut = [[0] * (n_words + 1) for _ in range(t + 1)]
    dp[0][0] = 0.0
    for k in range(1, t + 1):
        for i in range(k, n_words + 1):
            seg = 0.0
            for j in range(i - 1, k - 2, -1):
                seg += ww[j]
                if cap is not None and seg > cap:
                    break
                val = dp[k - 1][j] + seg_cross(j, i)
                if val < dp[k][i]:
                    dp[k][i] = val
                    cut[k][i] = j
    if dp[t][n_words] == inf:
        return None
    bounds = [n_words]
    i = n_words
    for k in range(t, 0, -1):
        i = cut[k][i]
        bounds.append(i)
    bounds = list(reversed(bounds))
    ranges = [(a * WORD, min(n, b * WORD))
              for a, b in zip(bounds, bounds[1:])]
    loads = [float(ww[a:b].sum()) for a, b in zip(bounds, bounds[1:])]
    total_cross = sum(seg_cross(a, b) for a, b in zip(bounds, bounds[1:]))
    return ranges, loads, total_cross


def equal_word_ranges(n, t):
    n_words = (n + WORD - 1) // WORD
    base = n_words // t
    extra = n_words % t
    out = []
    start = 0
    for q in range(t):
        take = base + (1 if q < extra else 0)
        out.append((start * WORD, min(n, (start + take) * WORD)))
        start += take
    return out


def slice_map(ranges, n):
    s = np.empty(n, dtype=np.int32)
    for q, (lo, hi) in enumerate(ranges):
        s[lo:hi] = q
    return s


def record_edges(tr, rec):
    lo, hi = int(tr.edge_off[rec]), int(tr.edge_off[rec + 1])
    src = tr.edge_src[lo:hi].astype(np.int32)
    dst = tr.edge_dst[lo:hi].astype(np.int32)
    if src.size > 1 and np.any(src[1:] < src[:-1]):
        order = np.argsort(src, kind="stable")
        src = src[order]
        dst = dst[order]
    return src, dst


def replay_phase(seed, src, dst, sl, ops, t_count, optimistic):
    n = ops.size
    active = seed.copy()
    deferred = np.zeros(n, dtype=bool)
    used = np.zeros(src.size, dtype=bool)
    ptr = np.zeros(n + 1, dtype=np.int32)
    np.add.at(ptr, src + 1, 1)
    np.cumsum(ptr, out=ptr)
    passes = 0
    cross_total = 0
    pass_work = []
    while True:
        act = active | deferred
        if not act.any():
            break
        passes += 1
        deferred = np.zeros(n, dtype=bool)
        t = np.zeros(t_count, dtype=np.int64)
        work = np.zeros(t_count, dtype=np.int64)
        pend: dict[int, int] = {}
        mask = act.copy()
        mask[src] = True
        mask[dst] = True
        for g in np.flatnonzero(mask):
            q = sl[g]
            if not act[g]:
                deliver = pend.get(int(g))
                if deliver is not None and deliver <= t[q]:
                    act[g] = True
                else:
                    continue
            start = t[q]
            t[q] = start + ops[g]
            work[q] += ops[g]
            for e in range(ptr[g], ptr[g + 1]):
                if used[e]:
                    continue
                used[e] = True
                d = int(dst[e])
                if sl[d] == q:
                    act[d] = True
                else:
                    cross_total += 1
                    if optimistic:
                        prev = pend.get(d)
                        if prev is None or start + ops[g] < prev:
                            pend[d] = start + ops[g]
                    else:
                        deferred[d] = True
        if optimistic:
            for d, deliver in pend.items():
                if not act[d]:
                    deferred[d] = True
        active = deferred
        pass_work.append(work)
    return passes, cross_total, pass_work


def phase_arrays(tr, rec):
    seed = np.unpackbits(tr.seed.reshape(-1, tr.n_words)[rec],
                         bitorder="little")[: tr.n_groups].astype(bool)
    src, dst = record_edges(tr, rec)
    return seed, src, dst


def critical_path(seed, src, dst, ops):
    pred: dict[int, list[int]] = {}
    for a, b in zip(dst, src):
        pred.setdefault(int(a), []).append(int(b))
    cp = np.zeros(ops.size, dtype=np.int64)
    best = 0
    mask = seed.copy()
    mask[src] = True
    mask[dst] = True
    for g in np.flatnonzero(mask):
        m = 0
        for p in pred.get(int(g), ()):
            if cp[p] > m:
                m = cp[p]
        cp[g] = m + ops[g]
        if cp[g] > best:
            best = cp[g]
    return int(best)


def pull_passes(seed, src, dst, sl, ops, n):
    """One evaluation per group; cross-slice edges cost one barrier.

    Returns (passes, work_per_pass_per_slice, cross_edges).  This is the
    upper bound for any "wait until every active predecessor is done" scheme.
    """
    incoming: dict[int, list[int]] = {}
    eval_set = set(np.flatnonzero(seed).tolist())
    eval_set.update(int(x) for x in dst)
    for a, b in zip(src, dst):
        incoming.setdefault(int(b), []).append(int(a))
    pass_of = np.full(n, -1, dtype=np.int32)
    for g in sorted(eval_set):
        base = 0
        for p in incoming.get(g, ()):
            if pass_of[p] >= 0:
                cand = int(pass_of[p]) + (1 if sl[p] != sl[g] else 0)
                if cand > base:
                    base = cand
        pass_of[g] = base
    npass = int(pass_of.max()) + 1 if eval_set else 0
    work = np.zeros((npass, sl.max() + 1 if sl.size else 1), dtype=np.int64)
    cross = 0
    for a, b in zip(src, dst):
        if sl[a] != sl[b]:
            cross += 1
    for g in eval_set:
        work[pass_of[g], sl[g]] += ops[g]
    return npass, work, cross


def gates_phase(seed, src, dst, sl, ops, cross_preds, n, t_count):
    """One-pass fine-grained wavefront: wait for static cross-slice producers.

    Optimistic bound: producer pass times ignore their own stalls.
    """
    active = seed.copy()
    active[src] = True
    active[dst] = True
    # eval set is the recorded closure; use the union of seeds and edge targets
    # (same set as the serial pass).
    acc = np.zeros(t_count, dtype=np.int64)
    pt = np.zeros(n, dtype=np.int64)
    for g in range(n):
        q = sl[g]
        pt[g] = acc[q]
        if active[g]:
            acc[q] += ops[g]
    cur = np.zeros(t_count, dtype=np.int64)
    for g in np.flatnonzero(active):
        q = sl[g]
        gate = 0
        for p in cross_preds.get(int(g), ()):
            if pt[p] > gate:
                gate = pt[p]
        start = cur[q] if cur[q] > gate else gate
        cur[q] = start + ops[g]
    return int(cur.max()) if t_count else 0, int(active.sum())


def summarize(tr, sl, ops, t_count, mode, cycles, with_cp=False,
              cross_preds=None):
    hist_pre = Counter()
    hist_post = Counter()
    cross_phase = []
    barrier_passes = 0
    work_per_pass_max = []
    imbalance = []
    cp_vals = []
    ideal_work = []
    cross_targets = []
    n = tr.n_groups
    for cyc in cycles:
        for phase_k in (0, 1):
            rec = int(cyc) * 2 + phase_k
            seed, src, dst = phase_arrays(tr, rec)
            if not seed.any() and src.size == 0:
                (hist_pre if phase_k == 0 else hist_post)["1"] += 1
                barrier_passes += 1
                continue
            if mode == "gates":
                ptime, _nact = gates_phase(seed, src, dst, sl, ops,
                                           cross_preds, n, t_count)
                p = 1
                work_max = ptime
                per_slice = np.zeros(t_count, dtype=np.int64)
                cross = 0
            elif mode == "pull":
                p, work, cross = pull_passes(seed, src, dst, sl, ops, n)
                work_max = int(work.max(axis=1).sum()) if work.size else 0
                per_slice = work.sum(axis=0)
            else:
                p, cross, pass_work = replay_phase(
                    seed, src, dst, sl, ops, t_count, mode == "optimistic")
                work_max = sum(int(wq.max()) for wq in pass_work)
                per_slice = np.zeros(t_count, dtype=np.int64)
                for wq in pass_work:
                    per_slice += wq
            (hist_pre if phase_k == 0 else hist_post)[str(p)] += 1
            barrier_passes += p
            cross_phase.append(cross)
            if work_max:
                work_per_pass_max.append(work_max)
                if per_slice.sum() > 0:
                    imbalance.append(float(per_slice.max() /
                                           (per_slice.sum() / t_count)))
            if phase_k == 1:
                em = np.unpackbits(
                    tr.evalm.reshape(-1, tr.n_words)[rec],
                    bitorder="little")[:n].astype(bool)
                ideal_work.append(int(max(ops[em & (sl == q)].sum()
                                          for q in range(t_count))))
            if cross:
                cross_targets.append(int(np.unique(dst[sl[src] != sl[dst]]).size))
            if with_cp and phase_k == 1 and seed.any():
                cp_vals.append(critical_path(seed, src, dst, ops))
    return {
        "pass_hist_pre": dict(sorted(hist_pre.items())),
        "pass_hist_post": dict(sorted(hist_post.items())),
        "barrier_passes": barrier_passes,
        "cross_mean_per_phase": float(np.mean(cross_phase))
        if cross_phase else 0.0,
        "cross_p90_per_phase": float(np.percentile(cross_phase, 90))
        if cross_phase else 0.0,
        "cross_max_per_phase": int(max(cross_phase)) if cross_phase else 0,
        "cross_total": int(sum(cross_phase)),
        "work_slowest_slice_ops_per_cycle": float(
            np.mean(work_per_pass_max)) if work_per_pass_max else 0.0,
        "ideal_slowest_slice_ops_per_cycle": float(np.mean(ideal_work))
        if ideal_work else 0.0,
        "cross_target_groups_per_phase": float(np.mean(cross_targets))
        if cross_targets else 0.0,
        "imbalance_max_over_mean": float(np.mean(imbalance)) if imbalance else 0.0,
        "imbalance_p90": float(np.percentile(imbalance, 90)) if imbalance else 0.0,
        "critical_path_ops": {
            "mean": float(np.mean(cp_vals)) if cp_vals else 0.0,
            "p50": float(np.percentile(cp_vals, 50)) if cp_vals else 0.0,
            "p90": float(np.percentile(cp_vals, 90)) if cp_vals else 0.0,
            "max": int(max(cp_vals)) if cp_vals else 0,
        } if with_cp else None,
        "n_cycles": len(cycles),
    }


def predict(sim, n_cycles, barrier_ns):
    serial_ns = n_cycles * SERIAL_NS
    work_ns = sim["work_slowest_slice_ops_per_cycle"] * n_cycles * OP_NS
    barriers_per_cycle = sim["barrier_passes"] / sim["n_cycles"]
    barrier_s = barriers_per_cycle * n_cycles * barrier_ns / 1e9
    wall = (serial_ns + work_ns) / 1e9 + barrier_s
    return {
        "barrier_ns": barrier_ns,
        "barriers_per_cycle": barriers_per_cycle,
        "serial_s": serial_ns / 1e9,
        "work_s": work_ns / 1e9,
        "barrier_s": barrier_s,
        "predicted_wall_s": wall,
        "speedup_vs_t1": BASELINE_WALL / wall,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dag", type=Path, required=True)
    ap.add_argument("--full-trace", type=Path, required=True)
    ap.add_argument("--prefix-trace", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--sample", type=int, default=20000)
    ap.add_argument("--all-cycles", action="store_true")
    ap.add_argument("--first-program-cycle", type=int, default=3827)
    ap.add_argument("--barrier-ns", default=None,
                    help="JSON dict of thread count -> ns, or file path")
    args = ap.parse_args(argv)

    dag = json.loads(args.dag.read_text())
    n = dag["n_groups"]
    ops = np.asarray(dag["ops"], dtype=np.int64)
    full = read_trace(args.full_trace)
    pre = read_trace(args.prefix_trace, with_edges=True)

    barrier_ns = dict(DEFAULT_BARRIER_NS)
    if args.barrier_ns:
        raw = args.barrier_ns
        if Path(raw).is_file():
            raw = Path(raw).read_text()
        barrier_ns.update(json.loads(raw))

    ncy = full.cycles.size
    active_ops_g = full.eval_count.astype(np.float64) * ops / ncy
    pair = full.pair_count.astype(np.float64) / ncy
    out_w = pair.sum(axis=1)

    partitions = {}
    for t in (2, 4, 8):
        ranges, loads, _ = word_boundaries(n, t, ops.astype(np.float64))
        partitions[f"static_ops_t{t}"] = {"ranges": ranges, "ops": loads}
        ranges = equal_word_ranges(n, t)
        loads = [float(sum(ops[lo:hi])) for lo, hi in ranges]
        partitions[f"group_count_t{t}"] = {"ranges": ranges, "ops": loads}
        total_active = active_ops_g.sum()
        cap = 1.05 * total_active / t
        res = None
        for _try in range(20):
            res = word_boundaries(n, t, active_ops_g, cap=cap, cross=out_w)
            if res is not None:
                break
            cap *= 1.10
        ranges, loads, cross = res
        partitions[f"active_bal_t{t}"] = {
            "ranges": ranges,
            "active_ops": loads,
            "cross_weight": cross,
            "cap": cap,
        }

    program = np.arange(args.first_program_cycle, pre.cycles.size)
    if args.all_cycles:
        cycles = program
    else:
        step = max(1, program.size // args.sample)
        cycles = program[::step][: args.sample]

    results = {}
    for name, part in partitions.items():
        t = int(name.rsplit("_t", 1)[1])
        sl = slice_map(part["ranges"], n)
        cross_preds = {}
        for a, b in dag["value_edge_list"]:
            if sl[a] != sl[b]:
                cross_preds.setdefault(int(b), []).append(int(a))
        for mode in ("optimistic", "defer", "pull", "gates"):
            key = f"{name}:{mode}"
            sim = summarize(pre, sl, ops, t, mode, cycles,
                            with_cp=(t == 4 and mode == "optimistic"),
                            cross_preds=cross_preds)
            sim["ranges"] = part["ranges"]
            sim["slice_static_ops"] = [int(sum(ops[lo:hi]))
                                       for lo, hi in part["ranges"]]
            sim["slice_active_ops"] = [
                float(active_ops_g[lo:hi].sum()) for lo, hi in part["ranges"]]
            sim["prediction"] = predict(sim, full.cycles.size,
                                        barrier_ns[str(t)])
            results[key] = sim

    doc = {
        "n_groups": n,
        "sampled_cycles": len(cycles),
        "sample_first": int(cycles[0]) if len(cycles) else None,
        "params": {"op_ns": OP_NS, "serial_ns": SERIAL_NS,
                   "barrier_ns": barrier_ns,
                   "baseline_wall_s": BASELINE_WALL},
        "partitions": {k: {kk: vv for kk, vv in v.items() if kk != "ranges"}
                       for k, v in partitions.items()},
        "results": results,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n")
    for key, sim in results.items():
        pred = sim["prediction"]
        print(f"{key:26s} post={sim['pass_hist_post']} "
              f"cross/cyc={sim['cross_mean_per_phase']:7.1f} "
              f"workops={sim['work_slowest_slice_ops_per_cycle']:8.0f} "
              f"imb={sim['imbalance_max_over_mean']:5.2f} "
              f"wall={pred['predicted_wall_s']:5.2f}s "
              f"speedup={pred['speedup_vs_t1']:4.2f}x")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
