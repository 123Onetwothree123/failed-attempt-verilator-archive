#!/usr/bin/env python3
"""P16: per-cycle slice work for a group-level RepCut partition.

Reads the P16 cycle-mask trace (2 records per simulated cycle: pre, post) and,
for a group-level owner map, computes for every cycle the work of every
partition.  A partition runs a group when the original design ran that group
and the group is in the partition's replica set (its cone closure).

This is the activity-aware RepCut upper bound: one barrier per cycle, no
cross-slice field traffic, replicated boundary logic recomputed.
"""

from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

import numpy as np

from p16_repcut_feasibility import (Eir, build_anc_comb, cone_of,
                                    load_gcount, weighted)


def read_cmask(path):
    raw = Path(path).read_bytes()
    assert raw[:4] == b"P16M", raw[:4]
    ng, nw, ver = struct.unpack_from("<III", raw, 4)
    assert ver == 1
    off = 16
    nrec = (len(raw) - off) // nw
    assert (len(raw) - off) % nw == 0
    return ng, nw, np.frombuffer(raw, dtype=np.uint8, count=nrec * nw,
                                 offset=off).reshape(nrec, nw)


def group_cones(eir, anc, nid):
    """Group ids of the comb ancestors of landmark nid, plus its own group."""
    b = cone_of(eir, anc, nid)
    gs = {eir.group_of(nid)}
    while b:
        low = b & -b
        gs.add(eir.node_group[low.bit_length() - 1])
        b ^= low
    return frozenset(gs)


