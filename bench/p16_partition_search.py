#!/usr/bin/env python3
"""P16: better register-ownership partitioners, judged on the real trace.

The first-pass greedy in p16_repcut_feasibility.py tracked an *approximate*
load (sum of cone weights times a novelty fraction), so its partitions were
not balanced on the actual replica-set work.  This script balances on the
exact union work of each partition's replica set, with two objectives:

  static   sum of static group ops in the replica set (burst-cycle balance)
  active   sum of activity-weighted group ops (mean-cycle balance)

and then evaluates the real per-cycle busiest-slice work on the full trace.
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
    return gs


def greedy_union(items, cones, w, P):
    """Greedy minimising the maximum exact union work of the replica sets."""
    replica = [set() for _ in range(P)]
    load = [0.0] * P
    owner = {}
    for it in sorted(items, key=lambda x: -w[x]):
        best = None
        for p in range(P):
            new = cones[it] - replica[p]
            marg = sum(w[g] for g in new)
            after = list(load)
            after[p] += marg
            score = (max(after), sum(after), p)
            if best is None or score < best[0]:
                best = (score, p, new, marg)
        _, p, new, marg = best
        owner[it] = p
        load[p] += marg
        replica[p] |= new
    return owner, load


def local_search(items, cones, w, P, owner, load, passes=4):
    """Move one item to another slice when it lowers the max union work."""
    replica = [set() for _ in range(P)]
    for it in items:
        replica[owner[it]] |= cones[it]
    load = [sum(w[g] for g in replica[p]) for p in range(P)]
    for _ in range(passes):
        moved = 0
        for it in items:
            cur = owner[it]
            if not replica[cur] - cones[it]:
                pass
            best = None
            for q in range(P):
                if q == cur:
                    continue
                newq = cones[it] - replica[q]
                keep = replica[cur] - cones[it]
                delta_q = sum(w[g] for g in newq)
                dl = list(load)
                dl[q] += delta_q
                dl[cur] = sum(w[g] for g in keep)
                score = (max(dl), sum(dl))
                if score < (max(load), sum(load)) and (best is None
                                                       or score < best[0]):
                    best = (score, q)
            if best is not None:
                q = best[1]
                replica[cur] -= cones[it]
                replica[q] |= cones[it]
                owner[it] = q
                load[cur] = sum(w[g] for g in replica[cur])
                load[q] = sum(w[g] for g in replica[q])
                moved += 1
        if not moved:
            break
    return owner, load


def node_weights(eir, anc, owner, P):
    """Node-level replication W[p][group] and static replication count."""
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
    cover = [0] * P
    for i in range(eir.n):
        if eir.kind[i] == "reg":
            cover[owner[eir.node_group[i]]] |= (1 << i)
    for o in eir.output_nodes:
        if mask[o] == 0:
            best, bp = -1, 0
            for p in range(P):
                c = (cover[p] & ((1 << o) | anc[o])).bit_count()
                if c > best:
                    best, bp = c, p
            mask[o] = 1 << bp
    W = np.zeros((P, eir.ngroups), dtype=np.float32)
    rep = 0
    for i in range(eir.n):
        k = eir.kind[i]
        g = eir.node_group[i]
        if k == "reg":
            W[owner[g], g] += eir.ops[i]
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
        W[owner[eir.sink_group[s]], eir.sink_group[s]] += eir.sink_ops[s]
    return W, rep


def evaluate(eir, masks, W, P, ncycles, chunk=100000):
    ng = eir.ngroups
    nrec = masks.shape[0]
    slice_sum = np.zeros(P)
    maxsum = 0.0
    for s in range(0, nrec, chunk):
        blk = np.unpackbits(masks[s:s + chunk], axis=1)[:, :ng].astype(
            np.float32)
        work = blk @ W.T
        maxsum += float(work.max(axis=1).sum())
        slice_sum += work.sum(axis=0)
    return maxsum / ncycles, [float(x / ncycles) for x in slice_sum]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--eir", default="out/eir/npc.eir.json")
    ap.add_argument("--groups", default="out/eir/npc.groups.g192.json")
    ap.add_argument("--gcount", default="out/p16/pp_stats.txt")
    ap.add_argument("--cmask", default="out/p16/cmask.bin")
    ap.add_argument("--out", default="bench/results/p16/partition_search.json")
    ap.add_argument("--ps", default="2,4")
    ap.add_argument("--ns-per-op", type=float, default=0.1200)
    args = ap.parse_args(argv)

    eir = Eir(args.eir, args.groups)
    anc = build_anc_comb(eir)
    ng, nw, masks = read_cmask(args.cmask)
    ncycles = masks.shape[0] // 2
    gcount = load_gcount(args.gcount, ng)
    act = np.array(gcount) / ncycles

    ops = np.zeros(ng)
    for i in range(eir.n):
        ops[eir.node_group[i]] += eir.ops[i]
    for s in range(eir.nsink):
        ops[eir.sink_group[s]] += eir.sink_ops[s]

    regs = [r for r in range(eir.n) if eir.kind[r] == "reg"]
    lg = sorted({eir.node_group[r] for r in regs}
                | {eir.sink_group[s] for s in range(eir.nsink)})
    gcones = {g: set() for g in lg}
    for g in lg:
        for r in regs:
            if eir.node_group[r] == g:
                gcones[g] |= group_cones(eir, anc, r)
        for si in range(eir.nsink):
            if eir.sink_group[si] == g:
                gcones[g] |= group_cones(eir, anc, eir.n + si)

    w_static = np.array(ops, dtype=np.float64)
    w_active = np.array(ops * act, dtype=np.float64)
    T1 = 2.578
    bar = {2: 98.0, 4: 250.0, 8: 420.0}

    out = {"results": []}
    for P in [int(x) for x in args.ps.split(",")]:
        for obj, w in (("static", w_static), ("active", w_active)):
            owner, load = greedy_union(lg, gcones, w, P)
            owner, load = local_search(lg, gcones, w, P, owner, load)
            W, rep = node_weights(eir, anc, owner, P)
            mx, sliceops = evaluate(eir, masks, W, P, ncycles)
            base = float(sum(eir.ops[i] for i in range(eir.n)
                             if eir.is_comb(i)))
            r = {
                "P": P, "objective": obj,
                "replication_static": rep / base,
                "static_load": [float(x) for x in load],
                "busiest_slice_ops": mx,
                "slice_active_ops": sliceops,
                "pred_1bar": T1 / (mx * args.ns_per_op / 1000.0
                                   + bar[P] / 1000.0),
                "pred_2bar": T1 / (mx * args.ns_per_op / 1000.0
                                   + 2 * bar[P] / 1000.0),
                "owner": owner,
            }
            out["results"].append(r)
            print("P=%d %-6s Rsta %.3f busiest %6.0f (of %6.0f) slices %s "
                  "x1 %.2f x2 %.2f" % (
                      P, obj, r["replication_static"], mx, sliceops and
                      sum(sliceops), [round(x) for x in sliceops],
                      r["pred_1bar"], r["pred_2bar"]), flush=True)

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    json.dump(out, open(args.out, "w"), indent=1)


if __name__ == "__main__":
    main()
