#!/usr/bin/env python3
"""P12 D1 static census over the frozen EIR: mux arms, support sets, narrow ops.

Read-only. Loads ``out/eir/npc.eir.json`` + g192 groups and writes one JSON
summary. No model is generated or compiled here.
"""

import argparse
import hashlib
import json
from collections import Counter, defaultdict

MAX_INLINE_OPS = 24


def sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def clsv(width):
    return 0 if width <= 64 else (1 if width <= 128 else 2)


def tree_ops(tree):
    if "op" not in tree:
        return 0
    return 1 + sum(tree_ops(a) for a in tree.get("args", ()))


def tree_width(tree, eir_nodes):
    if "op" in tree:
        return int(tree["width"])
    if "const" in tree:
        return int(tree["width"])
    return int(eir_nodes[tree["node"]]["width"])


def walk(tree, path, arms, visit_leaf, visit_op):
    """Preorder walk carrying the enclosing mux-arm site stack."""
    if "node" in tree:
        visit_leaf(tree["node"], path, arms)
        return
    if "const" in tree:
        return
    visit_op(tree, path, arms)
    args = tree.get("args", ())
    if tree["op"] == "mux":
        site = path
        walk(args[0], path + (0,), arms, visit_leaf, visit_op)
        walk(args[1], path + (1,), arms + (site,), visit_leaf, visit_op)
        walk(args[2], path + (2,), arms + (site,), visit_leaf, visit_op)
    else:
        for i, a in enumerate(args):
            walk(a, path + (i,), arms, visit_leaf, visit_op)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--eir", default="out/eir/npc.eir.json")
    ap.add_argument("--groups", default="out/eir/npc.groups.g192.json")
    ap.add_argument("--out", default="bench/results/p12/census.json")
    ap.add_argument("--top", type=int, default=20)
    ap.add_argument("--arm-only-out",
                    default="bench/results/p12/arm_only.json")
    args = ap.parse_args()

    eir = json.load(open(args.eir))
    groups = json.load(open(args.groups))
    nodes = eir["nodes"]
    sinks = eir["sinks"]
    by_id = {n["id"]: n for n in nodes}
    node_group = groups["node_group"]
    sink_group = groups["sink_group"]
    n_groups = len(groups["groups"])

    def cons_group(kind, cid):
        return node_group[cid] if kind == "node" else sink_group[cid]

    roots = []          # (kind, id, tree)
    for n in nodes:
        if n.get("expr") is not None:
            roots.append(("node", n["id"], n["expr"]))
    for s in sinks:
        for key in ("addr", "data", "enable"):
            if s.get(key) is not None:
                roots.append(("sink", s["id"], s[key]))
        for a in s.get("args", ()):
            roots.append(("sink", s["id"], a))

    # ---- leaf occurrences, consumers, mux sites -------------------------
    occurrences = defaultdict(list)     # node id -> [(root, path, arms)]
    mux_sites = {}                      # (root, path) -> stats
    op_width = Counter()
    op_count = Counter()
    arm_op_count = Counter()            # ops inside any mux arm
    top_driver = set()
    for vid in eir.get("outputs", ()):
        for n in nodes:
            if n.get("var") == vid and n["kind"] in ("comb", "mem_read"):
                top_driver.add(n["id"])

    def visit_leaf(nid, path, arms):
        occurrences[nid].append((cur_root, path, arms))

    def visit_op(tree, path, arms):
        op_count[tree["op"]] += 1
        op_width[int(tree["width"])] += 1
        if arms:
            arm_op_count[tree["op"]] += 1
        if tree["op"] == "mux":
            mux_sites[(cur_root, path)] = tree

    for rkind, rid, tree in roots:
        cur_root = (rkind, rid)
        walk(tree, (), (), visit_leaf, visit_op)

    consumers = defaultdict(list)       # node id -> [(kind, id)]
    for nid, occ in occurrences.items():
        for root, _path, _arms in occ:
            consumers[nid].append(root)

    def refcount(nid):
        return len(occurrences.get(nid, ()))

    # Field / inline decisions, mirroring gen/eir/codegen.py:_choose_inline.
    field = {}
    for n in nodes:
        nid = n["id"]
        if n["kind"] in ("input", "reg"):
            field[nid] = True
            continue
        gid = node_group[nid]
        ext = any(cons_group(k, c) != gid for k, c in consumers.get(nid, ()))
        field[nid] = ext or nid in top_driver
    inlined = {}
    for n in nodes:
        nid = n["id"]
        inlined[nid] = False
    # expr weight needs inline decisions of leaves; iterate to a fixed point
    for _ in range(4):
        changed = False
        for n in nodes:
            nid = n["id"]
            if n["kind"] != "comb" or n.get("expr") is None:
                continue
            cand = (not field[nid] and refcount(nid) == 1 and
                    nid not in top_driver)

            def weight(t):
                if "node" in t:
                    m = t["node"]
                    return 1 if not inlined.get(m) else max(
                        1, tree_ops(by_id[m]["expr"]) if by_id[m].get("expr")
                        else 1)
                if "const" in t:
                    return 0
                return 1 + sum(weight(a) for a in t.get("args", ()))

            want = bool(cand and weight(n["expr"]) <= MAX_INLINE_OPS)
            if want != inlined[nid]:
                inlined[nid] = want
                changed = True
        if not changed:
            break

    # ---- D1-A: mux arm shape --------------------------------------------
    arm_kind = Counter()
    then_ops_hist = Counter()
    else_ops_hist = Counter()
    mux_by_width = Counter()
    mux_arm_leaf = Counter()
    both_leaf = 0
    for site, tree in mux_sites.items():
        margs = tree["args"]
        mux_by_width[int(tree["width"])] += 1
        arms = []
        for a in (margs[1], margs[2]):
            if "node" in a:
                arm_kind["node"] += 1
                arms.append(tree_ops(by_id[a["node"]].get("expr") or {})
                            if by_id[a["node"]].get("expr") else 1)
                if by_id[a["node"]]["kind"] in ("input", "reg"):
                    mux_arm_leaf["state"] += 1
                elif by_id[a["node"]]["kind"] == "mem_read":
                    mux_arm_leaf["mem"] += 1
                else:
                    mux_arm_leaf["comb"] += 1
            elif "const" in a:
                arm_kind["const"] += 1
                arms.append(0)
            else:
                arm_kind["op"] += 1
                arms.append(tree_ops(a))
        then_ops_hist[min(arms[0], 16)] += 1
        else_ops_hist[min(arms[1], 16)] += 1
        if ("node" in margs[1] or "const" in margs[1]) and \
                ("node" in margs[2] or "const" in margs[2]):
            both_leaf += 1

    # Arm-only eager comb nodes: every read is inside some mux arm.
    arm_only = []
    for n in nodes:
        nid = n["id"]
        if n["kind"] != "comb" or inlined[nid]:
            continue
        occ = occurrences.get(nid, ())
        if not occ:
            continue
        if all(arms for _root, _path, arms in occ):
            arm_only.append(nid)

    def refs(tree):
        out = []

        def leaf(nid, _p, _a):
            out.append(nid)
        walk(tree, (), (), leaf, lambda *a: None)
        return out

    arm_only_ops = 0
    for nid in arm_only:
        arm_only_ops += tree_ops(by_id[nid]["expr"])

    # ---- D1-B: support sets ---------------------------------------------
    leaf_cache = {}

    def leaves(nid, stack=()):
        if nid in leaf_cache:
            return leaf_cache[nid]
        n = by_id[nid]
        if n["kind"] in ("input", "reg", "mem_read"):
            s = frozenset((nid,))
            leaf_cache[nid] = s
            return s
        s = set()
        for x in refs(n["expr"]):
            if x in stack:
                continue
            s |= leaves(x, stack + (nid,))
        s = frozenset(s)
        leaf_cache[nid] = s
        return s

    comb_nodes = [n for n in nodes if n["kind"] in ("comb", "mem_read")]
    support_nodes = Counter()
    support_bits = Counter()
    support_ops_w = Counter()
    lut_candidates = []
    for n in comb_nodes:
        s = leaves(n["id"])
        k = min(len(s), 9)
        support_nodes[k] += 1
        bits = sum(int(by_id[x]["width"]) for x in s)
        support_bits[min(bits, 17)] += 1
        ops = tree_ops(n["expr"]) if n.get("expr") else 0
        support_ops_w[k] += ops
        if len(s) <= 6 and bits <= 6 and int(n["width"]) == 1:
            lut_candidates.append((n["id"], len(s), bits, ops))
    lut_ops = sum(x[3] for x in lut_candidates)
    lut_bits_total = sum(x[2] for x in lut_candidates)

    def bucket(counter, edges):
        out = {}
        for e in edges:
            out["<=%d" % e] = sum(v for k, v in counter.items() if k <= e)
        out[">%d" % edges[-1]] = sum(v for k, v in counter.items()
                                    if k > edges[-1])
        return out

    edges = [1, 2, 4, 6, 8]
    support_dist = {
        "node_count": bucket(support_nodes, edges),
        "cone_ops": bucket(support_ops_w, edges),
        "bit_width": bucket(support_bits, edges),
    }

    # Per-group external support: distinct leaves not defined in the group.
    group_ext = []
    group_ops = []
    for g in groups["groups"]:
        gid = g["id"]
        ext = set()
        ops = 0
        for nid in g["nodes"]:
            n = by_id[nid]
            ops += tree_ops(n["expr"]) if n.get("expr") else 0
            for x in refs(n["expr"]) if n.get("expr") else ():
                if by_id[x]["kind"] in ("input", "reg", "mem_read"):
                    ext.add(x)
                elif node_group[x] != gid:
                    ext.add(x)
        for sid in g["sinks"]:
            s = sinks[sid]
            for key in ("addr", "data", "enable"):
                if s.get(key) is not None:
                    for x in refs(s[key]):
                        if by_id[x]["kind"] in ("input", "reg", "mem_read"):
                            ext.add(x)
                        elif node_group[x] != gid:
                            ext.add(x)
        group_ext.append(len(ext))
        group_ops.append(ops)

    # ---- D1-C: narrow-op packing ----------------------------------------
    # One record per op occurrence: (root, path, op, width, operand widths).
    narrow = {"1bit": {"ops": 0, "by_op": Counter(), "operand_w": Counter(),
                       "state_operands": 0},
              "2-8bit": {"ops": 0, "by_op": Counter(), "operand_w": Counter(),
                         "state_operands": 0}}

    def collect_ops(tree, path, out):
        if "op" not in tree:
            return
        w = int(tree["width"])
        aw = [tree_width(a, by_id) for a in tree.get("args", ())]
        out.append((path, tree["op"], w, aw))
        for i, a in enumerate(tree.get("args", ())):
            collect_ops(a, path + (i,), out)

    # Group-level inventory keyed by group id; ops from materialized node trees
    # (not inlined expansions, which duplicate).
    per_group_ops = defaultdict(list)
    for n in comb_nodes:
        if n.get("expr") is None:
            continue
        gid = node_group[n["id"]]
        out = []
        collect_ops(n["expr"], (n["id"],), out)
        per_group_ops[gid].extend(out)
    for g in groups["groups"]:
        gid = g["id"]
        for sid in g["sinks"]:
            s = sinks[sid]
            for key in ("addr", "data", "enable"):
                if s.get(key) is not None:
                    out = []
                    collect_ops(s[key], ("sink", sid), out)
                    per_group_ops[gid].extend(out)
            for a in s.get("args", ()):
                out = []
                collect_ops(a, ("sink", sid), out)
                per_group_ops[gid].extend(out)

    # A conservative upper bound on SWAR packing: within one group, ops with
    # the same opcode and width class, in different trees, or in one tree on
    # mutually non-ancestor paths, are independent.  Report the largest such
    # antichain per group and how many groups can fill a whole word.
    best_by_group = {"1bit": 0, "2-8bit": 0}
    groups_full = {"1bit": 0, "2-8bit": 0}
    for gid, ops in per_group_ops.items():
        for cls, lo, hi, word in (("1bit", 1, 1, 64), ("2-8bit", 2, 8, 8)):
            buckets = defaultdict(list)
            for path, op, w, aw in ops:
                if not (lo <= w <= hi):
                    continue
                narrow[cls]["ops"] += 1
                narrow[cls]["by_op"][op] += 1
                for x in aw:
                    narrow[cls]["operand_w"][min(x, 64)] += 1
                if all(x <= hi for x in aw):
                    narrow[cls]["state_operands"] += 1
                buckets[op].append(path)
            best = 0
            for _op, paths in buckets.items():
                chosen = []
                for p in sorted(paths, key=len):
                    if not any(len(p) >= len(q) and p[:len(q)] == q
                               for q in chosen):
                        chosen.append(p)
                best = max(best, len(chosen))
            best_by_group[cls] = max(best_by_group[cls], best)
            if best >= word:
                groups_full[cls] += 1

    def conv(counter, cap=40):
        return {str(k): v for k, v in counter.most_common(cap)}

    # ---- summary ---------------------------------------------------------
    total_ops = sum(op_count.values())
    narrow1 = narrow["1bit"]
    narrow8 = narrow["2-8bit"]

    out = {
        "eir_sha": sha_file(args.eir),
        "groups_sha": sha_file(args.groups),
        "nodes": len(nodes),
        "groups": n_groups,
        "total_tree_ops": total_ops,
        "op_count": conv(op_count),
        "op_width": {str(k): v for k, v in sorted(op_width.items())},
        "d1a": {
            "mux_sites": len(mux_sites),
            "mux_share_of_ops": len(mux_sites) / total_ops,
            "arm_kind": dict(arm_kind),
            "arm_ops_then_total": sum(
                tree_ops(t["args"][1]) if "op" in t["args"][1] else 0
                for t in mux_sites.values()),
            "arm_ops_else_total": sum(
                tree_ops(t["args"][2]) if "op" in t["args"][2] else 0
                for t in mux_sites.values()),
            "mux_arm_leaf": dict(mux_arm_leaf),
            "both_arms_leaf": both_leaf,
            "then_size_hist": {str(k): v for k, v in
                               sorted(then_ops_hist.items())},
            "else_size_hist": {str(k): v for k, v in
                               sorted(else_ops_hist.items())},
            "mux_width_hist": {str(k): v for k, v in
                               sorted(mux_by_width.items())},
            "arm_only_nodes": len(arm_only),
            "arm_only_ops": arm_only_ops,
            "arm_only_share": arm_only_ops / total_ops,
        },
        "d1b": {
            "support_dist": {k: {kk: vv for kk, vv in v.items()}
                             for k, v in support_dist.items()},
            "lut_candidates_1bit_6in": len(lut_candidates),
            "lut_candidate_ops": lut_ops,
            "lut_candidate_ops_share": lut_ops / total_ops,
            "lut_total_table_bytes": sum(
                8 for _ in lut_candidates),
            "group_external_support_hist": {
                str(k): v for k, v in sorted(Counter(
                    min(x, 33) for x in group_ext).items())},
            "group_external_support_mean": sum(group_ext) / len(group_ext),
            "group_ops_mean": sum(group_ops) / len(group_ops),
        },
        "d1c": {
            "narrow1_ops": narrow1["ops"],
            "narrow1_share": narrow1["ops"] / total_ops,
            "narrow1_by_op": conv(narrow1["by_op"], 20),
            "narrow1_operand_width": {str(k): v for k, v in
                                      sorted(narrow1["operand_w"].items())},
            "narrow1_narrow_operands": narrow1["state_operands"],
            "narrow8_ops": narrow8["ops"],
            "narrow8_share": narrow8["ops"] / total_ops,
            "narrow8_by_op": conv(narrow8["by_op"], 20),
            "narrow8_operand_width": {str(k): v for k, v in
                                      sorted(narrow8["operand_w"].items())},
            "narrow8_narrow_operands": narrow8["state_operands"],
            "best_antichain_1bit": best_by_group["1bit"],
            "best_antichain_8bit": best_by_group["2-8bit"],
            "full_word_groups_1bit": groups_full["1bit"],
            "full_word_groups_8bit": groups_full["2-8bit"],
        },
    }

    import os
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
    detail = {
        "nodes": sorted(arm_only),
        "refcount": {str(nid): refcount(nid) for nid in arm_only},
        "ops": {str(nid): tree_ops(by_id[nid]["expr"]) for nid in arm_only},
        "group": {str(nid): node_group[nid] for nid in arm_only},
    }
    with open(args.arm_only_out, "w") as f:
        json.dump(detail, f, indent=1, sort_keys=True)
    print(json.dumps(out["d1a"], indent=1))
    print(json.dumps(out["d1b"], indent=1))
    print(json.dumps(out["d1c"], indent=1))


if __name__ == "__main__":
    main()
