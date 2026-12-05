"""Supernode grouping for the GSIM-style SV backend (G2).

Reimplements the paper's construction (sections III-A): build the op DAG
(excluding const), hard-contract outdeg=1 / indeg=1 / same-pred siblings under
the size cap, topologically order the coarse groups, then run a 1-D DP over
contiguous groups to minimize cut edges under the cap.
"""

import heapq
from bisect import bisect_left

from . import ir as ir_mod


class Partition:
    def __init__(self, groups, group_of, stats):
        self.groups = groups          # list of list[op id], topo order
        self.group_of = group_of      # op id -> group id
        self.stats = stats


def _data_op_ids(ir):
    return [o.id for o in ir.ops if not o.is_const and o.op != "unsupported"]


def partition(ir, cap=35):
    opids = _data_op_ids(ir)
    op_set = set(opids)

    preds = {oid: [] for oid in opids}
    succs = {oid: [] for oid in opids}
    for o in ir.ops:
        if o.is_const:
            continue
        for aid in list(o.args) + list(o.fmt_args):
            if aid in op_set:
                preds[o.id].append(aid)
    for oid in opids:
        for p in preds[oid]:
            succs[p].append(oid)

    class Group:
        __slots__ = ("rep", "members", "preds", "succs")

        def __init__(self, rep):
            self.rep = rep
            self.members = []
            self.preds = set()
            self.succs = set()

    groups = {}
    parent = {}
    for oid in opids:
        groups[oid] = Group(oid)
        groups[oid].members.append(oid)
        parent[oid] = oid
    for oid in opids:
        for p in preds[oid]:
            if parent[p] != parent[oid]:
                groups[parent[p]].succs.add(parent[oid])
                groups[parent[oid]].preds.add(parent[p])

    def merge_into(g_rep, s_rep):
        g = groups[g_rep]
        s = groups[s_rep]
        for p in list(g.preds):
            if p == s_rep:
                continue
            s.preds.add(p)
            if p in groups:
                groups[p].succs.discard(g_rep)
                groups[p].succs.add(s_rep)
        for t in list(g.succs):
            if t == s_rep:
                continue
            s.succs.add(t)
            if t in groups:
                groups[t].preds.discard(g_rep)
                groups[t].preds.add(s_rep)
        s.preds.discard(g_rep)
        s.succs.discard(g_rep)
        s.members.extend(g.members)
        for op in g.members:
            parent[op] = s_rep
        del groups[g_rep]

    def pass_out1():
        reps = list(groups.keys())
        for rep in reps:
            if rep not in groups:
                continue
            g = groups[rep]
            if len(g.succs) == 1:
                s = next(iter(g.succs))
                if s in groups and len(g.members) + len(groups[s].members) <= cap:
                    merge_into(rep, s)

    def pass_in1():
        reps = list(groups.keys())
        for rep in reps:
            if rep not in groups:
                continue
            g = groups[rep]
            if len(g.preds) == 1:
                p = next(iter(g.preds))
                if p in groups and len(g.members) + len(groups[p].members) <= cap:
                    merge_into(rep, p)

    def pass_siblings():
        by_pred = {}
        for rep in groups:
            g = groups[rep]
            if len(g.preds) == 1:
                p = next(iter(g.preds))
                by_pred.setdefault(p, []).append(rep)
        for p, siblings in by_pred.items():
            cur = None
            for rep in siblings:
                if rep not in groups:
                    continue
                if cur is None:
                    cur = rep
                    continue
                if len(groups[cur].members) + len(groups[rep].members) <= cap:
                    merge_into(rep, cur)
                else:
                    cur = rep

    pass_out1()
    pass_in1()
    pass_siblings()

    members_map = {rep: sorted(g.members) for rep, g in groups.items()}
    ordered = _topo_order(groups, members_map)

    final_groups, cut = _dp(ordered, members_map, succs, cap)

    group_of = {}
    for gid, members in enumerate(final_groups):
        for op in members:
            group_of[op] = gid

    stats = _stats(final_groups, cut, len(opids))
    return Partition(final_groups, group_of, stats)


def _topo_order(groups, members_map):
    indeg = {rep: len(g.preds) for rep, g in groups.items()}
    heap = []
    for rep, g in groups.items():
        if indeg[rep] == 0:
            heapq.heappush(heap, (members_map[rep][0], rep))
    order = []
    while heap:
        _, rep = heapq.heappop(heap)
        order.append(rep)
        for s in groups[rep].succs:
            indeg[s] -= 1
            if indeg[s] == 0:
                heapq.heappush(heap, (members_map[s][0], s))
    return order


def _dp(ordered, members_map, succs, cap):
    n = len(ordered)
    sizes = [len(members_map[rep]) for rep in ordered]

    group_index = {}
    for idx, rep in enumerate(ordered):
        for op in members_map[rep]:
            group_index[op] = idx

    out_count = [0] * n
    inc_keys = [[] for _ in range(n)]
    inc_prefix = [[] for _ in range(n)]
    for k in range(n):
        cnt = {}
        for op in members_map[ordered[k]]:
            for sid in succs[op]:
                sg = group_index[sid]
                if sg != k:
                    out_count[k] += 1
                    cnt[sg] = cnt.get(sg, 0) + 1
        keys = sorted(cnt)
        inc_keys[k] = keys
        pref = [0]
        for x in keys:
            pref.append(pref[-1] + cnt[x])
        inc_prefix[k] = pref

    def incoming_from(k, lo):
        i = bisect_left(inc_keys[k], lo)
        return inc_prefix[k][-1] - inc_prefix[k][i]

    INF = float("inf")
    T = [INF] * (n + 1)
    back = [-1] * (n + 1)
    T[0] = 0
    for i in range(n):
        if T[i] == INF:
            continue
        accu = 0
        cost = 0
        for j in range(i, n):
            accu += sizes[j]
            if accu > cap:
                break
            cost += out_count[j] - incoming_from(j, i)
            if T[i] + cost < T[j + 1]:
                T[j + 1] = T[i] + cost
                back[j + 1] = i

    boundaries = []
    idx = n
    while idx > 0:
        boundaries.append(idx)
        idx = back[idx]
    boundaries.reverse()

    final_groups = []
    start = 0
    for end in boundaries:
        members = []
        for k in range(start, end):
            members.extend(members_map[ordered[k]])
        members.sort()
        final_groups.append(members)
        start = end

    return final_groups, T[n]


def _stats(groups, cut, n_data_ops):
    sizes = [len(g) for g in groups]
    hist = {}
    for s in sizes:
        hist[s] = hist.get(s, 0) + 1
    return {
        "n_groups": len(groups),
        "avg_ops": round(sum(sizes) / len(groups), 2) if groups else 0.0,
        "max_ops": max(sizes) if sizes else 0,
        "cut_edges": int(cut),
        "size_histogram": hist,
        "n_data_ops": n_data_ops,
    }


def print_stats(stats):
    import json
    print(json.dumps(stats, sort_keys=True, indent=2))
