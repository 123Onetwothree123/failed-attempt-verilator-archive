#!/usr/bin/env python3
"""P16: RepCut-style replication feasibility on NPC (read-only measurement).

From the EIR + group file + per-group activity counts, computes for a
register-ownership partition:

  * how much combinational logic must be replicated so that no intra-cycle
    value crosses a partition boundary (RepCut's premise),
  * per-slice activity-weighted work and imbalance,
  * external register reads per cycle (free in RepCut: read after barrier),
  * boundary comb edges and their estimated change rate per cycle,
  * a predicted speedup against the measured T=1.

Model (matches RepCut, ASPLOS'23, applied to the EIR):

  landmark   reg node (next-state tree) or sink; a top-output node that no
             other node reads is assigned to the partition that already
             computes most of its cone.
  owner      partition owning a landmark.  Register *values* are shared after
             the cycle barrier, so a register leaf is never replicated.
  mask(n)    bitmask of partitions that must evaluate comb node n: the
             partitions owning a landmark reachable forward from n.  The
             forward walk stops at reg nodes (their value is shared state).
  replicate  sum over comb nodes of ops(n) * (popcount(mask(n)) - 1).
"""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path


def tree_ops(t):
    if t is None or "node" in t or "const" in t:
        return 0
    return 1 + sum(tree_ops(a) for a in t.get("args", ()))


def tree_leaves(t, out):
    if t is None:
        return
    if "node" in t:
        out.add(t["node"])
        return
    for a in t.get("args", ()):
        tree_leaves(a, out)


class Eir:
    def __init__(self, path, groups_path):
        obj = json.load(open(path))
        self.obj = obj
        self.nodes = obj["nodes"]
        self.n = len(self.nodes)
        g = json.load(open(groups_path))
        self.node_group = g["node_group"]
        self.ngroups = len(g["groups"])
        self.ops = [0] * self.n
        self.leaves = [None] * self.n
        self.kind = [None] * self.n
        for nd in self.nodes:
            i = nd["id"]
            self.kind[i] = nd["kind"]
            self.ops[i] = tree_ops(nd["expr"])
            ls = set()
            tree_leaves(nd["expr"], ls)
            self.leaves[i] = ls
        self.sinks = obj["sinks"]
        self.nsink = len(self.sinks)
        self.sink_ops = []
        self.sink_leaves = []
        for s in self.sinks:
            ls = set()
            o = 0
            for key in ("addr", "data", "enable"):
                tree_leaves(s.get(key), ls)
                o += tree_ops(s.get(key))
            for t in s.get("args", ()):
                tree_leaves(t, ls)
                o += tree_ops(t)
            self.sink_leaves.append(ls)
            self.sink_ops.append(o)
        self.outputs = set(obj.get("outputs", []))
        self.output_nodes = [nd["id"] for nd in self.nodes
                             if nd["kind"] == "comb"
                             and nd.get("var") in self.outputs]
        self.consumers = defaultdict(list)
        for i in range(self.n):
            for l in self.leaves[i]:
                self.consumers[l].append(i)
        for sid in range(self.nsink):
            for l in self.sink_leaves[sid]:
                self.consumers[l].append(self.n + sid)
        self.sink_group = [g["sink_group"][s] for s in range(self.nsink)]

    def is_comb(self, i):
        return i < self.n and self.kind[i] in ("comb", "mem_read")

    def group_of(self, i):
        if i < self.n:
            return self.node_group[i]
        return self.sink_group[i - self.n]

    def expr_leaves(self, i):
        if i < self.n:
            return self.leaves[i]
        return self.sink_leaves[i - self.n]


def load_gcount(path, ngroups):
    txt = Path(path).read_text()
    m = re.search(r"^GCOUNT(.*)$", txt, re.M)
    if not m:
        raise SystemExit("no GCOUNT line in %s" % path)
    vals = [int(x) for x in m.group(1).split()]
    if len(vals) != ngroups:
        raise SystemExit("GCOUNT has %d values, expected %d" %
                         (len(vals), ngroups))
    return vals


def build_anc_comb(eir):
    anc = [0] * eir.n
    for i in range(eir.n):
        if not eir.is_comb(i):
            continue
        b = 0
        for l in eir.leaves[i]:
            if eir.is_comb(l):
                b |= (1 << l) | anc[l]
        anc[i] = b
    return anc


def cone_of(eir, anc, nid):
    b = 0
    for l in eir.expr_leaves(nid):
        if eir.is_comb(l):
            b |= (1 << l) | anc[l]
    return b


def weighted(bits, w):
    s = 0.0
    while bits:
        low = bits & -bits
        s += w[low.bit_length() - 1]
        bits ^= low
    return s


