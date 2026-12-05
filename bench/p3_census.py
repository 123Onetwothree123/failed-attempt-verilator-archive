#!/usr/bin/env python3
"""P3 algebra/wide census on the frozen NPC EIR (Stage 3, read-only phase).

Counts each candidate rewrite on the frozen EIR and reports:

- sites, tree ops before/after at each site,
- static and active-weighted ops removed (group entry probability),
- host group, width class and fan-out of the tree that owns the site,
- wide width classes and wide-op instances.

This script only reads the EIR/group artifacts (and an optional P1 activity
file); it never writes a model or changes the EIR contract.
"""

from __future__ import annotations

import argparse
import collections
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from gen.eir import opt  # noqa: E402


def load(path):
    with open(path, "r") as handle:
        return json.load(handle)


def width_class(width):
    if width <= 64:
        return "<=64"
    if width <= 128:
        return "65-128"
    return ">128"


def leaf_count(tree, counts):
    if not isinstance(tree, dict):
        return
    if "node" in tree:
        counts[tree["node"]] += 1
        return
    for arg in tree.get("args", ()):
        leaf_count(arg, counts)


class Census:
    def __init__(self, eir, groups, activity=None, active_frac=0.2):
        self.eir = eir
        self.groups = groups
        self.widths = {n["id"]: n["width"] for n in eir["nodes"]}
        self.signs = {n["id"]: bool(n.get("signed", False))
                      for n in eir["nodes"]}
        self.kinds = {n["id"]: n["kind"] for n in eir["nodes"]}
        self.node_group = list(groups.get("node_group", ()))
        self.sink_group = list(groups.get("sink_group", ()))
        self.group_of = {}
        for g in groups.get("groups", ()):
            for nid in g.get("nodes", ()):
                self.group_of[nid] = g["id"]
            for sid in g.get("sinks", ()):
                self.group_of[("sink", sid)] = g["id"]
        n_groups = len(groups.get("groups", ()))
        if activity is None:
            self.prob = {gid: active_frac for gid in range(n_groups)}
            self.activity_source = "uniform %.4f" % active_frac
        else:
            self.prob = activity
            self.activity_source = "activity file (%d groups)" % len(activity)
        self.group_ops_before = collections.Counter()
        self.fanout = collections.Counter()
        for node in eir.get("nodes", ()):
            if node.get("expr") is not None:
                leaf_count(node["expr"], self.fanout)
        for sink in eir.get("sinks", ()):
            for tree in opt._sink_trees(sink):
                if tree is not None:
                    leaf_count(tree, self.fanout)

    def width(self, tree):
        if "width" in tree:
            return tree["width"]
        return self.widths.get(tree.get("node"), 0)

    def signed(self, tree):
        if "signed" in tree:
            return bool(tree["signed"])
        return self.signs.get(tree.get("node"), False)

    def roots(self):
        for node in self.eir.get("nodes", ()):
            if node.get("expr") is not None:
                gid = self.group_of.get(node["id"], self.node_group[node["id"]]
                                        if node["id"] < len(self.node_group)
                                        else None)
                yield ("node", node["id"], node["kind"], node, "expr",
                       node["expr"], gid)
        for sink in self.eir.get("sinks", ()):
            kind = sink.get("kind")
            trees = []
            if kind == "mem_write":
                for key in ("addr", "data", "enable"):
                    if sink.get(key) is not None:
                        trees.append((key, sink[key]))
            elif kind in ("fwrite", "display"):
                for idx, arg in enumerate(sink.get("args", ())):
                    trees.append((("args", idx), arg))
                if sink.get("enable") is not None:
                    trees.append(("enable", sink["enable"]))
            gid = self.sink_group[sink["id"]] \
                if sink["id"] < len(self.sink_group) else None
            for slot, tree in trees:
                yield ("sink", sink["id"], kind, sink, slot, tree, gid)

    def group_ops(self):
        before = collections.Counter()
        for kind, _hid, _hk, _host, _slot, tree, gid in self.roots():
            ops = opt.tree_ops(tree)
            if kind == "node":
                before[gid] += ops
            else:
                before[gid] += ops
        return before

    def active_ops(self, before):
        total = 0.0
        per_group = {}
        for gid, ops in before.items():
            p = self.prob.get(gid, 0.0)
            per_group[gid] = p * ops
            total += p * ops
        return total, per_group

    def add_site(self, table, cls, host, tree, after, extra=None):
        kind, hid, hk, node, slot, root, gid = host
        before_ops = opt.tree_ops(tree)
        after_ops = opt.tree_ops(after) if after is not None else before_ops
        delta = before_ops - after_ops
        hw = node["width"] if kind == "node" else (
            self.width(tree) if "width" in tree else 0)
        fan = self.fanout.get(hid, 0) if kind == "node" else 0
        row = table.setdefault(cls, {
            "sites": 0, "sites_with_delta": 0, "ops_before": 0,
            "ops_after": 0, "ops_removed": 0, "active_removed": 0.0,
            "groups": set(), "width_classes": collections.Counter(),
            "host_kinds": collections.Counter(), "fanout": collections.Counter(),
            "success_sites": 0,
        })
        row["sites"] += 1
        row["ops_before"] += before_ops
        row["ops_after"] += after_ops
        if delta > 0:
            row["sites_with_delta"] += 1
            row["ops_removed"] += delta
            row["active_removed"] += delta * self.prob.get(gid, 0.0)
        row["groups"].add(gid)
        row["width_classes"][width_class(hw)] += 1
        row["host_kinds"][hk] += 1
        row["fanout"][("0" if fan == 0 else "1" if fan == 1 else
                       "2-4" if fan <= 4 else ">4")] += 1
        if extra:
            for key, value in extra.items():
                row[key] = row.get(key, 0) + value

    def serialize(self, tables):
        out = {}
        for cls, row in tables.items():
            out[cls] = {
                "sites": row["sites"],
                "sites_with_delta": row["sites_with_delta"],
                "ops_before": row["ops_before"],
                "ops_after": row["ops_after"],
                "ops_removed": row["ops_removed"],
                "active_removed": round(row["active_removed"], 2),
                "active_removed_pct": None,
                "groups": len(row["groups"]),
                "width_classes": dict(row["width_classes"]),
                "host_kinds": dict(row["host_kinds"]),
                "fanout": dict(row["fanout"]),
            }
            for key in row:
                if key not in out[cls] and not isinstance(row[key], set) \
                        and not isinstance(row[key], collections.Counter):
                    out[cls][key] = row[key]
        return out


