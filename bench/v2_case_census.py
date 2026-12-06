#!/usr/bin/env python3
"""V2 design census #2: case-decode chains and their switch/LUT opportunity.

A case chain is a mux tree

    mux(eq(x, c1), a1, mux(eq(x, c2), a2, ... mux(eq(x, cn), an, else)))

with one selector node x.  Each chain is counted once at its root; arms are
walked separately so nested chains are not double counted.  Reports static
size, arm kinds, and an expected executed-op saving for a C++ switch (one
indirect dispatch) or a constant table (one load).
Read-only.
"""

import argparse
import csv
import json
import os
from collections import Counter, defaultdict


def load(path):
    with open(path) as f:
        return json.load(f)


def tree_ops(t):
    if t is None or "node" in t or "const" in t:
        return 0
    return 1 + sum(tree_ops(a) for a in t.get("args", []))


def arm_kind(t):
    if t is None:
        return "none"
    if "const" in t:
        return "const"
    if "node" in t:
        return "node"
    if t.get("op") == "mux":
        return "mux"
    return "op"


def eq_const(t):
    if t is None or "op" not in t or t["op"] != "eq":
        return None
    a = t.get("args", [])
    if len(a) != 2:
        return None
    x, y = a
    if "node" in x and "const" in y:
        return x["node"]
    if "node" in y and "const" in x:
        return y["node"]
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--eir", default="out/eir/npc.eir.json")
    ap.add_argument("--groups", default="out/eir/npc.groups.g192.json")
    ap.add_argument("--groups-csv", default="")
    ap.add_argument("--cycles", type=float, default=1510403.0)
    ap.add_argument("--a", type=float, default=21549.0)
    ap.add_argument("--out", default="bench/results/v2/case.json")
    args = ap.parse_args()

    eir = load(args.eir)
    nodes = {n["id"]: n for n in eir["nodes"]}
    gr = load(args.groups)

    # eq node -> selector (materialized eq nodes can be chain selectors)
    eqsel = {}
    for n in eir["nodes"]:
        s = eq_const(n.get("expr"))
        if s is not None:
            eqsel[n["id"]] = s

    def select_of(t):
        s = eq_const(t)
        if s is not None:
            return s
        if t is not None and "node" in t:
            return eqsel.get(t["node"])
        return None

    chains = []  # (gid, [case const/None...], [arm kinds], selector)

    def walk(t, gid):
        if t is None or "node" in t or "const" in t:
            return
        if t.get("op") == "mux":
            a = t.get("args", [])
            if len(a) == 3 and select_of(a[0]) is not None:
                sel = select_of(a[0])
                cases = []
                then_arms = []
                final_else = None
                cur = t
                while True:
                    aa = cur.get("args", [])
                    if len(aa) != 3 or select_of(aa[0]) is None:
                        break
                    s = select_of(aa[0])
                    if s != sel:
                        break
                    cases.append(arm_kind(aa[1]))
                    then_arms.append(aa[1])
                    nxt = aa[2]
                    if "node" in nxt and nxt["node"] in eqsel:
                        cases.append("node")
                        final_else = nxt
                        break
                    if "op" in nxt and nxt.get("op") == "mux":
                        cur = nxt
                        continue
                    cases.append(arm_kind(nxt))
                    final_else = nxt
                    break
                chains.append((gid, cases, sel))
                # arms may contain their own chains; the chain continuation
                # is not re-walked, or every suffix would be counted again
                for aa in then_arms:
                    walk(aa, gid)
                if final_else is not None:
                    walk(final_else, gid)
                return
            for aa in a:
                walk(aa, gid)
            return
        for aa in t.get("args", []):
            walk(aa, gid)

    group_of_node = gr["node_group"]
    for n in eir["nodes"]:
        if n.get("expr") is not None:
            walk(n["expr"], group_of_node[n["id"]])
    for sid, s in enumerate(eir["sinks"]):
        for k in ("addr", "data", "enable"):
            if s.get(k) is not None:
                walk(s[k], gr["sink_group"][sid])
        for t in s.get("args", []) or []:
            walk(t, gr["sink_group"][sid])

    entries = {}
    if args.groups_csv:
        with open(args.groups_csv) as f:
            for row in csv.DictReader(f):
                entries[int(row["id"])] = int(row["entries"])

    len_hist = Counter()
    arm_kinds = Counter()
    all_const = 0
    static_eq_mux = 0
    static_save_switch = 0
    static_save_table = 0
    dyn_save_switch = 0.0
    dyn_save_table = 0.0
    dyn_ops = 0.0
    per_group = Counter()
    dyn_by_len = Counter()
    for gid, cases, sel in chains:
        # last entry is the else arm; the rest are case arms
        case_kinds = cases[:-1]
        L = len(case_kinds)
        if L < 2:
            continue
        len_hist[L] += 1
        for k in cases:
            arm_kinds[k] += 1
        static_eq_mux += 2 * L
        static_save_switch += 2 * L - 1
        is_const = all(k == "const" for k in case_kinds)
        if is_const:
            all_const += 1
            static_save_table += 2 * L - 1
        e = entries.get(gid, 0) / args.cycles
        per_group[gid] += 1
        # lazy chain: expected comparisons = (L+1)/2, one mux per level
        exp = (L + 1) / 2 * 2
        dyn_ops += e * exp
        dyn_save_switch += e * (exp - 1)
        dyn_by_len[L] += e * (exp - 1)
        if is_const:
            dyn_save_table += e * (exp - 1)

    result = {
        "chains": sum(len_hist.values()),
        "chain_len_hist": dict(sorted(len_hist.items())),
        "arm_kinds": dict(arm_kinds.most_common()),
        "all_const_chains": all_const,
        "eq_mux_ops_in_chains": static_eq_mux,
        "static_saved_switch": static_save_switch,
        "static_saved_table": static_save_table,
        "share_of_F_switch": static_save_switch / 126536.0,
        "share_of_F_table": static_save_table / 126536.0,
        "groups_with_chains": len(per_group),
        "dyn_chain_ops_per_cycle": dyn_ops,
        "dyn_saved_switch_per_cycle": dyn_save_switch,
        "dyn_saved_table_per_cycle": dyn_save_table,
        "dyn_share_of_A_switch": dyn_save_switch / args.a,
        "dyn_share_of_A_table": dyn_save_table / args.a,
        "dyn_saved_by_len": dict(sorted(dyn_by_len.items())),
        "note": "entries from g320 profile applied to g192 chains; ratios only",
    }
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(result, f, indent=1, sort_keys=True)
    print(json.dumps(result, indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
