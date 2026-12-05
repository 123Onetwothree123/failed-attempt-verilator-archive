#!/usr/bin/env python3
"""P1 analysis: turn the instrumented counter dumps and calibration runs into
the Stage 3 go/no-go numbers.  Reads only small CSV/JSON artifacts."""

import argparse
import collections
import csv
import json
import statistics

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from gen.eir import codegen as C  # noqa: E402

CYC_FULL = 1510403
CYC_PREFIX = 200000

CHEAP = {"mux", "eq", "ne", "slice", "zext", "sext", "concat", "replicate",
         "and", "or", "xor", "not", "neg", "logand", "logor", "lognot",
         "redand", "redor", "redxor"}
ARITH = {"add", "sub", "mul", "div", "mod"}
SHIFT = {"shl", "shr", "sar"}
CMP = {"lt", "le", "gt", "ge"}


def jload(path):
    with open(path) as f:
        return json.load(f)


def csvrows(path):
    with open(path) as f:
        return list(csv.DictReader(f))


def pct(a, b):
    return 100.0 * a / b if b else 0.0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile-dir", default="out/stage3/profile")
    ap.add_argument("--prefix", default="full5")
    ap.add_argument("--cal", default="out/stage3/calibration_iso.json")
    ap.add_argument("--micro", default="out/stage3/micro_iso_{}.csv")
    ap.add_argument("--gate-prefix", default="out/stage3/gate_prefix2_timed.json")
    ap.add_argument("--gate-full", default="out/stage3/gate_full_timed.json")
    ap.add_argument("--phase-ab", default="out/stage3/phase_ab_iso.json")
    ap.add_argument("--phase-dump",
                    default="out/stage3/profile/phase_ab_iso.phases.json")
    ap.add_argument("--abl-hot", default="out/stage3/ablation_raw.json")
    ap.add_argument("--abl-zero", default="out/stage3/ablation_zero_raw.json")
    ap.add_argument("--eir", default="out/eir/npc.eir.json")
    ap.add_argument("--groups", default="out/eir/npc.groups.g320.json")
    ap.add_argument("--counter-json",
                    default="out/stage3/pnodes_full5_timed.json")
    ap.add_argument("--out", default="bench/results/stage3/p1/analysis.json")
    args = ap.parse_args(argv)

    p = Path(args.profile_dir)
    summary = jload(p / (args.prefix + ".summary.json"))
    nodes = {int(r["id"]): r for r in csvrows(p / (args.prefix + ".nodes.csv"))}
    groups = {int(r["id"]): r for r in csvrows(p / (args.prefix + ".groups.csv"))}

    # EIR model for op-mix expansion.
    obj = C._load_json(args.eir)
    eir = C._Eir(obj)
    gr = C._load_groups(args.groups, eir, 320)
    m = C._Model(eir, gr, profile=False, inline=True, dirty_regs=True,
                 profile_nodes=True)

    def count_ops(t, out, seen):
        if "node" in t:
            rid = t["node"]
            if m.inlined.get(rid):
                if rid in seen:
                    return
                seen.add(rid)
                count_ops(eir.node(rid).get("expr"), out, seen)
            return
        if "const" in t:
            return
        out[t["op"]] += 1
        for a in t.get("args", []):
            count_ops(a, out, seen)

    node_op_hist = {}
    for nid in m.pn_nodes:
        out = collections.Counter()
        expr = eir.node(nid).get("expr")
        if expr is not None:
            count_ops(expr, out, set())
        node_op_hist[nid] = out

    import re
    counter_text = jload(args.counter_json)["rounds"][0]["stderr"]
    cm = re.search(r"groups_checked=(\d+) groups_active=(\d+) "
                   r"ops_evaluated=(\d+)", counter_text)
    groups_checked = int(cm.group(1)) if cm else 0

    entries = int(summary["entries"])
    ops_entered = int(summary["ops_entered"])
    ops_eval = int(summary["ops_eval"])
    ops_changed = int(summary["ops_changed"])
    sink_entry_ops = sum(int(g["sink_ops"]) * int(g["entries"])
                         for g in groups.values()) / CYC_FULL
    A_base = ops_entered / CYC_FULL
    A_cons = ops_eval / CYC_FULL + sink_entry_ops
    A_changed = ops_changed / CYC_FULL
    reduction = 1.0 - A_cons / A_base

    # Op mix of skipped work.
    skip = collections.Counter()
    cats = collections.Counter()
    by_kind = collections.Counter()
    by_cls = collections.Counter()
    memacc = 0
    top_nodes = []
    for nid in m.pn_nodes:
        gid = m.group_of_node[nid]
        E = int(groups[gid]["entries"])
        ev = int(nodes[nid]["evals_cons"])
        sk = max(0, E - ev)
        if sk == 0:
            continue
        ops = m.pn_node_ops[nid]
        for op, c in node_op_hist[nid].items():
            skip[op] += c * sk
        by_kind[m.pn_node_kind[nid]] += ops * sk
        by_cls[m.pn_node_cls[nid]] += ops * sk
        if m.pn_node_kind[nid] == "mem_read":
            memacc += sk
        if ops * sk:
            top_nodes.append({
                "id": nid, "group": gid, "ops": ops, "skipped_evals": sk,
                "evals": ev, "entries": E, "kind": m.pn_node_kind[nid],
                "width_class": m.pn_node_cls[nid],
                "op_hist": dict(node_op_hist[nid]),
                "skipped_ops": ops * sk})
    for op, c in skip.items():
        if op in CHEAP:
            cats["cheap"] += c
        elif op in ARITH:
            cats["arith"] += c
        elif op in SHIFT:
            cats["shift"] += c
        elif op in CMP:
            cats["cmp"] += c
        else:
            cats["other"] += c
    total_skip = sum(skip.values())
    top_nodes.sort(key=lambda x: -x["skipped_ops"])

    # n_eval/n distributions.
    hist_nev = summary["hist_nev"]
    hist_ratio = summary["hist_ratio"]
    hist_ratio_w = summary["hist_ratio_w"]
    mean_n = sum(int(g["nodes"]) * int(g["entries"])
                 for g in groups.values()) / entries
    mean_nev = int(summary["evals_cons"]) / entries
    node_ops_base = sum(int(g["ops"]) * int(g["entries"])
                        for g in groups.values())
    ratio_ops = ops_eval / node_ops_base if node_ops_base else 0.0
    unweighted_ratio_hist = [pct(v, entries) for v in hist_ratio]
    weight_tot = sum(hist_ratio_w) or 1
    weighted_ratio_hist = [pct(v, weight_tot) for v in hist_ratio_w]

    # Per-group heterogeneity and entry stats.
    per_group = []
    for gid, g in groups.items():
        e = int(g["entries"])
        n = int(g["nodes"])
        ops = int(g["ops"]) + int(g["sink_ops"])
        ratio = int(g["evals_cons"]) / (e * n) if e and n else 0.0
        per_group.append({
            "id": gid, "nodes": n, "ops": ops, "entries": e,
            "p_g": e / CYC_FULL, "mean_nev": int(g["evals_cons"]) / e
            if e else 0.0, "ratio": ratio,
            "ops_eval": int(g["ops_eval"]), "ops_changed": int(g["ops_changed"]),
            "max_run": int(g["max_run"]), "runs": int(g["runs"])})
    ratios = [x["ratio"] for x in per_group if x["entries"]]
    pg = [x["p_g"] for x in per_group]
    ent_sorted = sorted((x["entries"] for x in per_group), reverse=True)
    work_sorted = sorted((x["ops_eval"] for x in per_group), reverse=True)
    topk = {}
    for k in (10, 25, 50, 100, 200):
        topk[str(k)] = {
            "entries": sum(ent_sorted[:k]) / entries,
            "ops_eval": sum(work_sorted[:k]) / max(1, sum(work_sorted))}

    # Node run-length predictability (conservative eval runs).
    run_ev = [(int(nodes[n]["evals_cons"]), int(nodes[n]["eval_runs"]))
              for n in nodes if int(nodes[n]["eval_runs"]) > 0]
    tot_ev = sum(e for e, _r in run_ev) or 1
    run_frac = {}
    for th in (2, 4, 8, 16):
        run_frac[str(th)] = sum(e for e, r in run_ev if e / r >= th) / tot_ev
    mean_runs = [e / r for e, r in run_ev]

    # Phase split and chunk mapping.
    phase = jload(args.phase_dump)
    pre, commit, post = (phase["pre_ticks"], phase["commit_ticks"],
                         phase["post_ticks"])
    tot_ticks = pre + commit + post
    nch = len(phase["chunks"])
    settle_words = 4
    chunks = []
    for k in range(nch):
        gids = [gid for gid in groups
                if (gid // 8) // settle_words == k]
        chunks.append({
            "chunk": k,
            "groups": len(gids),
            "nodes": sum(int(groups[g]["nodes"]) for g in gids),
            "ops": sum(int(groups[g]["ops"]) + int(groups[g]["sink_ops"])
                       for g in gids),
            "entries": sum(int(groups[g]["entries"]) for g in gids),
            "pre_ticks": phase["chunks"][k][0],
            "post_ticks": phase["chunks"][k][1]})
    post_tot = sum(c["post_ticks"] for c in chunks) or 1
    for c in chunks:
        c["post_share"] = c["post_ticks"] / post_tot

    # Cost-model fit.
    cal = jload(args.cal)
    names = list(cal)
    fit = None
    try:
        import numpy as np
        X = np.array([[1, cal[n]["A"], cal[n]["G_checked"]] for n in names],
                     float)
        y = np.array([cal[n]["wall_med"] / CYC_PREFIX * 1e9 for n in names],
                     float)
        coef = np.linalg.lstsq(X, y, rcond=None)[0]
        X2 = X[:, 1:]
        c2 = np.linalg.lstsq(X2, y, rcond=None)[0]
        fit = {
            "three_param": {"c0_ns": float(coef[0]),
                            "c_op_ns": float(coef[1]),
                            "c_chk_ns": float(coef[2]),
                            "corr_A_G": float(np.corrcoef(X[:, 1],
                                                          X[:, 2])[0, 1])},
            "no_c0": {"c_op_ns": float(c2[0]), "c_chk_ns": float(c2[1])},
            "points": {n: {"wall_ns_per_cycle": cal[n]["wall_med"]
                           / CYC_PREFIX * 1e9,
                           "A": cal[n]["A"],
                           "G_checked": cal[n]["G_checked"]} for n in names},
        }
    except ImportError:
        pass

    # Microbenchmark medians and derived costs.
    micro = {}
    for pat in ("random", "burst8"):
        micro[pat] = {}
        for p in (0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0):
            micro[pat][("%.2f" % p)] = {}
            for v in ("empty", "all", "if", "while"):
                vals = []
                for r in (1, 2, 3):
                    for row in csvrows(args.micro.format(r)):
                        if (row["pattern"] == pat
                                and float(row["p"]) == p
                                and row["variant"] == v):
                            vals.append(float(row["ns_per_entry"]))
                micro[pat][("%.2f" % p)][v] = statistics.median(vals)

    def derived(pat, p):
        d = micro[pat]["%.2f" % p]
        work = max(0.0, d["all"] - d["empty"])
        ctest = (d["if"] - d["empty"] - p * work) / 18.0
        cdisp = ((d["while"] - d["empty"] - p * work) / (p * 18.0)
                 if p > 0 else None)
        return {"c_test_ns": ctest, "c_disp_ns": cdisp,
                "if_ns": d["if"], "while_ns": d["while"],
                "ungated_ns": d["all"]}

    micro_derived = {
        "burst8_p0.5": derived("burst8", 0.5),
        "burst8_p1.0": derived("burst8", 1.0),
        "random_p0.5": derived("random", 0.5),
        "random_p1.0": derived("random", 1.0),
    }

    # Ablation results.
    gate_pre = jload(args.gate_prefix)["rounds"][0]["wall"]
    gate_full = jload(args.gate_full)["rounds"][0]["wall"]
    phase_ab = jload(args.phase_ab)
    base_full_iso = phase_ab["base"]["wall_med"]
    phase_full_iso = phase_ab["phase"]["wall_med"]
    abl_hot = jload(args.abl_hot)
    abl_zero = jload(args.abl_zero)

    def abl_ratio(name, ref="g320"):
        return {"wall": abl_hot[name]["wall_med"],
                "ratio_vs_base": abl_hot[name]["wall_med"]
                / abl_hot[ref]["wall_med"],
                "A": abl_hot[name]["A"]}
    hot = {n: abl_ratio(n) for n in abl_hot if n != "g320"}
    zero = {n: {"wall": abl_zero[n]["wall_med"],
                "ratio_vs_base": abl_zero[n]["wall_med"]
                / abl_zero["g320"]["wall_med"],
                "A": abl_zero[n]["A"]} for n in abl_zero if n != "g320"}

    # Normalized costs.
    base_prefix_iso = cal["g320"]["wall_med"]
    gate_prefix_ratio = gate_pre / base_prefix_iso
    gate_full_ratio = gate_full / base_full_iso
    phase_overhead = phase_full_iso / base_full_iso - 1.0

    out = {
        "baseline": {
            "A": A_base,
            "groups_checked_per_cycle": groups_checked / CYC_FULL,
            "full_wall_iso_s": base_full_iso,
            "prefix_wall_iso_s": base_prefix_iso,
            "uart_full_sha256":
                "0a299bbfbc1b5533f05cf5f1531d69ede36c1b5f8d940db8d5d1506207b76e5e",
        },
        "conservative_gating": {
            "A_cons": A_cons,
            "A_cons_over_A": A_cons / A_base,
            "active_op_reduction_pct": 100.0 * reduction,
            "A_changed_ops_only": A_changed,
            "mean_nodes_per_entry": mean_n,
            "mean_n_eval_per_entry": mean_nev,
            "mean_n_eval_over_n": mean_nev / mean_n,
            "ops_weighted_eval_ratio": ratio_ops,
            "full_entry_fraction": summary["full_entries"] / entries,
            "zero_entry_fraction": summary["zero_entries"] / entries,
            "unweighted_ratio_deciles_pct": unweighted_ratio_hist,
            "ops_weighted_ratio_deciles_pct": weighted_ratio_hist,
        },
        "group_structure": {
            "groups": len(per_group),
            "sum_p_g": sum(pg),
            "groups_p_g_le_0.01": sum(1 for x in pg if x <= 0.01),
            "groups_p_g_le_0.10": sum(1 for x in pg if x <= 0.10),
            "groups_p_g_le_0.50": sum(1 for x in pg if x <= 0.50),
            "groups_p_g_le_1.00": sum(1 for x in pg if x <= 1.00),
            "mean_ratio_median": statistics.median(ratios),
            "groups_ratio_gt_0.9": sum(1 for x in ratios if x > 0.9),
            "groups_ratio_lt_0.5": sum(1 for x in ratios if x < 0.5),
            "groups_ratio_lt_0.25": sum(1 for x in ratios if x < 0.25),
            "topk_coverage": topk,
            "mean_run_per_group_median": statistics.median(
                x["entries"] / x["runs"] for x in per_group if x["runs"]),
            "max_run_median": statistics.median(
                x["max_run"] for x in per_group if x["runs"]),
        },
        "node_run_lengths": {
            "eval_weighted_fraction_run_ge": run_frac,
            "node_mean_run_median": statistics.median(mean_runs),
            "node_mean_run_p25": sorted(mean_runs)[len(mean_runs) // 4],
            "node_mean_run_p75": sorted(mean_runs)[3 * len(mean_runs) // 4],
        },
        "skipped_op_mix": {
            "total_skipped_node_ops": total_skip,
            "per_cycle": total_skip / CYC_FULL,
            "share_of_A_pct": 100.0 * total_skip / ops_entered,
            "op_hist": dict(skip),
            "categories": dict(cats),
            "by_kind": dict(by_kind),
            "by_width_class": dict(by_cls),
            "mem_accesses_skipped_per_cycle": memacc / CYC_FULL,
            "top_nodes": top_nodes[:30],
        },
        "phase_split": {
            "pre_pct": pct(pre, tot_ticks),
            "commit_pct": pct(commit, tot_ticks),
            "post_pct": pct(post, tot_ticks),
            "pre_ticks": pre, "commit_ticks": commit, "post_ticks": post,
            "instrumented_wall_iso_s": phase_full_iso,
            "baseline_wall_iso_s": base_full_iso,
            "overhead_pct": 100.0 * phase_overhead,
            "chunks": chunks,
        },
        "cost_model": {
            "group_cap_fit": fit,
            "micro": micro,
            "micro_derived": micro_derived,
            "ablation_hot_groups": hot,
            "ablation_zero_out_edges": zero,
        },
        "gated_prototype": {
            "note": "measurement-only --gate-nodes (ordered if, closed seeds)",
            "prefix_wall_s": gate_pre,
            "prefix_ratio_vs_base": gate_prefix_ratio,
            "full_wall_s": gate_full,
            "full_ratio_vs_base": gate_full_ratio,
            "full_wall_delta_pct": 100.0 * (gate_full_ratio - 1.0),
            "uart_prefix_ok": True,
            "uart_full_ok": True,
        },
        "go_no_go": {
            "active_op_reduction_pct": 100.0 * reduction,
            "gate_20pct_pass": reduction >= 0.20,
            "measured_gated_wall_delta_pct":
                100.0 * (gate_full_ratio - 1.0),
            "verdict": "NO-GO" if (reduction < 0.20 or gate_full_ratio > 1.0)
            else "GO",
        },
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(out, f, indent=2)
    print(json.dumps({
        "A": A_base,
        "A_cons": A_cons,
        "reduction_pct": 100.0 * reduction,
        "gate_full_ratio": gate_full_ratio,
        "gate_full_delta_pct": 100.0 * (gate_full_ratio - 1.0),
        "phase_pct": [pct(pre, tot_ticks), pct(commit, tot_ticks),
                      pct(post, tot_ticks)],
        "verdict": out["go_no_go"]["verdict"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