def scan_eq_const(cen, table):
    ctx = opt._Ctx(cen.eir, collections.Counter(), algebra=False)

    def rewrite(eq, x, cv, xside):
        op = x.get("op")
        ename = eq["op"]

        def cmp(src, value):
            return opt._mk(ename, 1, bool(eq.get("signed", False)),
                           [src, opt._mk_const(value, cen.width(src), False)])

        def truth(value):
            return opt._mk_const(0 if ename == "eq" else 1, 1, False)

        a = x["args"]
        if op == "zext":
            src = a[0]
            aw = cen.width(src)
            if cv is not None and (cv >> aw) == 0:
                return cmp(src, cv)
            return truth(cv)
        if op == "slice":
            if x.get("lsb", 0) == 0 and cen.width(a[0]) == x["width"]:
                return cmp(a[0], cv)
            return None
        if op == "replicate":
            aw = cen.width(a[0])
            count = int(x.get("count", 1))
            if aw:
                mask = (1 << aw) - 1
                v = cv & mask
                ok = True
                for k in range(1, count):
                    if ((cv >> (k * aw)) & mask) != v:
                        ok = False
                        break
                if ok:
                    return cmp(a[0], v)
                return truth(cv)
            return None
        if op == "concat":
            if len(a) == 1:
                return cmp(a[0], cv)
            return None
        return None

    for host in cen.roots():
        tree = host[5]
        stack = [tree]
        while stack:
            t = stack.pop()
            if not isinstance(t, dict) or "op" not in t:
                continue
            args = t.get("args", ())
            if t["op"] in ("eq", "ne") and len(args) == 2:
                c0 = opt._const_value(args[0])
                c1 = opt._const_value(args[1])
                if (c0 is None) != (c1 is None):
                    x = args[1] if c0 is not None else args[0]
                    cv = c0 if c0 is not None else c1
                    if x.get("op") in ("zext", "slice", "concat",
                                       "replicate"):
                        cand = rewrite(t, x, cv, 0)
                        if cand is not None:
                            cand = opt._simplify(cand, ctx)
                        name = "eq_const_" + x["op"]
                        cen.add_site(table, name, host, t, cand)
            stack.extend(reversed([a for a in args if isinstance(a, dict)]))
    # comparisons whose operands differ only above the compared width
    for host in cen.roots():
        stack = [host[5]]
        while stack:
            t = stack.pop()
            if not isinstance(t, dict) or "op" not in t:
                continue
            args = t.get("args", ())
            if t["op"] in ("eq", "ne") and len(args) == 2:
                a, b = args
                am = opt._const_value(a) is None
                bm = opt._const_value(b) is None
                if am and bm and cen.width(a) != cen.width(b):
                    small = None
                    cand = None
                    # eq(zext(x), y) where y is already small
                    for wide, other in ((a, b), (b, a)):
                        if wide.get("op") == "zext":
                            src = wide["args"][0]
                            if cen.width(src) == cen.width(other):
                                cand = opt._mk(t["op"], 1, False,
                                               [src, other])
                                small = "zext"
                                break
                    cen.add_site(table, "cmp_width_zext", host, t, cand,
                                 {"match_" + str(small): 1}
                                 if small else None)
                # both sides zext of same-width leaves
                if am and bm and a.get("op") == "zext" and b.get("op") == "zext":
                    if cen.width(a["args"][0]) == cen.width(b["args"][0]):
                        cand = opt._mk(t["op"], 1, False,
                                       [a["args"][0], b["args"][0]])
                        cen.add_site(table, "cmp_both_zext", host, t, cand)
            stack.extend(reversed([a for a in args if isinstance(a, dict)]))