def masks_for(eir, owner_reg, sink_owner, P, cover):
    """mask[n] = partitions that need comb node n."""
    N = eir.n
    mask = [0] * N
    for i in range(N - 1, -1, -1):
        k = eir.kind[i]
        if k == "input":
            continue
        if k == "reg":
            mask[i] = 1 << owner_reg[i]
            continue
        m = 0
        for c in eir.consumers[i]:
            if c < N:
                if eir.kind[c] == "reg":
                    m |= 1 << owner_reg[c]
                else:
                    m |= mask[c]
            else:
                m |= 1 << sink_owner[c - N]
        mask[i] = m
    # output aliases: give each to the partition covering most of its cone
    for o in eir.output_nodes:
        if mask[o] == 0:
            best, bp = -1, 0
            for p in range(P):
                if cover[p]:
                    c = (cover[p] & ((1 << o) | anc_global[o])).bit_count()
                    if c > best:
                        best, bp = c, p
            mask[o] = 1 << bp
    return mask


def analyse(eir, mask, owner_reg, sink_owner, P, act, ns_per_op,
            barrier_ns, nbar):
    N = eir.n
    w = [eir.ops[i] * act[i] for i in range(N)]
    comb = [i for i in range(N) if eir.is_comb(i)]
    base_static = sum(eir.ops[i] for i in comb)
    base_active = sum(w[i] for i in comb)
    pc = [m.bit_count() for m in mask]
    rep_static = sum(eir.ops[i] * (pc[i] - 1) for i in comb)
    rep_active = sum(w[i] * (pc[i] - 1) for i in comb)
    slice_w = [0.0] * P
    slice_s = [0] * P
    for i in comb:
        k = pc[i]
        if k == 0:
            continue
        if k == 1:
            p = mask[i].bit_length() - 1
            slice_w[p] += w[i]
            slice_s[p] += eir.ops[i]
        else:
            for p in range(P):
                if mask[i] >> p & 1:
                    slice_w[p] += w[i]
                    slice_s[p] += eir.ops[i]
    for i in range(N):
        if eir.kind[i] == "reg":
            p = owner_reg[i]
            slice_w[p] += w[i]
            slice_s[p] += eir.ops[i]
    for sid in range(eir.nsink):
        p = sink_owner[sid]
        slice_w[p] += eir.sink_ops[sid] * act[N + sid]
        slice_s[p] += eir.sink_ops[sid]
    ext_reg = [0.0] * P
    comb_cut = [0.0] * P
    for i in comb:
        if not mask[i]:
            continue
        parts = [p for p in range(P) if mask[i] >> p & 1]
        for l in eir.leaves[i]:
            if eir.kind[l] == "reg":
                for p in parts:
                    if owner_reg[l] != p:
                        ext_reg[p] += act[i]
            elif eir.is_comb(l):
                for p in parts:
                    if not (mask[l] >> p & 1):
                        comb_cut[p] += act[i]
    mean_total = (base_active + sum(w[i] for i in range(N)
                                    if eir.kind[i] == "reg")
                  + sum(eir.sink_ops[s] * act[N + s] for s in range(eir.nsink)))
    t1 = mean_total * ns_per_op / 1000.0
    per = max(slice_w) * ns_per_op / 1000.0
    bar = nbar * barrier_ns / 1000.0
    return {
        "P": P,
        "replication_static": rep_static / base_static if base_static else 1.0,
        "replication_active": rep_active / base_active if base_active else 1.0,
        "slice_active_ops": slice_w,
        "slice_static_ops": slice_s,
        "slice_frac": [x / sum(slice_w) for x in slice_w] if sum(slice_w)
        else [0.0] * P,
        "imbalance": (max(slice_w) / (sum(slice_w) / P)) if sum(slice_w)
        else 0.0,
        "ext_reg_reads_per_cycle": ext_reg,
        "comb_cut_reads_per_cycle": comb_cut,
        "mean_total_active_ops": mean_total,
        "t1_us_per_cycle": t1,
        "slice_us_per_cycle": per,
        "barrier_us_per_cycle": bar,
        "pred_speedup": t1 / (per + bar) if (per + bar) else 0.0,
        "nbar": nbar,
        "barrier_ns": barrier_ns,
        "ns_per_op": ns_per_op,
        "popcount_hist": {k: pc.count(k) for k in sorted(set(pc))},
    }


def assign_contiguous(eir, landmarks, cones, cw, P, key):
    order = sorted(landmarks, key=key)
    total = sum(cw[r] for r in order)
    owner = {}
    p = 0
    acc = 0.0
    for r in order:
        owner[r] = p
        acc += cw[r]
        if acc >= total * (p + 1) / P and p < P - 1:
            p += 1
    return owner


