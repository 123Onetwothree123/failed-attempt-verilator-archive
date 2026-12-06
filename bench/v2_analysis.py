#!/usr/bin/env python3
"""V2 design census: field/activation tax, CSE potential, width mix.

Read-only over the frozen EIR + g192 groups.  Dynamic weights come from P1's
g320 node profile (same node ids, different grouping); they are used only to
size ratios, and the report says so.
"""

import argparse
import csv
import json
from collections import Counter, defaultdict

_ACTIVE_WIDTH = 8


def load(path):
    with open(path) as f:
        return json.load(f)


def cls(width):
    return 0 if width <= 64 else (1 if width <= 128 else 2)


class Eir:
    def __init__(self, obj):
        self.obj = obj
        self.nodes = obj["nodes"]
        self.by_id = {n["id"]: n for n in self.nodes}
        self.sinks = obj["sinks"]
        self.vars = {v["id"]: v for v in obj["vars"]}

    def node(self, nid):
        return self.by_id[nid]

    def refs(self, t):
        out = []

        def walk(x):
            if x is None:
                return
            if "node" in x:
                out.append(x["node"])
                return
            if "const" in x:
                return
            for a in x.get("args", []):
                walk(a)
        walk(t)
        return out

    def tree_width(self, t):
        if t is None:
            return 0
        return int(t.get("width", 0))