def scan_zext_slice(cen, table, opname):
    ctx = opt._Ctx(cen.eir, collections.Counter(), algebra=False)
    for host in cen.roots():
        stack = [host[5]]
        while stack:
            t = stack.pop()
            if not isinstance(t, dict) or "op" not in t:
                continue
            args = t.get("args", ())
            if t["op"] == opname and args[0].get("op") == "slice":
                sl = args[0]
                src = sl["args"][0]
                lsb = sl.get("lsb", 0)
                sw = sl["width"]
                outer = t["width"]
                cand = None
                if lsb == 0 and cen.width(src) == sw:
                    cand = opt._simplify(
                        opt._mk(opname, outer, t["signed"], [src]), ctx)
                if cand is not None:
                    cen.add_site(table, opname + "_slice_full", host, t, cand)
                else:
                    cen.add_site(table, opname + "_slice", host, t, t)
            stack.extend(reversed([a for a in args if isinstance(a, dict)]))


def scan_mux(cen, table):
    ctx = opt._Ctx(cen.eir, collections.Counter(), algebra=False)
    for host in cen.roots():
        stack = [host[5]]
        while stack:
            t = stack.pop()
            if not isinstance(t, dict) or "op" not in t:
                continue
            args = t.get("args", ())
            if t["op"] == "mux" and len(args) == 3:
                cond, then, other = args
                tv = opt._const_value(then)
                ev = opt._const_value(other)
                if tv is not None and ev is not None:
                    cand = opt._simplify(copy.deepcopy(t), ctx)
                    cen.add_site(table, "mux_cc", host, t, cand)
                if tv is not None or ev is not None:
                    cen.add_site(table, "mux_oneconst", host, t, t)
                if then.get("op") == "mux" or other.get("op") == "mux":
                    cand = opt._simplify(copy.deepcopy(t), ctx)
                    cen.add_site(table, "mux_nested", host, t, cand)
                if opt._key(cond) == opt._key(then) or \
                        opt._key(cond) == opt._key(other):
                    # mux(c, c, 0) == c and mux(c, 0, c) == c.
                    zero_other = (opt._key(then) == opt._key(cond)
                                  and opt._const_value(other) == 0)
                    zero_then = (opt._key(other) == opt._key(cond)
                                 and opt._const_value(then) == 0)
                    cand = None
                    if (zero_other or zero_then) and \
                            t["width"] == cen.width(cond):
                        cand = cond
                    cen.add_site(table, "mux_arm_eq_cond", host, t, cand)
            stack.extend(reversed([a for a in args if isinstance(a, dict)]))


