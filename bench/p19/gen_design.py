#!/usr/bin/env python3
"""Generate the P19 synthetic design suite as EIR + groups + owner maps.

Designs:
  A  32 independent 1024-level banks (delegates to bench/mt/synth/gen_synth.py)
  B  8 x 512-level chains sharing 8 slow configuration buses (RepCut case)
  C  8-stage pipeline, stage i reads stage i-1 in the same cycle
  D  4 x 512-level cores sharing one bus register, write every 10 cycles
  F  64 independent cones with per-cone LFSR gating (~20% active)

Every design has only clock/reset inputs, one 32-bit state register per chain,
and deterministic internal activity.  Groups are capped at 192 primitive ops
and never cross a design unit, so an owner map can place whole units on
slices.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "bench", "mt", "synth"))

WIDTH = 32
GROUP_OPS = 192


def const(value, width=WIDTH):
    return {"const": str(int(value) & ((1 << width) - 1)), "width": width,
            "signed": False}


def ref(nid):
    return {"node": nid}


def op(name, *args, width=WIDTH):
    return {"op": name, "width": width, "signed": False, "args": list(args)}


def tree_ops(tree):
    if "op" not in tree:
        return 0
    return 1 + sum(tree_ops(arg) for arg in tree.get("args", ()))


def tree_refs(tree):
    if "node" in tree:
        return [tree["node"]]
    out = []
    for arg in tree.get("args", ()):
        out.extend(tree_refs(arg))
    return out


def _k(*parts):
    h = 0x9E3779B1
    for part in parts:
        h ^= (int(part) * 0x85EBCA77) & 0xFFFFFFFF
        h = (h * 0x27D4EB2F) & 0xFFFFFFFF
        h ^= h >> 13
    return h | 1


def level_expr(prev, seed, level, ops_per_level, bus=None):
    if bus is not None:
        x = op("xor", prev, bus)
    else:
        x = op("xor", prev, const(_k(seed, level, 0)))
    for k in range(ops_per_level - 1):
        x = op("add" if k % 2 == 0 else "xor", x,
               const(_k(seed, level, k + 1)))
    return x


class Design:
    def __init__(self, name):
        self.name = name
        self.vars = [
            {"id": 0, "name": "clock", "width": 1, "signed": False,
             "kind": "input", "top": True, "direction": "input"},
            {"id": 1, "name": "reset", "width": 1, "signed": False,
             "kind": "input", "top": True, "direction": "input"},
        ]
        self.nodes = [
            {"id": 0, "kind": "input", "width": 1, "signed": False,
             "var": 0, "mem": None, "expr": None},
            {"id": 1, "kind": "input", "width": 1, "signed": False,
             "var": 1, "mem": None, "expr": None},
        ]
        self.units = []
        self.group_ops = {}

    def add_var(self, name, width, kind, top=False, init=None,
                direction=None):
        vid = len(self.vars)
        var = {"id": vid, "name": name, "width": width, "signed": False,
               "kind": kind, "top": top}
        if init is not None:
            var["init"] = str(init)
        if direction is not None:
            var["direction"] = direction
        self.vars.append(var)
        return vid

    def add_unit(self, name):
        unit = {"name": name, "comb": [], "regs": [], "groups": []}
        self.units.append(unit)
        return unit

    def add_comb(self, unit, expr, var=None, loc=None):
        nid = len(self.nodes)
        self.nodes.append({"id": nid, "kind": "comb", "width": WIDTH,
                           "signed": False, "var": var, "mem": None,
                           "expr": expr, "loc": loc})
        unit["comb"].append(nid)
        return nid

    def add_reg(self, unit, vid, expr, width=WIDTH, loc=None):
        nid = len(self.nodes)
        self.nodes.append({"id": nid, "kind": "reg", "width": width,
                           "signed": False, "var": vid, "mem": None,
                           "expr": expr, "loc": loc})
        unit["regs"].append(nid)
        return nid

    def node_ops(self, nid):
        return tree_ops(self.nodes[nid]["expr"])

    def finish_groups(self, group_ops=GROUP_OPS):
        groups = []
        node_group = [0] * len(self.nodes)
        for unit in self.units:
            start = len(groups)
            chunk = []
            chunk_ops = 0
            for nid in unit["comb"]:
                nops = self.node_ops(nid)
                if chunk and chunk_ops + nops > group_ops:
                    groups.append({"id": len(groups), "nodes": chunk,
                                   "sinks": []})
                    chunk = []
                    chunk_ops = 0
                chunk.append(nid)
                chunk_ops += nops
            if chunk:
                groups.append({"id": len(groups), "nodes": chunk,
                               "sinks": []})
            if unit["regs"]:
                groups.append({"id": len(groups), "nodes": list(unit["regs"]),
                               "sinks": []})
            unit["groups"] = list(range(start, len(groups)))
            for gid in unit["groups"]:
                grp = groups[gid]
                for nid in grp["nodes"]:
                    node_group[nid] = gid
                self.group_ops[gid] = sum(self.node_ops(n)
                                          for n in grp["nodes"])
        stats = self.stats()
        groups_obj = {
            "format": "gsim-sv-eir-groups",
            "version": 1,
            "cap": group_ops,
            "node_group": node_group,
            "sink_group": [],
            "groups": groups,
            "stats": {
                "groups": len(groups),
                "cut_edges": self.cut_edges(node_group),
                "max_ops": max(self.group_ops.values(), default=0),
                "node_cap": 0,
                "op_cap": group_ops,
            },
        }
        return groups_obj

    def stats(self):
        ops = sum(tree_ops(n["expr"]) for n in self.nodes
                  if n.get("expr") is not None)
        return {
            "F": ops,
            "M": len(self.nodes),
            "M_comb": sum(1 for n in self.nodes if n["kind"] == "comb"),
            "M_state": sum(1 for n in self.nodes
                           if n["kind"] in ("input", "reg")),
            "R": sum(1 for n in self.nodes if n["kind"] == "reg"),
            "M_sink": 0,
        }

    def cut_edges(self, node_group):
        total = 0
        for node in self.nodes:
            if not node.get("expr"):
                continue
            for r in tree_refs(node["expr"]):
                if self.nodes[r]["kind"] in ("comb", "mem_read"):
                    total += node_group[r] != node_group[node["id"]]
        return total

    def finish_eir(self, design_name):
        outputs = [0, 1] + [v["id"] for v in self.vars
                            if v.get("direction") == "output"]
        return {
            "format": "gsim-sv-eir",
            "version": 1,
            "design": design_name,
            "clock": "clock",
            "reset": "reset",
            "reset_active_high": True,
            "vars": self.vars,
            "nodes": self.nodes,
            "sinks": [],
            "outputs": sorted(outputs),
            "stats": self.stats(),
        }


def assign_owners(units, threads):
    unit_groups = [(u["name"], list(u["groups"])) for u in units
                   if u["groups"]]
    counts = [len(gs) for _, gs in unit_groups]
    if threads <= len(unit_groups):
        n = len(counts)
        prefix = [0]
        for c in counts:
            prefix.append(prefix[-1] + c)
        inf = float("inf")
        dp = [[inf] * (n + 1) for _ in range(threads + 1)]
        cut = [[0] * (n + 1) for _ in range(threads + 1)]
        dp[0][0] = 0
        for k in range(1, threads + 1):
            for i in range(1, n + 1):
                for j in range(k - 1, i):
                    cost = max(dp[k - 1][j], prefix[i] - prefix[j])
                    if cost < dp[k][i]:
                        dp[k][i] = cost
                        cut[k][i] = j
        bounds = []
        i = n
        for k in range(threads, 0, -1):
            j = cut[k][i]
            bounds.append((j, i))
            i = j
        bounds.reverse()
        unit_owner = [0] * n
        for q, (lo, hi) in enumerate(bounds):
            for u in range(lo, hi):
                unit_owner[u] = q
        owner = []
        for (_, gs), own in zip(unit_groups, unit_owner):
            owner.extend([own] * len(gs))
    else:
        total = sum(counts)
        owner = []
        for pos in range(total):
            owner.append(min(threads - 1, pos * threads // total))
    if sorted(set(owner)) != list(range(threads)):
        raise SystemExit("owner map leaves an empty slice for T=%d" % threads)
    return owner


def cross_stats(design, groups_obj, owner):
    node_group = groups_obj["node_group"]
    pairs = 0
    fields = set()
    for node in design.nodes:
        if not node.get("expr"):
            continue
        for r in tree_refs(node["expr"]):
            if design.nodes[r]["kind"] not in ("comb", "mem_read"):
                continue
            if node_group[r] == node_group[node["id"]]:
                continue
            if owner[node_group[r]] != owner[node_group[node["id"]]]:
                pairs += 1
                fields.add(r)
    return {"cross_pairs": pairs, "cross_fields": len(fields)}


def build_A(banks=32, levels=1024):
    import gen_synth
    eir, groups, total_ops = gen_synth.build_eir(banks, levels, group_ops=0)
    return eir, groups, None, {"ops_per_cycle": total_ops}


def build_B(parts=8, levels=512, ops_per_level=4, cfg=8, period=1000,
            repcut=False):
    d = Design("B")
    part_regs = [d.add_var("r%d" % p, WIDTH, "reg", init=0)
                 for p in range(parts)]
    cfg_regs = [d.add_var("cfg%d" % c, WIDTH, "reg", init=_k(c, 7) & 0xFF)
                for c in range(cfg)]
    cnt_reg = d.add_var("cfgcnt", 16, "reg", init=0)
    out_vars = [d.add_var("out%d" % p, WIDTH, "output", top=True,
                          direction="output") for p in range(parts)]
    cfg_out = [d.add_var("cfg_bus%d" % c, WIDTH, "output", top=True,
                         direction="output") for c in range(cfg)]

    control = d.add_unit("control")
    n_pre = cfg * parts if repcut else cfg
    n_bus = len(d.nodes) + n_pre + parts * levels
    cnt_nid = n_bus + cfg
    part_nid = cnt_nid + 1
    bus_ids = None
    if not repcut:
        bus_ids = [d.add_comb(control, op("xor", {"node": n_bus + c},
                                          const(_k(c, 99))), var=cfg_out[c])
                   for c in range(cfg)]
    tails = []
    for p in range(parts):
        unit = d.add_unit("part%d" % p)
        local = None
        if repcut:
            local = [d.add_comb(unit, op("xor", {"node": n_bus + c},
                                         const(_k(c, 99))),
                                var=cfg_out[c] if p == 0 else None,
                                loc="B:part%d:cfg%d" % (p, c))
                     for c in range(cfg)]
        prev = {"node": part_nid + p}
        for level in range(levels):
            if level % 64 == 0:
                if repcut:
                    bus = {"node": local[(p + level // 64) % cfg]}
                else:
                    bus = {"node": bus_ids[(p + level // 64) % cfg]}
            else:
                bus = None
            tail = d.add_comb(unit,
                              level_expr(prev, p, level, ops_per_level,
                                         bus=bus),
                              var=out_vars[p] if level == levels - 1 else None,
                              loc="B:part%d:%d" % (p, level))
            prev = {"node": tail}
        tails.append(tail)
    for c in range(cfg):
        d.add_reg(control, cfg_regs[c],
                  op("mux",
                     op("eq", {"node": cnt_nid}, const(period - 1), width=1),
                     op("add", {"node": n_bus + c}, const(_k(c, 13))),
                     {"node": n_bus + c}))
    d.add_reg(control, cnt_reg,
              op("mux",
                 op("eq", {"node": cnt_nid}, const(period - 1), width=1),
                 const(0, 16),
                 op("add", {"node": cnt_nid}, const(1, 16))),
              width=16)
    for p in range(parts):
        d.add_reg(d.units[1 + p], part_regs[p], {"node": tails[p]})
    groups = d.finish_groups()
    return d, groups, {"ops_per_cycle": parts * levels * ops_per_level}


def build_C(stages=8, levels=256, ops_per_level=8):
    d = Design("C")
    stage_regs = [d.add_var("r%d" % s, WIDTH, "reg", init=0)
                  for s in range(stages)]
    out_vars = [d.add_var("out%d" % s, WIDTH, "output", top=True,
                          direction="output") for s in range(stages)]
    reg_base = len(d.nodes) + stages * levels
    units = []
    tails = []
    prev_tail = None
    for s in range(stages):
        unit = d.add_unit("stage%d" % s)
        prev = {"node": reg_base + s}
        for level in range(levels):
            if level == 0:
                if prev_tail is None:
                    x = op("xor", prev, const(_k(s, level, 5)))
                else:
                    x = op("xor", prev, {"node": prev_tail})
                for k in range(ops_per_level - 1):
                    x = op("add" if k % 2 == 0 else "xor", x,
                           const(_k(s, level, k + 1)))
            else:
                x = level_expr(prev, s, level, ops_per_level)
            tail = d.add_comb(unit, x,
                              var=out_vars[s] if level == levels - 1 else None,
                              loc="C:stage%d:%d" % (s, level))
            prev = {"node": tail}
        units.append(unit)
        tails.append(tail)
        prev_tail = tail
    for s in range(stages):
        d.add_reg(units[s], stage_regs[s], {"node": tails[s]})
    groups = d.finish_groups()
    return d, groups, {"ops_per_cycle": stages * levels * ops_per_level}


def build_D(cores=4, levels=512, ops_per_level=8, period=10, repcut=False):
    d = Design("D")
    core_regs = [d.add_var("r%d" % c, WIDTH, "reg", init=0)
                 for c in range(cores)]
    bus_reg = d.add_var("bus", WIDTH, "reg", init=0)
    cnt_reg = d.add_var("buscnt", 4, "reg", init=0)
    out_vars = [d.add_var("out%d" % c, WIDTH, "output", top=True,
                          direction="output") for c in range(cores)]
    bus_out = d.add_var("bus_bus", WIDTH, "output", top=True,
                        direction="output")

    n_pre = cores if repcut else 1
    reg_base = len(d.nodes) + n_pre + cores * levels
    bus_nid = None
    if not repcut:
        bus_nid = d.add_comb(d.add_unit("bus"),
                             op("xor", {"node": reg_base}, const(_k(7, 3))),
                             var=bus_out)
    units = []
    for c in range(cores):
        unit = d.add_unit("core%d" % c)
        if repcut:
            local = d.add_comb(unit, op("xor", {"node": reg_base},
                                        const(_k(7, 3))),
                               var=bus_out if c == 0 else None,
                               loc="D:core%d:bus" % c)
            bus = {"node": local}
        else:
            bus = {"node": bus_nid}
        prev = {"node": reg_base + 2 + c}
        for level in range(levels):
            if level == 0:
                x = op("xor", prev, bus)
                for k in range(ops_per_level - 1):
                    x = op("add" if k % 2 == 0 else "xor", x,
                           const(_k(c, level, k + 1)))
            else:
                x = level_expr(prev, c, level, ops_per_level)
            tail = d.add_comb(unit, x,
                              var=out_vars[c] if level == levels - 1 else None,
                              loc="D:core%d:%d" % (c, level))
            prev = {"node": tail}
        units.append(unit)
        unit["tail"] = tail
    cond = op("eq", {"node": reg_base + 1}, const(period - 1), width=1)
    bus_unit = d.add_unit("busregs")
    d.add_reg(bus_unit, bus_reg,
              op("mux", cond,
                 op("xor", {"node": reg_base},
                    op("add", {"node": reg_base + 1}, const(_k(3, 5)))),
                 {"node": reg_base}))
    d.add_reg(bus_unit, cnt_reg,
              op("mux", cond, const(0, 4),
                 op("add", {"node": reg_base + 1}, const(1, 4)), width=4),
              width=4)
    for c in range(cores):
        d.add_reg(units[c], core_regs[c], {"node": units[c]["tail"]})
    groups = d.finish_groups()
    return d, groups, {"ops_per_cycle": cores * levels * ops_per_level}


def build_F(cones=64, levels=96, ops_per_level=16, threshold=4):
    d = Design("F")
    cone_regs = [d.add_var("r%d" % c, WIDTH, "reg", init=_k(c, 1) & 0xFF)
                 for c in range(cones)]
    hold_regs = [d.add_var("h%d" % c, WIDTH, "reg", init=0)
                 for c in range(cones)]
    lfsr_regs = [d.add_var("l%d" % c, WIDTH, "reg", init=_k(c, 5) or 1)
                 for c in range(cones)]
    out_vars = [d.add_var("out%d" % c, WIDTH, "output", top=True,
                          direction="output") for c in range(cones)]
    reg_base = len(d.nodes) + cones * (levels + 1)
    units = []
    for c in range(cones):
        unit = d.add_unit("cone%d" % c)
        gate = op("lt",
                  op("and", op("shr", {"node": reg_base + 3 * c + 2},
                               const(8)), const(63)),
                  const(threshold), width=1)
        inp = d.add_comb(unit,
                         op("mux", gate,
                            op("xor", {"node": reg_base + 3 * c},
                               const(_k(c, 11))),
                            {"node": reg_base + 3 * c + 1}),
                         loc="F:cone%d:gate" % c)
        prev = {"node": inp}
        for level in range(levels):
            tail = d.add_comb(unit,
                              level_expr(prev, c, level, ops_per_level),
                              var=out_vars[c] if level == levels - 1 else None,
                              loc="F:cone%d:%d" % (c, level))
            prev = {"node": tail}
        units.append(unit)
        unit["tail"] = tail
        unit["inp"] = inp
    for c in range(cones):
        d.add_reg(units[c], cone_regs[c], {"node": units[c]["tail"]})
        d.add_reg(units[c], hold_regs[c], {"node": units[c]["inp"]})
        d.add_reg(units[c], lfsr_regs[c],
                  op("xor", op("mul", {"node": reg_base + 3 * c + 2},
                               const(1664525)), const(1013904223)))
    groups = d.finish_groups()
    return d, groups, {"ops_per_cycle": cones * levels * ops_per_level}


BUILDERS = {"B": build_B, "C": build_C, "D": build_D, "F": build_F,
            "Brc": lambda: build_B(repcut=True),
            "Drc": lambda: build_D(repcut=True)}


def build(design):
    if design == "A":
        import gen_synth
        eir, groups, _, meta = build_A()
        owners = {}
        for threads in (1, 2, 4, 8):
            gb = gen_synth.group_banks(groups, 32, 1024)
            owners[threads] = gen_synth.owner_map(32, threads, gb)
        return eir, groups, owners, {}, meta
    detect, groups, meta = BUILDERS[design]()
    eir = detect.finish_eir("p19_%s" % design)
    owners = {1: [0] * len(groups["groups"])}
    for threads in (2, 4, 8):
        owners[threads] = assign_owners(detect.units, threads)
    cross = {threads: cross_stats(detect, groups, owners[threads])
             for threads in (2, 4, 8)}
    return eir, groups, owners, cross, meta


def group_eir_ops(eir, groups, owner, threads):
    per = [0] * threads
    for gid, grp in enumerate(groups["groups"]):
        ops = sum(tree_ops(eir["nodes"][n]["expr"]) for n in grp["nodes"])
        per[owner[gid]] += ops
    return per


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--design", required=True,
                    choices=sorted(BUILDERS) + ["A"])
    ap.add_argument("--out-dir", default=None)
    args = ap.parse_args(argv)
    out_dir = args.out_dir or os.path.join("out", "p19", args.design)
    os.makedirs(out_dir, exist_ok=True)
    eir, groups, owners, cross, meta = build(args.design)
    from gen.eir import schema
    errors = schema.validate(eir)
    if errors:
        raise SystemExit("EIR schema errors: %s" % errors[:5])
    eir_path = os.path.join(out_dir, "design.eir.json")
    groups_path = os.path.join(out_dir, "design.groups.json")
    with open(eir_path, "w") as handle:
        json.dump(eir, handle, separators=(",", ":"))
        handle.write("\n")
    with open(groups_path, "w") as handle:
        json.dump(groups, handle, separators=(",", ":"))
        handle.write("\n")
    for threads, owner in owners.items():
        with open(os.path.join(out_dir, "owner_t%d.json" % threads), "w") as h:
            json.dump({"owner": owner}, h)
            h.write("\n")
    meta = dict(meta)
    meta.update({
        "design": args.design,
        "eir": eir_path,
        "groups": groups_path,
        "stats": eir["stats"],
        "group_stats": groups["stats"],
        "groups_n": len(groups["groups"]),
        "cross": {str(k): v for k, v in cross.items()},
        "slice_static_ops": {
            str(t): group_eir_ops(eir, groups, owners[t], t)
            for t in owners},
    })
    with open(os.path.join(out_dir, "meta.json"), "w") as handle:
        json.dump(meta, handle, indent=1, sort_keys=True)
        handle.write("\n")
    print(json.dumps(meta, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
