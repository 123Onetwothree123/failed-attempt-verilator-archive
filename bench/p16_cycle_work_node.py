#!/usr/bin/env python3
"""P16: per-cycle slice work, node-level RepCut replication.

The activity trace gives, per group and per cycle, whether the group body ran.
Combining it with a node-level replication map (each comb node is computed by
the partitions that own a landmark in its forward cone) gives, per cycle and
per partition, the work that partition does.  This is the activity-aware RepCut
upper bound: one barrier per cycle, no cross-slice field traffic.

Group-level replication is also evaluated (`--level group`) because a first
prototype would duplicate whole group bodies; the difference bounds the cost of
re-clustering the graph per partition.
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
    nrec = (len(raw) - 16) // nw
    return ng, nw, np.frombuffer(raw, dtype=np.uint8, count=nrec * nw,
                                 offset=16).reshape(nrec, nw)


def group_cones(eir, anc, nid):
    b = cone_of(eir, anc, nid)
    gs = {eir.group_of(nid)}
    while b:
        low = b & -b
        gs.add(eir.node_group[low.bit_length() - 1])
        b ^= low
    return frozenset(gs)


def greedy_set(items, cones, w, P):
    """Balance-first greedy over items with set-valued cones."""
    replica = [set() for _ in range(P)]
    load = [0.0] * P
    owner = {}
    for it in sorted(items, key=lambda x: -w[x]):
        cone = cones[it]
        nb = len(cone)
        best = None
        for p in range(P):
            new = 1.0 - len(cone & replica[p]) / nb if nb else 1.0
            marg = w[it] * new
            after = list(load)
            after[p] += marg
            score = (max(after), sum(after), p)
            if best is None or score < best[0]:
                best = (score, p, marg)
        _, p, marg = best
        owner[it] = p
        load[p] += marg
        replica[p] |= cone
    return owner


def greedy_bits(items, cones, w, P):
    """Balance-first greedy over items with int-bitmask cones."""
    replica = [0] * P
    load = [0.0] * P
    owner = {}
    nb = {it: cones[it].bit_count() for it in items}
    for it in sorted(items, key=lambda x: -w[x]):
        cone = cones[it]
        best = None
        for p in range(P):
            new = 1.0 - (cone & replica[p]).bit_count() / nb[it] if nb[it] \
                else 1.0
            marg = w[it] * new
            after = list(load)
            after[p] += marg
            score = (max(after), sum(after), p)
            if best is None or score < best[0]:
                best = (score, p, marg)
        _, p, marg = best
        owner[it] = p
        load[p] += marg
        replica[p] |= cone
    return owner


def contiguous(items, w, P):
    order = sorted(items)
    tot = sum(w[x] for x in order)
    o = {}
    p = 0
    acc = 0.0
    for x in order:
        o[x] = p
        acc += w[x]
        if acc >= tot * (p + 1) / P and p < P - 1:
            p += 1
    return o


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--eir", default="out/eir/npc.eir.json")
    ap.add_argument("--groups", default="out/eir/npc.groups.g192.json")
    ap.add_argument("--gcount", default="out/p16/pp_stats.txt")
    ap.add_argument("--cmask", default="out/p16/cmask.bin")
    ap.add_argument("--out", default="bench/results/p16/cycle_work_node.json")
    ap.add_argument("--ns-per-op", type=float, default=0.1200)
    ap.add_argument("--chunk", type=int, default=100000)
    ap.add_argument("--level", choices=("node", "group", "both"),
                    default="both")
    ap.add_argument("--barrier-ns", default="98,200,300,420")
    args = ap.parse_args(argv)

    eir = Eir(args.eir, args.groups)
    anc = build_anc_comb(eir)
    ng, nw, masks = read_cmask(args.cmask)
    nrec = masks.shape[0]
    ncycles = nrec // 2
    assert ng == eir.ngroups
    gcount = load_gcount(args.gcount, ng)
    act = np.array(gcount, dtype=np.float64) / ncycles

    ops = np.zeros(ng)
    for i in range(eir.n):
        ops[eir.node_group[i]] += eir.ops[i]
    for s in range(eir.nsink):
        ops[eir.sink_group[s]] += eir.sink_ops[s]
    gw = ops * act
    act_n = np.zeros(eir.n)
    for i in range(eir.n):
        act_n[i] = gcount[eir.node_group[i]] / ncycles
    nops = np.array([eir.ops[i] * act_n[i] for i in range(eir.n)])

    regs = [r for r in range(eir.n) if eir.kind[r] == "reg"]
    lg = sorted({eir.node_group[r] for r in regs}
                | {eir.sink_group[s] for s in range(eir.nsink)})
    gcones = {}
    for g in lg:
        s = set()
        for r in regs:
            if eir.node_group[r] == g:
                s |= group_cones(eir, anc, r)
        for si in range(eir.nsink):
            if eir.sink_group[si] == g:
                s |= group_cones(eir, anc, eir.n + si)
        gcones[g] = frozenset(s)
    gw_full = {g: sum(gw[x] for x in gcones[g]) + gw[g] for g in lg}

    rcone = {r: cone_of(eir, anc, r) for r in regs}
    rw = {r: weighted(rcone[r], nops) + eir.ops[r] * act_n[r] for r in regs}

    def node_weights(owner_reg, P, sink_owner):
        mask = [0] * eir.n
        for i in range(eir.n - 1, -1, -1):
            k = eir.kind[i]
            if k == "input":
                continue
            if k == "reg":
                mask[i] = 1 << owner_reg[i]
                continue
            m = 0
            for c in eir.consumers[i]:
                if c < eir.n:
                    if eir.kind[c] == "reg":
                        m |= 1 << owner_reg[c]
                    else:
                        m |= mask[c]
                else:
                    m |= 1 << sink_owner[c - eir.n]
            mask[i] = m
        cover = [0] * P
        for r in regs:
            cover[owner_reg[r]] |= rcone[r]
        for o in eir.output_nodes:
            if mask[o] == 0:
                best, bp = -1, 0
                for p in range(P):
                    c = (cover[p] & ((1 << o) | anc[o])).bit_count()
                    if c > best:
                        best, bp = c, p
                mask[o] = 1 << bp
        W = np.zeros((P, ng), dtype=np.float32)
        rep = 0
        for i in range(eir.n):
            k = eir.kind[i]
            g = eir.node_group[i]
            if k == "reg":
                W[owner_reg[i], g] += eir.ops[i]
            elif eir.is_comb(i):
                m = mask[i]
                if m == 0:
                    W[0, g] += eir.ops[i]
                    continue
                rep += eir.ops[i] * (m.bit_count() - 1)
                for p in range(P):
                    if m >> p & 1:
                        W[p, g] += eir.ops[i]
        for s in range(eir.nsink):
            W[sink_owner[s], eir.sink_group[s]] += eir.sink_ops[s]
        return W, rep

    def group_weights(owner, P):
        gm = [0] * ng
        mask = [0] * eir.n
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
        for i in range(eir.n):
            if eir.is_comb(i):
                gm[eir.node_group[i]] |= mask[i]
        for g, p in owner.items():
            gm[g] |= 1 << p
        for g in range(ng):
            if gm[g] == 0:
                gm[g] = 1
        W = np.zeros((P, ng), dtype=np.float32)
        for g in range(ng):
            for p in range(P):
                if gm[g] >> p & 1:
                    W[p, g] = ops[g]
        rep = sum(ops[g] * (bin(gm[g]).count("1") - 1) for g in range(ng))
        return W, rep

    nbars = [float(x) for x in args.barrier_ns.split(",")]
    out = {"ncycles": ncycles, "total_group_ops": float(ops.sum()),
           "t1_ops_per_cycle": float(act @ ops), "results": []}
    t1 = out["t1_ops_per_cycle"] * args.ns_per_op / 1000.0
    base_static = float(sum(eir.ops[i] for i in range(eir.n)
                            if eir.is_comb(i)))

    def run(P, name, level, owner_reg, sink_owner, W, rep):
        slice_sum = np.zeros(P)
        maxsum = 0.0
        mx_by_cycle = np.zeros(ncycles)
        tot_by_cycle = np.zeros(ncycles)
        for s in range(0, nrec, args.chunk):
            blk = np.unpackbits(masks[s:s + args.chunk], axis=1)
            blk = blk[:, :ng].astype(np.float32)
            work = blk @ W.T
            mx = work.max(axis=1)
            maxsum += float(mx.sum())
            slice_sum += work.sum(axis=0)
            b = s // 2
            ncy = len(mx) // 2
            mx_by_cycle[b:b + ncy] = mx[0:2 * ncy:2] + mx[1:2 * ncy:2]
            tot_by_cycle[b:b + ncy] = (work[0:2 * ncy:2].sum(axis=1)
                                       + work[1:2 * ncy:2].sum(axis=1))
        total_active = float((act @ ops) * ncycles)
        r = {
            "P": P, "strategy": name, "level": level,
            "replication_static": rep / base_static,
            "replication_active": float(slice_sum.sum() / total_active - 1),
            "slice_active_ops_per_cycle": [float(x / ncycles)
                                           for x in slice_sum],
            "mean_max_ops_per_cycle": maxsum / ncycles,
            "mean_total_ops_per_cycle": float(tot_by_cycle.mean()),
            "max_over_total_p50": float(np.median(
                mx_by_cycle / np.maximum(tot_by_cycle, 1))),
            "max_over_total_p90": float(np.percentile(
                mx_by_cycle / np.maximum(tot_by_cycle, 1), 90)),
            "regs_per_slice": [int((np.array([owner_reg[r] for r in regs])
                                    == p).sum()) for p in range(P)],
        }
        pc = r["mean_max_ops_per_cycle"] * args.ns_per_op / 1000.0
        r["pred"] = {("bar%d" % int(b)): t1 / (pc + 2 * b / 1000.0)
                     for b in nbars}
        out["results"].append(r)
        print("%-2d %-11s %-5s Rsta %5.3f Ract %5.3f max %7.0f/%7.0f "
              "(x%4.2f) p90 %.2f | x98 %4.2f x200 %4.2f x300 %4.2f x420 %4.2f"
              % (P, name, level, r["replication_static"],
                 r["replication_active"], r["mean_max_ops_per_cycle"],
                 r["mean_total_ops_per_cycle"],
                 r["mean_total_ops_per_cycle"]
                 / r["mean_max_ops_per_cycle"], r["max_over_total_p90"],
                 r["pred"]["bar98"], r["pred"]["bar200"],
                 r["pred"].get("bar300", 0), r["pred"]["bar420"]), flush=True)

    for P in (1, 2, 4, 8):
        if P == 1:
            orr = {r: 0 for r in regs}
            W, rep = node_weights(orr, 1, [0] * eir.nsink)
            run(1, "trivial", "node", orr, [0] * eir.nsink, W, rep)
            continue
        if args.level in ("node", "both"):
            maps = {
                "greedy_reg": greedy_bits(regs, rcone, rw, P),
                "contig_reg": contiguous(regs, rw, P),
                "rr_reg": {r: i % P for i, r in enumerate(regs)},
            }
            for name, o in maps.items():
                so = [s % P for s in range(eir.nsink)]
                W, rep = node_weights(o, P, so)
                run(P, name, "node", o, so, W, rep)
        if args.level in ("group", "both"):
            maps = {
                "greedy_grp": greedy_set(lg, gcones, gw_full, P),
                "rr_grp": {g: i % P for i, g in enumerate(sorted(lg))},
                "contig_grp": contiguous(lg, gw_full, P),
            }
            for name, o in maps.items():
                oreg = {r: o[eir.node_group[r]] for r in regs}
                so = [o[eir.sink_group[s]] for s in range(eir.nsink)]
                W, rep = group_weights(o, P)
                run(P, name, "group", oreg, so, W, rep)

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    json.dump(out, open(args.out, "w"), indent=1)


if __name__ == "__main__":
    main()