def scan_const_bitops(cen, table):
    ctx = opt._Ctx(cen.eir, collections.Counter(), algebra=False)
    for host in cen.roots():
        stack = [host[5]]
        while stack:
            t = stack.pop()
            if not isinstance(t, dict) or "op" not in t:
                continue
            args = t.get("args", ())
            if t["op"] in ("and", "or", "xor") and len(args) == 2:
                vals = [opt._const_value(args[0]), opt._const_value(args[1])]
                if vals[0] is not None or vals[1] is not None:
                    cand = opt._simplify(copy.deepcopy(t), ctx)
                    cls = t["op"] + "_const"
                    cen.add_site(table, cls, host, t, cand)
                    cv = vals[0] if vals[0] is not None else vals[1]
                    full = opt._mask(-1, t["width"])
                    if cv in (0, full):
                        cen.add_site(table, cls + "_trivial", host, t, cand)
                    else:
                        cen.add_site(table, cls + "_mask", host, t, t)
            stack.extend(reversed([a for a in args if isinstance(a, dict)]))


def wide_census(cen):
    op_cls = collections.Counter()
    wide_ops = collections.Counter()
    wide_hosts = collections.Counter()
    wide_groups = collections.Counter()
    max_op_width = 0
    max_node_width = 0
    node_cls = collections.Counter()
    for node in cen.eir.get("nodes", ()):
        node_cls[width_class(node["width"])] += 1
        max_node_width = max(max_node_width, node["width"])
    for host in cen.roots():
        gid = host[6]

        def walk(t):
            nonlocal max_op_width
            if not isinstance(t, dict) or "op" not in t:
                return
            argw = [cen.width(a) for a in t.get("args", ())]
            w = max([t["width"]] + argw)
            max_op_width = max(max_op_width, w)
            op_cls[width_class(t["width"])] += 1
            if w > 128:
                wide_ops[t["op"]] += 1
                wide_hosts[host[1] if host[0] == "node" else -1] += 1
                wide_groups[gid] += 1
            for a in t.get("args", ()):
                walk(a)

        walk(host[5])
    active = sum(wide_ops.values()) * 0.0
    # active-weighted wide ops using group probabilities
    for host in cen.roots():
        gid = host[6]
        p = cen.prob.get(gid, 0.0)

        def walkw(t):
            nonlocal active
            if not isinstance(t, dict) or "op" not in t:
                return
            w = max([t["width"]] + [cen.width(a) for a in t.get("args", ())])
            if w > 128:
                active += p
            for a in t.get("args", ()):
                walkw(a)

        walkw(host[5])
    return {
        "node_width_classes": dict(node_cls),
        "max_node_width": max_node_width,
        "max_op_width": max_op_width,
        "op_result_width_classes": dict(op_cls),
        "wide_op_instances": int(sum(wide_ops.values())),
        "wide_ops_by_op": dict(wide_ops),
        "wide_host_nodes": len(wide_hosts),
        "wide_groups": len(wide_groups),
        "wide_active_per_cycle": round(active, 2),
    }