def assign_blockcyclic(eir, landmark_groups, P, K):
    """Group ids cut into K runs, run r -> slice r%P (MT's block-cyclic)."""
    owner = {}
    n = eir.ngroups
    for gl in landmark_groups:
        g = eir.group_of(gl)
        run = min(K - 1, g * K // n)
        owner[gl] = run % P
    return owner


def assign_greedy(eir, landmarks, cones, cw, P):
    """Affinity + balance greedy. Exact cone weights, bit-count overlap."""
    replica = [0] * P
    load = [0.0] * P
    nbits = {r: cones[r].bit_count() for r in landmarks}
    owner = {}
    order = sorted(landmarks, key=lambda r: -cw[r])
    for r in order:
        cone = cones[r]
        nb = nbits[r]
        best = None
        for p in range(P):
            if nb:
                new = 1.0 - (cone & replica[p]).bit_count() / nb
            else:
                new = 1.0
            marg = cw[r] * new
            score = (load[p] + marg, p)
            if best is None or score < best[0]:
                best = (score, p, marg)
        _, p, marg = best
        owner[r] = p
        load[p] += marg
        replica[p] |= cone
    return owner


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--eir", default="out/eir/npc.eir.json")
    ap.add_argument("--groups", default="out/eir/npc.groups.g192.json")
    ap.add_argument("--gcount", default="out/p16/pp_stats.txt")
    ap.add_argument("--out", default="bench/results/p16/feasibility.json")
    ap.add_argument("--ns-per-op", type=float, default=0.1200)
    ap.add_argument("--ncycles", type=int, default=1514230)
    args = ap.parse_args(argv)

    global anc_global
    eir = Eir(args.eir, args.groups)
    gcount = load_gcount(args.gcount, eir.ngroups)
    anc_global = build_anc_comb(eir)
    act = [0.0] * (eir.n + eir.nsink)
    for i in range(eir.n):
        act[i] = gcount[eir.node_group[i]] / args.ncycles
    for s in range(eir.nsink):
        act[eir.n + s] = gcount[eir.sink_group[s]] / args.ncycles
    wgt = [eir.ops[i] * act[i] for i in range(eir.n)]

    regs = [i for i in range(eir.n) if eir.kind[i] == "reg"]
    sinks = [eir.n + s for s in range(eir.nsink)]
    landmarks = regs + sinks
    cones = {r: cone_of(eir, anc_global, r) for r in landmarks}
    cw = {r: weighted(cones[r], wgt) + (wgt[r] if r < eir.n else 0.0)
          for r in landmarks}

    ncomb = sum(1 for i in range(eir.n) if eir.is_comb(i))
    out = {
        "n_regs": len(regs),
        "n_comb_nodes": ncomb,
        "F": sum(eir.ops),
        "ncycles": args.ncycles,
        "total_activations_per_cycle": 271.28,
        "results": [],
    }
    print("regs=%d comb_nodes=%d F=%d groups=%d" %
          (len(regs), ncomb, out["F"], eir.ngroups))

    strategies = {}
    for P in (1, 2, 4, 8):
        if P == 1:
            strategies[(P, "trivial")] = {r: 0 for r in landmarks}
            continue
        strategies[(P, "greedy")] = assign_greedy(eir, landmarks, cones, cw, P)
        strategies[(P, "contig_appear")] = assign_contiguous(
            eir, landmarks, cones, cw, P,
            key=lambda r: (-(1 if r >= eir.n else 0), r))
        for K in (8, 32):
            strategies[(P, "blkcyc%d" % K)] = assign_blockcyclic(
                eir, landmarks, P, K)

    for (P, name), owner in sorted(strategies.items()):
        owner_reg = {i: owner.get(i, 0) for i in regs}
        sink_owner = [owner.get(eir.n + s, 0) for s in range(eir.nsink)]
        cover = [0] * P
        for r in landmarks:
            cover[owner[r]] |= cones[r]
        mask = masks_for(eir, owner_reg, sink_owner, P, cover)
        for barrier_ns in ((0.0, 98.0, 200.0, 300.0) if P > 1 else (0.0,)):
            r = analyse(eir, mask, owner_reg, sink_owner, P, act,
                        args.ns_per_op, barrier_ns, 0 if P == 1 else 2)
            r["strategy"] = name
            out["results"].append(r)
        # per-slice register counts
        cnt = [0] * P
        for i in regs:
            cnt[owner_reg[i]] += 1
        out["results"][-1]["regs_per_slice"] = cnt

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    json.dump(out, open(args.out, "w"), indent=1)

    print("%-2s %-13s %5s %5s %5s %8s %8s %7s %7s %5s" % (
        "P", "strategy", "Rsta", "Ract", "imb", "maxslice", "extReg",
        "cutRd", "bar_ns", "x"))
    for r in out["results"]:
        print("%-2d %-13s %5.3f %5.3f %5.2f %8.0f %8.1f %7.1f %7.0f %5.2f"
              % (r["P"], r["strategy"], r["replication_static"],
                 r["replication_active"], r["imbalance"],
                 max(r["slice_active_ops"]),
                 max(r["ext_reg_reads_per_cycle"]),
                 max(r["comb_cut_reads_per_cycle"]), r["barrier_ns"],
                 r["pred_speedup"]))


if __name__ == "__main__":
    main()