def sink_trees(s):
    out = []
    for k in ("addr", "data", "enable"):
        if s.get(k) is not None:
            out.append(s[k])
    for t in s.get("args", []) or []:
        if t is not None:
            out.append(t)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--eir", default="out/eir/npc.eir.json")
    ap.add_argument("--groups", default="out/eir/npc.groups.g192.json")
    ap.add_argument("--nodes-csv", default="")
    ap.add_argument("--cycles", type=float, default=1510403.0)
    ap.add_argument("--out", default="bench/results/v2/census.json")
    args = ap.parse_args()

    eir = Eir(load(args.eir))
    gr = load(args.groups)
    node_group = gr["node_group"]
    sink_group = gr["sink_group"]
    groups = gr["groups"]

    consumers = defaultdict(list)
    for n in eir.nodes:
        if n.get("expr") is not None:
            for r in eir.refs(n["expr"]):
                consumers[r].append(("node", n["id"]))
    for sid, s in enumerate(eir.sinks):
        for t in sink_trees(s):
            for r in eir.refs(t):
                consumers[r].append(("sink", sid))

    def cgroup(kind, ident):
        return node_group[ident] if kind == "node" else sink_group[ident]

    top_driver = set()
    outputs = set(eir.obj.get("outputs", []))
    for n in eir.nodes:
        if n.get("var") in outputs and n["kind"] in ("comb", "mem_read"):
            top_driver.add(n["id"])

    field = {}
    local = {}
    for n in eir.nodes:
        nid = n["id"]
        if n["kind"] in ("input", "reg"):
            field[nid] = True
            continue
        gid = node_group[nid]
        ext = any(cgroup(k, c) != gid for k, c in consumers.get(nid, []))
        field[nid] = ext or nid in top_driver
        local[nid] = not field[nid]

    # group-local nodes: inlined if exactly one consumer in the same group
    refcount = Counter()
    for n in eir.nodes:
        if n.get("expr") is not None:
            for r in eir.refs(n["expr"]):
                refcount[r] += 1
    for sid, s in enumerate(eir.sinks):
        for t in sink_trees(s):
            for r in eir.refs(t):
                refcount[r] += 1

    # activation targets per field: distinct consumer words
    field_targets = {}
    for nid, is_field in field.items():
        if not is_field or eir.node(nid)["kind"] in ("input", "reg"):
            continue
        gid = node_group[nid]
        words = set()
        same = False
        for k, c in consumers.get(nid, []):
            cg = cgroup(k, c)
            if cg != gid:
                words.add(cg // _ACTIVE_WIDTH)
            elif k == "node" and c > nid:
                same = True
        field_targets[nid] = (sorted(words), same)

    # dynamic weights
    evals = {}
    changes = {}
    if args.nodes_csv:
        with open(args.nodes_csv) as f:
            for row in csv.DictReader(f):
                evals[int(row["id"])] = int(row["evals_cons"])
                changes[int(row["id"])] = int(row["changes"])

    cyc = args.cycles
    field_evals = sum(evals.get(n, 0) for n in field) / cyc if evals else 0.0
    field_changes = sum(changes.get(n, 0) for n in field) / cyc if evals else 0.0

    k_hist = Counter()
    k_weighted = Counter()
    for nid, (words, same) in field_targets.items():
        k = len(words) + (1 if same else 0)
        k_hist[k] += 1
        if evals:
            k_weighted[k] += evals.get(nid, 0)

    def overhead(k):
        # load old, store new, compare = 3; per target word: neg, and, or,
        # load/store folded (x86 RMW on memory is 1-2 uops)
        return 3 + 4 * k

    static_overhead = sum(overhead(len(w) + (1 if s else 0))
                          for w, s in field_targets.values())
    dyn_overhead = 0.0
    if evals:
        dyn_overhead = sum(evals.get(nid, 0) * overhead(len(w) + (1 if s else 0))
                           for nid, (w, s) in field_targets.items()) / cyc

    # tree op census and widths
    op_hist = Counter()
    width_hist = Counter()
    op_width = Counter()

    def walk_ops(t):
        if t is None or "node" in t or "const" in t:
            return
        op_hist[t["op"]] += 1
        w = int(t.get("width", 0))
        width_hist[w] += 1
        op_width[(t["op"], w)] += 1
        for a in t.get("args", []):
            walk_ops(a)

    for n in eir.nodes:
        if n.get("expr") is not None:
            walk_ops(n["expr"])
    for s in eir.sinks:
        for t in sink_trees(s):
            walk_ops(t)

    # intra-group duplicate subtrees (CSE candidate): only count subtrees
    # outside mux arms, matching codegen's unconditional rule.
    cse_extra = 0
    cse_extra_size = 0
    cse_by_op = Counter()
    cse_groups = 0
    per_group_extra = []
    for g in groups:
        counts = Counter()
        sizes = {}

        def key(t):
            if "node" in t:
                return ("n", t["node"])
            if "const" in t:
                return ("k", t["const"], t.get("width"), t.get("signed"))
            return ("o", t["op"], t.get("width"), t.get("signed"),
                    t.get("lsb"), t.get("count"),
                    tuple(key(a) for a in t.get("args", [])))

        def size(t):
            if "node" in t or "const" in t:
                return 0
            return 1 + sum(size(a) for a in t.get("args", []))

        def walk(t, cond):
            if "node" in t:
                nid = t["node"]
                return
            if "const" in t:
                return
            kk = key(t)
            counts[kk] += 1
            sizes[kk] = size(t)
            is_mux = t["op"] == "mux"
            for i, a in enumerate(t.get("args", [])):
                walk(a, cond or (is_mux and i >= 1))

        for nid in g["nodes"]:
            n = eir.node(nid)
            if n.get("expr") is not None:
                walk(n["expr"], False)
        for sid in g["sinks"]:
            for t in sink_trees(eir.sinks[sid]):
                walk(t, False)
        extra = 0
        for kk, c in counts.items():
            if c < 2:
                continue
            sz = sizes[kk]
            if sz < 2:
                continue
            extra += (c - 1) * sz
            cse_by_op[kk[1]] += (c - 1) * sz
        if extra:
            cse_groups += 1
        per_group_extra.append(extra)
        cse_extra_size += extra
        cse_extra += sum(1 for kk, c in counts.items() if c > 1)

    result = {
        "input": args.eir,
        "groups": args.groups,
        "structure": {
            "nodes": len(eir.nodes),
            "sinks": len(eir.sinks),
            "fields": sum(1 for v in field.values() if v),
            "locals": sum(1 for v in field.values() if not v),
            "groups": len(groups),
            "active_words": max(node_group) // _ACTIVE_WIDTH + 1,
            "tree_ops": sum(op_hist.values()),
        },
        "field_activation": {
            "target_words_hist": dict(sorted(k_hist.items())),
            "target_words_hist_dynamic": dict(sorted(k_weighted.items())),
            "static_overhead_ops": static_overhead,
            "static_overhead_per_tree_op": static_overhead /
            max(1, sum(op_hist.values())),
            "dynamic_field_evals_per_cycle": field_evals,
            "dynamic_field_changes_per_cycle": field_changes,
            "dynamic_overhead_ops_per_cycle": dyn_overhead,
            "dynamic_overhead_over_A_21549": dyn_overhead / 21549.0,
        },
        "ops": {
            "hist": dict(sorted(op_hist.items(), key=lambda kv: -kv[1])),
            "width_hist": dict(sorted(width_hist.items())),
            "le8_share": sum(c for w, c in width_hist.items() if w <= 8) /
            max(1, sum(width_hist.values())),
            "eq1_share": op_width[("eq", 1)] / max(1, sum(op_hist.values())),
        },
        "cse": {
            "dup_subtrees": cse_extra,
            "dup_ops": cse_extra_size,
            "by_op": dict(sorted(cse_by_op.items(), key=lambda kv: -kv[1])),
            "groups_with_dup": cse_groups,
            "groups": len(groups),
            "p50_group_dup_ops": sorted(per_group_extra)[len(per_group_extra) // 2]
            if per_group_extra else 0,
            "max_group_dup_ops": max(per_group_extra) if per_group_extra else 0,
        },
    }
    import os
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(result, f, indent=1, sort_keys=True)
    print(json.dumps(result, indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