def parse_activity(path, n_groups):
    data = load(path)
    if isinstance(data, list):
        vals = data
    elif isinstance(data, dict):
        for key in ("group_entry_prob", "entry_prob", "group_prob"):
            if key in data:
                vals = data[key]
                break
        else:
            if "groups" in data and isinstance(data["groups"], list) \
                    and data["groups"] and isinstance(data["groups"][0], dict):
                vals = []
                for item in data["groups"]:
                    vals.append(item.get("entry_prob",
                                         item.get("p_entry",
                                                  item.get("activate_prob",
                                                           0.0))))
            else:
                vals = [data.get(str(i), data.get(i, 0.0))
                        for i in range(n_groups)]
    else:
        raise ValueError("unsupported activity format")
    return {i: float(vals[i]) for i in range(min(len(vals), n_groups))}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--eir", required=True)
    ap.add_argument("--groups", required=True)
    ap.add_argument("--activity", default=None)
    ap.add_argument("--active-frac", type=float, default=0.2)
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)

    eir = load(args.eir)
    groups = load(args.groups)
    n_groups = len(groups.get("groups", ()))
    activity = parse_activity(args.activity, n_groups) \
        if args.activity else None
    cen = Census(eir, groups, activity=activity,
                 active_frac=args.active_frac)

    before = cen.group_ops()
    active_before, _ = cen.active_ops(before)
    tables = {}
    scan_eq_const(cen, tables)
    scan_zext_slice(cen, tables, "zext")
    scan_zext_slice(cen, tables, "sext")
    scan_mux(cen, tables)
    scan_const_bitops(cen, tables)

    # slice(mux) is implemented in opt.py; measure the real pass.
    opt_stats = collections.Counter()
    out = opt.optimize(copy.deepcopy(eir), simplify_only=True, algebra=True)
    opt_stats.update(out.get("stats", {}).get("opt", {}))
    after_ops = collections.Counter()
    for node in out.get("nodes", ()):
        if node.get("expr") is not None:
            gid = cen.group_of.get(node["id"],
                                   cen.node_group[node["id"]]
                                   if node["id"] < len(cen.node_group) else None)
            after_ops[gid] += opt.tree_ops(node["expr"])
    for sink in out.get("sinks", ()):
        sid = sink["id"]
        gid = cen.sink_group[sid] if sid < len(cen.sink_group) else None
        for tree in opt._sink_trees(sink):
            if tree is not None:
                after_ops[gid] += opt.tree_ops(tree)
    slice_mux_sites = 0
    slice_mux_delta = 0
    slice_groups = set()
    for node in eir.get("nodes", ()):
        if node.get("expr") is None:
            continue
        stack = [node["expr"]]
        while stack:
            t = stack.pop()
            if not isinstance(t, dict) or "op" not in t:
                continue
            if t["op"] == "slice" and t["args"][0].get("op") == "mux":
                slice_mux_sites += 1
                slice_groups.add(cen.group_of.get(node["id"], -1))
            stack.extend(t.get("args", ()))
    for gid in set(before) | set(after_ops):
        slice_mux_delta += before.get(gid, 0) - after_ops.get(gid, 0)
    active_removed = 0.0
    for gid in set(before) | set(after_ops):
        p = cen.prob.get(gid, 0.0)
        active_removed += p * (before.get(gid, 0) - after_ops.get(gid, 0))
    tables["slice_mux"] = {
        "sites": slice_mux_sites,
        "sites_with_delta": slice_mux_sites,
        "ops_before": sum(before.values()),
        "ops_after": sum(after_ops.values()),
        "ops_removed": slice_mux_delta,
        "active_removed": active_removed,
        "groups": slice_groups,
        "width_classes": collections.Counter(),
        "host_kinds": collections.Counter(),
        "fanout": collections.Counter(),
        "algebra_pushes": opt_stats.get("slice_mux", 0),
    }
    # Fill usage breakdown for slice(mux) by host.
    ctx_a = opt._Ctx(eir, collections.Counter(), algebra=True)

    def slice_mux_candidate(t):
        x = t["args"][0]
        lsb = t.get("lsb", 0)
        width = t["width"]
        if lsb + width > x["width"]:
            return None
        arms = [opt._simplify(opt._mk("slice", width, False, [arm],
                                      lsb=lsb), ctx_a)
                for arm in x["args"][1:]]
        cand = opt._mk("mux", width, t["signed"], [x["args"][0]] + arms)
        if opt.tree_ops(cand) < opt.tree_ops(t):
            return cand
        return None

    for host in cen.roots():
        stack = [host[5]]
        while stack:
            t = stack.pop()
            if not isinstance(t, dict) or "op" not in t:
                continue
            if t["op"] == "slice" and t["args"][0].get("op") == "mux":
                if slice_mux_candidate(t) is not None:
                    tables["slice_mux"]["sites_with_delta"] += 1
                tables["slice_mux"]["width_classes"][
                    width_class(host[3]["width"] if host[0] == "node"
                                else 0)] += 1
                tables["slice_mux"]["host_kinds"][host[2]] += 1
                fan = cen.fanout.get(host[1], 0) if host[0] == "node" else 0
                tables["slice_mux"]["fanout"][
                    ("0" if fan == 0 else "1" if fan == 1 else
                     "2-4" if fan <= 4 else ">4")] += 1
            stack.extend(t.get("args", ()))

    active_after = active_before - active_removed
    serial = cen.serialize(tables)
    for row in serial.values():
        if active_before:
            row["active_removed_pct"] = round(
                100.0 * row["active_removed"] / active_before, 2)
        row["static_removed_pct"] = round(
            100.0 * row["ops_removed"] / max(1, sum(before.values())), 2)
    result = {
        "format": "gsim-sv-p3-census",
        "version": 1,
        "eir": os.path.abspath(args.eir),
        "groups": os.path.abspath(args.groups),
        "activity_source": cen.activity_source,
        "groups_total": n_groups,
        "static_tree_ops": sum(before.values()),
        "active_ops_estimate": round(active_before, 2),
        "algebra_after_static": sum(after_ops.values()),
        "algebra_after_active": round(active_after, 2),
        "algebra_stats": dict(opt_stats),
        "candidates": serial,
        "wide": wide_census(cen),
    }
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.out:
        with open(args.out, "w") as handle:
            handle.write(text)
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