def greedy_groups(eir, gids, gcones, gw, P):
    """Balance-first greedy: minimise the resulting maximum slice load."""
    replica = [set() for _ in range(P)]
    load = [0.0] * P
    owner = {}
    order = sorted(gids, key=lambda g: -gw[g])
    for g in order:
        cone = gcones[g]
        nb = len(cone)
        best = None
        for p in range(P):
            new = 1.0 - len(cone & replica[p]) / nb if nb else 1.0
            marg = gw[g] * new
            after = list(load)
            after[p] += marg
            score = (max(after), sum(after), p)
            if best is None or score < best[0]:
                best = (score, p, marg)
        _, p, marg = best
        owner[g] = p
        load[p] += marg
        replica[p] |= cone
    return owner, replica


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--eir", default="out/eir/npc.eir.json")
    ap.add_argument("--groups", default="out/eir/npc.groups.g192.json")
    ap.add_argument("--gcount", default="out/p16/pp_stats.txt")
    ap.add_argument("--cmask", default="out/p16/cmask.bin")
    ap.add_argument("--out", default="bench/results/p16/cycle_work.json")
    ap.add_argument("--ns-per-op", type=float, default=0.1200)
    ap.add_argument("--ncycles", type=int, default=1514230)
    ap.add_argument("--chunk", type=int, default=100000)
    args = ap.parse_args(argv)

    eir = Eir(args.eir, args.groups)
    anc = build_anc_comb(eir)
    ng, nw, masks = read_cmask(args.cmask)
    assert ng == eir.ngroups, (ng, eir.ngroups)
    nrec = masks.shape[0]
    print("cmask: groups=%d words=%d records=%d (%.0f cycles)"
          % (ng, nw, nrec, nrec / 2))

    # sanity: total group executions must match the GCOUNT run
    gcount = load_gcount(args.gcount, eir.ngroups)
    total_evals = int(np.unpackbits(masks, axis=1).sum())
    print("group executions from mask=%d gcount sum=%d"
          % (total_evals, sum(gcount)))

    ops = np.zeros(ng, dtype=np.float64)
    for i in range(eir.n):
        ops[eir.node_group[i]] += eir.ops[i]
    for s in range(eir.nsink):
        ops[eir.sink_group[s]] += eir.sink_ops[s]
    print("sum group ops=%.0f F=%d" % (ops.sum(), sum(eir.ops)))

    act = np.array(gcount, dtype=np.float64) / args.ncycles
    gw = ops * act

    regs = [i for i in range(eir.n) if eir.kind[i] == "reg"]
    # groups that own at least one register, plus sink groups
    lg = sorted({eir.node_group[r] for r in regs}
                | {eir.sink_group[s] for s in range(eir.nsink)})
    print("landmark groups=%d of %d" % (len(lg), ng))
    gcones = {g: frozenset() for g in lg}
    for g in lg:
        s = set()
        for r in regs:
            if eir.node_group[r] == g:
                s |= group_cones(eir, anc, r)
        for si in range(eir.nsink):
            if eir.sink_group[si] == g:
                s |= group_cones(eir, anc, eir.n + si)
        gcones[g] = frozenset(s)

    def group_mask(owner):
        """mask[g] for every group, from reg ownership (group-level)."""
        mask = [0] * eir.n
        # comb nodes: forward walk, stop at regs
        for i in range(eir.n - 1, -1, -1):
            k = eir.kind[i]
            if k == "input":
                continue
            if k == "reg":
                mask[i] = 1 << owner[eir.node_group[i]]
                continue
            m = 0
            for c in eir.consumers[i]:
                if c < eir.n:
                    if eir.kind[c] == "reg":
                        m |= 1 << owner[eir.node_group[c]]
                    else:
                        m |= mask[c]
                else:
                    m |= 1 << owner[eir.sink_group[c - eir.n]]
            mask[i] = m
        gm = [0] * ng
        for i in range(eir.n):
            if eir.is_comb(i):
                gm[eir.node_group[i]] |= mask[i]
        # a group must run for its own regs / sinks
        for g, p in owner.items():
            gm[g] |= 1 << p
        for g in range(ng):
            if gm[g] == 0:
                gm[g] = 1
        return gm

    ncycles = nrec // 2
    out = {"ncycles": ncycles, "results": [], "total_ops": float(ops.sum())}
    t1_ops_per_cycle = float(act @ ops)
    print("activity-weighted ops/cycle=%.1f" % t1_ops_per_cycle)

    strategies = {}
    for P in (1, 2, 4, 8):
        if P == 1:
            strategies[(P, "trivial")] = {g: 0 for g in lg}
            continue
        owner, replica = greedy_groups(eir, lg, gcones, gw, P)
        strategies[(P, "greedy")] = dict(owner)
        # contiguous crops of landmark groups by id, balanced on cone work
        order = sorted(lg)
        cw = [sum(gw[x] for x in gcones[g]) for g in order]
        tot = sum(cw)
        p = 0
        acc = 0.0
        o2 = {}
        for gi, g in enumerate(order):
            o2[g] = p
            acc += cw[gi]
            if acc >= tot * (p + 1) / P and p < P - 1:
                p += 1
        strategies[(P, "contig")] = o2
        for K in (8, 16, 32, 64, 128):
            o3 = {}
            for g in lg:
                run = min(K - 1, g * K // ng)
                o3[g] = run % P
            strategies[(P, "blkcyc%d" % K)] = o3

    for (P, name), owner in sorted(strategies.items()):
        gm = group_mask(owner)
        rep_static = sum(ops[g] * (bin(gm[g]).count("1") - 1)
                         for g in range(ng))
        # replica weight vector per partition
        W = np.zeros((P, ng), dtype=np.float32)
        for g in range(ng):
            for p in range(P):
                if gm[g] >> p & 1:
                    W[p, g] = ops[g]
        slice_work_sum = np.zeros(P, dtype=np.float64)
        maxsum = 0.0
        mx_by_cycle = np.zeros(ncycles, dtype=np.float64)
        tot_by_cycle = np.zeros(ncycles, dtype=np.float64)
        for s in range(0, nrec, args.chunk):
            blk = np.unpackbits(masks[s:s + args.chunk], axis=1)
            blk = blk[:, :ng].astype(np.float32)
            work = blk @ W.T                    # (nrec_chunk, P)
            mx = work.max(axis=1)
            maxsum += float(mx.sum())
            slice_work_sum += work.sum(axis=0)
            base = s // 2
            ncy = len(mx) // 2
            mx_by_cycle[base:base + ncy] = (mx[0:2 * ncy:2]
                                            + mx[1:2 * ncy:2])
            tot_by_cycle[base:base + ncy] = (work[0:2 * ncy:2].sum(axis=1)
                                             + work[1:2 * ncy:2].sum(axis=1))

        # activity-weighted replication: sum over records of replicated work
        #   = sum_p slice_work_sum[p] - total active work  (per record)
        total_active = float((act @ ops) * ncycles)
        rep_active = (slice_work_sum.sum() - total_active) / total_active
        out["results"].append({
            "P": P, "strategy": name,
            "replication_static": rep_static / float(ops.sum()),
            "replication_active": rep_active,
            "slice_active_ops_per_cycle": [
                float(x / ncycles) for x in slice_work_sum],
            "mean_max_ops_per_cycle": maxsum / ncycles,
            "pred_speedup_98": (t1_ops_per_cycle * args.ns_per_op / 1000.0)
            / (maxsum / ncycles * args.ns_per_op / 1000.0 + 2 * 0.098),
            "pred_speedup_200": (t1_ops_per_cycle * args.ns_per_op / 1000.0)
            / (maxsum / ncycles * args.ns_per_op / 1000.0 + 2 * 0.200),
            "pred_speedup_300": (t1_ops_per_cycle * args.ns_per_op / 1000.0)
            / (maxsum / ncycles * args.ns_per_op / 1000.0 + 2 * 0.300),
            "pred_speedup_nobar": (t1_ops_per_cycle)
            / (maxsum / ncycles),
            "regs_per_slice": None,
            "max_over_total_p50": float(np.median(
                mx_by_cycle / np.maximum(tot_by_cycle, 1))),
            "max_over_total_p90": float(np.percentile(
                mx_by_cycle / np.maximum(tot_by_cycle, 1), 90)),
            "mean_total_ops_per_cycle": float(tot_by_cycle.mean()),
        })
        r = out["results"][-1]
        cnt = [0] * P
        for i in regs:
            cnt[owner[eir.node_group[i]]] += 1
        r["regs_per_slice"] = cnt

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    json.dump(out, open(args.out, "w"), indent=1)
    print("%-2s %-10s %5s %5s %8s %8s %7s %7s %7s %5s" % (
        "P", "strategy", "Rsta", "Ract", "meanmax", "maxslice", "x/nobar",
        "x/98", "x/200", "p90"))
    for r in out["results"]:
        print("%-2d %-10s %5.3f %5.3f %8.0f %8.0f %7.2f %7.2f %7.2f %5.2f" % (
            r["P"], r["strategy"], r["replication_static"],
            r["replication_active"], r["mean_max_ops_per_cycle"],
            max(r["slice_active_ops_per_cycle"]), r["pred_speedup_nobar"],
            r["pred_speedup_98"], r["pred_speedup_200"],
            r["max_over_total_p90"]))


if __name__ == "__main__":
    main()
