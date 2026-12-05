"""EIR -> C++ codegen: fused straight-line expressions in few large settle bodies.

Reads a gsim-sv-eir file (docs/EIR.md) and optional groups, and emits a
self-contained model.h/model.cpp implementing the GsimModel ABI used by
bench/npc_main.cpp and the Stage 1 harness.  Nodes are materialized values;
single-use same-group comb nodes are substituted into their consumer's
expression.  All group bodies are emitted inline in a small number of settle
range functions, not one function per group.
"""

import argparse
import json
import os

_ACTIVE_WIDTH = 8
_WORDS_PER_FUNC = 4
_MAX_INLINE_OPS = 24

_CXX_KEYWORDS = {
    "alignas", "alignof", "and", "and_eq", "asm", "auto", "bitand", "bitor",
    "bool", "break", "case", "catch", "char", "char16_t", "char32_t", "class",
    "compl", "const", "constexpr", "const_cast", "continue", "decltype",
    "default", "delete", "do", "double", "dynamic_cast", "else", "enum",
    "explicit", "export", "extern", "false", "float", "for", "friend", "goto",
    "if", "inline", "int", "long", "mutable", "namespace", "new", "noexcept",
    "not", "not_eq", "nullptr", "operator", "or", "or_eq", "private",
    "protected", "public", "register", "reinterpret_cast", "return", "short",
    "signed", "sizeof", "static", "static_assert", "static_cast", "struct",
    "switch", "template", "this", "thread_local", "throw", "true", "try",
    "typedef", "typeid", "typename", "union", "unsigned", "using", "virtual",
    "void", "volatile", "wchar_t", "while", "xor", "xor_eq",
}


def clsv(width):
    if width <= 64:
        return 0
    if width <= 128:
        return 1
    return (width + 63) // 64


def _type_of(c):
    if c == 0:
        return "uint64_t"
    if c == 1:
        return "gs_u128"
    return "GsimWideT<%d>" % c


def _arr_of(c):
    if c == 0:
        return "fv64_"
    if c == 1:
        return "fv128_"
    return "fvW%d_" % c


def _zero_of(c):
    if c <= 1:
        return "0"
    return "GsimWideT<%d>{}" % c


def sanitize(name, used):
    out = []
    for ch in name:
        out.append(ch if (ch.isalnum() or ch == "_") else "_")
    text = "".join(out)
    if not text:
        text = "v"
    if text[0].isdigit():
        text = "_" + text
    if text in _CXX_KEYWORDS:
        text = "v_" + text
    base = text
    i = 1
    while text in used:
        text = "%s_%d" % (base, i)
        i += 1
    used.add(text)
    return text


def cxx_string(text):
    out = []
    for ch in text:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif ord(ch) < 32 or ord(ch) >= 127:
            out.append("\\%03o" % ord(ch))
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def _mask_lit(width):
    return (1 << width) - 1


def _wrap(expr, width):
    if width >= 64:
        return "((uint64_t)(%s))" % expr
    return "((uint64_t)((%s) & 0x%XULL))" % (expr, _mask_lit(width))


def _lit(value, width, cls):
    v = int(value) & _mask_lit(width) if width > 0 else 0
    if cls == 0:
        return "((uint64_t)0x%XULL)" % v
    if cls == 1:
        return "(((gs_u128)0x%016XULL << 64) | (gs_u128)0x%016XULL)" % (
            (v >> 64) & _mask_lit(64), v & _mask_lit(64))
    words = []
    for i in range(cls):
        words.append("0x%016XULL" % ((v >> (64 * i)) & _mask_lit(64)))
    return "GsimWideT<%d>{{%s}}" % (cls, ", ".join(words))


def _const_value(text):
    try:
        return int(str(text), 10)
    except ValueError:
        return int(str(text), 0)


def _load_json(path):
    with open(path, "r") as f:
        return json.load(f)


class _Eir:
    def __init__(self, obj):
        self.obj = obj
        self.design = obj.get("design", "top")
        self.vars = [dict(v) for v in obj.get("vars", [])]
        self.var_by_id = {v["id"]: v for v in self.vars}
        self.nodes = [dict(n) for n in obj.get("nodes", [])]
        self.sinks = [dict(s) for s in obj.get("sinks", [])]
        self.outputs = list(obj.get("outputs", []))
        self.stats = dict(obj.get("stats", {}))
        for i, n in enumerate(self.nodes):
            if "id" not in n:
                n["id"] = i
        for i, s in enumerate(self.sinks):
            if "id" not in s:
                s["id"] = i
        self.node_by_id = {n["id"]: n for n in self.nodes}

    def node(self, nid):
        return self.node_by_id[nid]

    def var(self, vid):
        return self.var_by_id[vid]

    def tree_width(self, t):
        if "node" in t:
            return self.node(t["node"])["width"]
        return int(t["width"])

    def tree_signed(self, t):
        if "node" in t:
            return bool(self.node(t["node"]).get("signed", False))
        return bool(t.get("signed", False))

    def walk(self, t, visit):
        visit(t)
        if "op" in t:
            for a in t.get("args", []):
                self.walk(a, visit)

    def refs(self, t):
        out = []

        def visit(x):
            if "node" in x:
                out.append(x["node"])
        self.walk(t, visit)
        return out


def _fallback_groups(eir, cap):
    cap = max(1, int(cap))
    order = []
    for n in eir.nodes:
        if n["kind"] != "input":
            order.append(("node", n["id"]))
    for i, s in enumerate(eir.sinks):
        order.append(("sink", i))
    groups = []
    for start in range(0, len(order), cap):
        chunk = order[start:start + cap]
        groups.append({
            "id": len(groups),
            "nodes": [x[1] for x in chunk if x[0] == "node"],
            "sinks": [x[1] for x in chunk if x[0] == "sink"],
        })
    return groups


def _try_e3_groups(eir, cap):
    try:
        from . import group as group_mod
    except Exception:
        return None
    for name in ("group_eir", "group", "partition"):
        fn = getattr(group_mod, name, None)
        if fn is None:
            continue
        for call in (
                lambda: fn(eir.obj, cap=cap),
                lambda: fn(eir.obj, cap),
                lambda: fn(eir.nodes, eir.sinks, cap=cap)):
            try:
                res = call()
            except TypeError:
                continue
            except Exception:
                return None
            return _groups_from_result(res)
    return None


def _groups_from_result(res):
    if res is None:
        return None
    if isinstance(res, dict):
        if isinstance(res.get("groups"), list):
            return res["groups"]
        if isinstance(res.get("node_group"), list):
            return _groups_from_arrays(res["node_group"],
                                       res.get("sink_group", []))
        return None
    groups = getattr(res, "groups", None)
    if groups is not None:
        return groups
    ng = getattr(res, "node_group", None)
    if ng is not None:
        return _groups_from_arrays(ng, getattr(res, "sink_group", []))
    return None


def _groups_from_arrays(node_group, sink_group):
    by_id = {}
    for nid, gid in enumerate(node_group):
        if gid is None or int(gid) < 0:
            continue
        gid = int(gid)
        by_id.setdefault(gid, {"id": gid, "nodes": [], "sinks": []})
        by_id[gid]["nodes"].append(nid)
    for sid, gid in enumerate(sink_group):
        if gid is None or int(gid) < 0:
            continue
        gid = int(gid)
        by_id.setdefault(gid, {"id": gid, "nodes": [], "sinks": []})
        by_id[gid]["sinks"].append(sid)
    return [by_id[k] for k in sorted(by_id)]


def _load_groups(path, eir, cap):
    if path == "auto":
        groups = _try_e3_groups(eir, cap)
        if groups is None:
            groups = _fallback_groups(eir, cap)
    else:
        obj = _load_json(path)
        if isinstance(obj, dict) and isinstance(obj.get("groups"), list):
            groups = obj["groups"]
        elif isinstance(obj, dict) and isinstance(obj.get("node_group"), list):
            groups = _groups_from_arrays(obj["node_group"],
                                         obj.get("sink_group", []))
        elif isinstance(obj, list):
            groups = obj
        else:
            raise ValueError("unrecognised groups file: %s" % path)
    clean = []
    for gid, g in enumerate(groups):
        nodes = sorted(int(x) for x in g.get("nodes", []))
        sinks = [int(x) for x in g.get("sinks", [])]
        clean.append({"id": gid, "nodes": nodes, "sinks": sinks})
    return clean


class _Model:
    def __init__(self, eir, groups, profile=False, inline=True,
                 dirty_regs=False, policy="cost", cse_max_ops=0,
                 settle_words=_WORDS_PER_FUNC, profile_phases=False,
                 profile_nodes=False, ablate_groups=(), gate_nodes=False):
        self.eir = eir
        self.profile = profile
        self.inline_enabled = inline
        self.dirty_regs = dirty_regs
        self.policy = policy
        self.cse_max_ops = cse_max_ops
        self.settle_words = settle_words
        self.profile_phases = profile_phases
        self.profile_nodes = profile_nodes
        # Measurement only: actually evaluate only masked nodes (P2 prototype).
        self.gate_nodes = gate_nodes
        # Measurement only: omit the bodies of these groups (semantics wrong).
        self.ablate = set(int(x) for x in ablate_groups)
        self.groups = groups
        self.n_groups = len(groups)
        self.n_words = max(1, (self.n_groups + _ACTIVE_WIDTH - 1) //
                           _ACTIVE_WIDTH)
        self.unsupported = []

        self._index_vars()
        self._index_groups()
        self._index_consumers()
        self._validate_group_order()
        self._choose_inline()
        self._index_fields()
        self._index_regs()
        self._index_mems()
        self._index_sinks()
        self._index_ports()
        self._index_activation()
        self._index_reg_act()
        if self.profile_nodes or self.gate_nodes:
            self._index_node_profile()
        self._compute_stats()

    def _index_vars(self):
        eir = self.eir
        widths = [64]
        for v in eir.vars:
            widths.append(int(v["width"]))
        self.classes = sorted({0} | {clsv(w) for w in widths})
        used = set()
        self.input_name = {}
        for v in eir.vars:
            if v["kind"] == "input":
                self.input_name[v["id"]] = sanitize(v["name"], used)
        self.mem_name = {}
        for v in eir.vars:
            if v["kind"] == "mem":
                self.mem_name[v["id"]] = sanitize(v["name"], used)
        self.output_name = {}
        for vid in eir.outputs:
            v = eir.var(vid)
            if v["kind"] != "input":
                self.output_name[vid] = sanitize(v["name"], used)
        self.input_cls = {v["id"]: clsv(int(v["width"]))
                          for v in eir.vars if v["kind"] == "input"}

        for n in eir.nodes:
            if n["kind"] not in ("input", "reg", "comb", "mem_read"):
                self.unsupported.append("node %d kind %r" % (n["id"],
                                                             n["kind"]))
        for s in eir.sinks:
            if s["kind"] == "unsupported":
                self.unsupported.append(s.get("reason") or "unsupported sink")

    def _index_groups(self):
        eir = self.eir
        self.group_of_node = {n["id"]: -1 for n in eir.nodes}
        self.group_of_sink = {i: -1 for i in range(len(eir.sinks))}
        for g in self.groups:
            for nid in g["nodes"]:
                if nid not in self.group_of_node:
                    raise ValueError("group references unknown node %d" % nid)
                self.group_of_node[nid] = g["id"]
            for sid in g["sinks"]:
                if sid < 0 or sid >= len(eir.sinks):
                    raise ValueError("group references unknown sink %d" % sid)
                self.group_of_sink[sid] = g["id"]
        for n in eir.nodes:
            if n["kind"] == "input":
                continue
            if self.group_of_node[n["id"]] < 0:
                raise ValueError("node %d (%s) is not in any group"
                                 % (n["id"], n["kind"]))
        for i in range(len(eir.sinks)):
            if self.group_of_sink[i] < 0:
                raise ValueError("sink %d is not in any group" % i)
        self.group_nodes = [sorted(g["nodes"]) for g in self.groups]
        self.group_sinks = [list(g["sinks"]) for g in self.groups]
        for g in self.groups:
            for nid in g["nodes"]:
                n = eir.node(nid)
                if n["kind"] == "input":
                    raise ValueError("input node %d listed as group member" % nid)

    def _consumer_add(self, prod, kind, cid):
        self.consumers.setdefault(prod, []).append((kind, cid))
        self.refcount[prod] = self.refcount.get(prod, 0) + 1

    def _index_consumers(self):
        eir = self.eir
        self.consumers = {}
        self.refcount = {}
        for n in eir.nodes:
            if n["kind"] == "input":
                continue
            if n.get("expr") is None:
                continue
            for ref in eir.refs(n["expr"]):
                self._consumer_add(ref, "node", n["id"])
        for sid, s in enumerate(eir.sinks):
            for key in self._sink_trees(s):
                for ref in eir.refs(key):
                    self._consumer_add(ref, "sink", sid)

    def _validate_group_order(self):
        eir = self.eir
        for n in eir.nodes:
            if n["kind"] == "input" or n.get("expr") is None:
                continue
            pg = self.group_of_node[n["id"]]
            for ref in eir.refs(n["expr"]):
                rn = eir.node(ref)
                if rn["kind"] in ("comb", "mem_read"):
                    rg = self.group_of_node[ref]
                    if rg > pg or (rg == pg and ref >= n["id"]):
                        raise ValueError(
                            "group order violation: node %d group %d -> node "
                            "%d group %d" % (ref, rg, n["id"], pg))
        for sid, s in enumerate(eir.sinks):
            sg = self.group_of_sink[sid]
            for t in self._sink_trees(s):
                if t is None:
                    continue
                for ref in eir.refs(t):
                    rn = eir.node(ref)
                    if rn["kind"] in ("comb", "mem_read"):
                        rg = self.group_of_node[ref]
                        if rg > sg:
                            raise ValueError(
                                "group order violation: node %d group %d -> "
                                "sink %d group %d" % (ref, rg, sid, sg))

    def _sink_trees(self, s):
        kind = s["kind"]
        if kind == "mem_write":
            return [s.get("addr"), s.get("data"), s.get("enable")]
        if kind in ("fwrite", "display"):
            out = list(s.get("args", []))
            if s.get("enable") is not None:
                out.append(s["enable"])
            return out
        return []

    def _consumer_group(self, kind, cid):
        if kind == "node":
            return self.group_of_node[cid]
        return self.group_of_sink[cid]

    def _choose_inline(self):
        eir = self.eir
        self.node_cls = {n["id"]: clsv(int(n["width"])) for n in eir.nodes}
        self.field = {}
        top_driver = set()
        for vid in eir.outputs:
            for n in eir.nodes:
                if n.get("var") == vid and n["kind"] in ("comb", "mem_read"):
                    top_driver.add(n["id"])
        self.top_driver = top_driver

        for n in eir.nodes:
            nid = n["id"]
            kind = n["kind"]
            if kind == "input":
                self.field[nid] = True
                continue
            if kind == "reg":
                self.field[nid] = True
                continue
            gid = self.group_of_node[nid]
            ext = False
            for ckind, cid in self.consumers.get(nid, []):
                if self._consumer_group(ckind, cid) != gid:
                    ext = True
                    break
            self.field[nid] = ext or (nid in top_driver)

        self.inlined = {}
        self.expand_weight = {}
        for n in eir.nodes:
            nid = n["id"]
            kind = n["kind"]
            cand = (self.inline_enabled and kind == "comb"
                    and not self.field[nid]
                    and self.refcount.get(nid, 0) == 1
                    and nid not in top_driver)
            weight = self._expr_weight(n["expr"]) if n.get("expr") is not None \
                else 0
            self.expand_weight[nid] = weight
            if cand and weight <= _MAX_INLINE_OPS:
                self.inlined[nid] = True
            else:
                self.inlined[nid] = False
        self.profile_ops = {}
        for n in eir.nodes:
            nid = n["id"]
            expr = n.get("expr")
            self.profile_ops[nid] = (self._profile_weight(expr)
                                     if expr is not None else 0)

    def _expr_weight(self, t):
        if "node" in t:
            nid = t["node"]
            if self.inlined.get(nid):
                return self.expand_weight.get(nid, 1)
            return 1
        if "const" in t:
            return 0
        total = 1
        for a in t.get("args", []):
            total += self._expr_weight(a)
        return total

    def _profile_weight(self, t):
        if "node" in t:
            nid = t["node"]
            if self.inlined.get(nid):
                return self.profile_ops.get(nid, 0)
            return 0
        if "const" in t:
            return 0
        total = 1
        for a in t.get("args", []):
            total += self._profile_weight(a)
        return total

    def _index_fields(self):
        counts = {}
        self.field_idx = {}
        for n in self.eir.nodes:
            nid = n["id"]
            if n["kind"] in ("input", "reg"):
                continue
            if self.field.get(nid):
                c = self.node_cls[nid]
                idx = counts.get(c, 0)
                counts[c] = idx + 1
                self.field_idx[nid] = (c, idx)
        self.n_fields = counts

    def _index_regs(self):
        eir = self.eir
        self.reg_nodes = []
        self.reg_slot = {}
        counts = {}
        for n in eir.nodes:
            if n["kind"] != "reg":
                continue
            vid = n["var"]
            c = clsv(int(eir.var(vid)["width"]))
            idx = counts.get(c, 0)
            counts[c] = idx + 1
            self.reg_nodes.append(n["id"])
            self.reg_slot[n["id"]] = (vid, c, idx)
        self.n_regs = counts
        self.reg_index = {nid: i for i, nid in enumerate(self.reg_nodes)}

    def _index_mems(self):
        eir = self.eir
        self.mem_vars = [v for v in eir.vars if v["kind"] == "mem"]
        self.mem_cls = {v["id"]: clsv(int(v["width"])) for v in self.mem_vars}

    def _index_sinks(self):
        eir = self.eir
        self.mem_writes = []
        self.side_sinks = []
        for sid, s in enumerate(eir.sinks):
            if s["kind"] == "mem_write":
                self.mem_writes.append(sid)
            elif s["kind"] in ("fwrite", "display"):
                self.side_sinks.append(sid)
            elif s["kind"] == "finish":
                pass
            elif s["kind"] == "unsupported":
                pass
            else:
                self.unsupported.append("sink %d kind %r" % (sid, s["kind"]))
        self.mem_write_index = {sid: i for i, sid in enumerate(self.mem_writes)}
        self.side_index = {sid: i for i, sid in enumerate(self.side_sinks)}
        self.mw_data_cls = {}
        for sid in self.mem_writes:
            s = eir.sinks[sid]
            self.mw_data_cls[sid] = self.mem_cls[s["mem"]]

    def _index_ports(self):
        eir = self.eir
        self.ports = []
        for vid in eir.outputs:
            v = eir.var(vid)
            if v["kind"] == "input":
                self.ports.append((v, "input"))
            elif v["kind"] == "reg":
                self.ports.append((v, "reg"))
            elif v["kind"] in ("output", "wire"):
                self.ports.append((v, "output"))
        self.driver_node = {}
        for n in eir.nodes:
            if n.get("var") is not None and n["kind"] in ("comb", "mem_read"):
                self.driver_node[n["var"]] = n["id"]
        lanes = 1
        for v, _k in self.ports:
            lanes = max(lanes, (int(v["width"]) + 63) // 64)
        self.max_lanes = lanes

    def _index_activation(self):
        eir = self.eir
        self.input_readers = {}
        self.reg_readers = {}
        self.node_ext = {}
        self.mem_read_groups = {}
        for n in eir.nodes:
            if n["kind"] != "input" and n.get("expr") is not None:
                gid = self.group_of_node[n["id"]]
                for ref in eir.refs(n["expr"]):
                    rn = eir.node(ref)
                    if rn["kind"] == "input":
                        self.input_readers.setdefault(rn["var"], set()).add(gid)
                    elif rn["kind"] == "reg":
                        self.reg_readers.setdefault(ref, set()).add(gid)
        for sid, s in enumerate(eir.sinks):
            gid = self.group_of_sink[sid]
            for t in self._sink_trees(s):
                if t is None:
                    continue
                for ref in eir.refs(t):
                    rn = eir.node(ref)
                    if rn["kind"] == "input":
                        self.input_readers.setdefault(rn["var"], set()).add(gid)
                    elif rn["kind"] == "reg":
                        self.reg_readers.setdefault(ref, set()).add(gid)
        for n in eir.nodes:
            nid = n["id"]
            if not self.field.get(nid) or n["kind"] in ("input", "reg"):
                continue
            gid = self.group_of_node[nid]
            others = set()
            for ckind, cid in self.consumers.get(nid, []):
                cg = self._consumer_group(ckind, cid)
                if cg != gid:
                    others.add(cg)
            self.node_ext[nid] = sorted(others)
        for n in eir.nodes:
            if n["kind"] == "mem_read":
                self.mem_read_groups.setdefault(n["mem"], set()).add(
                    self.group_of_node[n["id"]])

    def _index_reg_act(self):
        self.reg_act = {}
        for nid in self.reg_nodes:
            _vid, c, idx = self.reg_slot[nid]
            words = {}
            for tg in self.reg_readers.get(nid, []):
                tw = tg // _ACTIVE_WIDTH
                words[tw] = words.get(tw, 0) | (1 << (tg % _ACTIVE_WIDTH))
            enc = [(tw << 8) | mask for tw, mask in sorted(words.items())]
            self.reg_act[nid] = enc

    def _index_node_profile(self):
        eir = self.eir
        # Track every materialized (emitted) non-input node.  profile_ops[nid]
        # already includes the weight of its inlined cone, exactly like
        # group_ops()/A.
        self.pn_nodes = []
        for n in eir.nodes:
            nid = n["id"]
            if n["kind"] == "input":
                continue
            if self.inlined.get(nid):
                continue
            self.pn_nodes.append(nid)
        self.pn_slot = {nid: i for i, nid in enumerate(self.pn_nodes)}
        self.pn_node_ops = {nid: self.profile_ops.get(nid, 0)
                            for nid in self.pn_nodes}
        self.pn_node_kind = {nid: eir.node(nid)["kind"]
                             for nid in self.pn_nodes}
        self.pn_node_cls = {nid: self.node_cls[nid] for nid in self.pn_nodes}
        self.pn_node_width = {nid: int(eir.node(nid)["width"])
                              for nid in self.pn_nodes}

        self.pn_gslots = {}
        self.pn_gslot_of = {}
        self.pn_gmask = {}
        self.pn_gall = {}
        for gid, nodes in enumerate(self.group_nodes):
            slots = [nid for nid in nodes if not self.inlined.get(nid)]
            if len(slots) > 35:
                raise ValueError("profile-node mask needs <=35 nodes/group")
            self.pn_gslots[gid] = slots
            self.pn_gslot_of[gid] = {nid: i for i, nid in enumerate(slots)}
            self.pn_gmask[gid] = {nid: (1 << i)
                                  for i, nid in enumerate(slots)}
            self.pn_gall[gid] = ((1 << len(slots)) - 1) if slots else 0

        # An inlined comb node's evaluation happens inside the nearest
        # materialized ancestor in the same group.  Map a consumer through
        # that ancestor so masks name nodes that are actually emitted.
        self.pn_owner_cache = {}

        def owner(nid):
            if not self.inlined.get(nid):
                return nid
            if nid in self.pn_owner_cache:
                return self.pn_owner_cache[nid]
            cs = self.consumers.get(nid, [])
            res = None
            if len(cs) == 1 and cs[0][0] == "node":
                res = owner(cs[0][1])
            self.pn_owner_cache[nid] = res
            return res

        def add_seed(table, gid, cid):
            o = owner(cid)
            if o is None or self.group_of_node.get(o) != gid:
                return
            bit = self.pn_gmask[gid].get(o, 0)
            if bit:
                table[gid] = table.get(gid, 0) | bit

        # Same-group consumer masks: evaluating a node sets these node bits.
        # Consumers always have a larger node id (same-group edge rule), so a
        # low-to-high bit walk propagates monotonically.  A reg self-read is
        # not a reason to re-evaluate the node.
        self.pn_cons = {}
        for nid in self.pn_nodes:
            gid = self.group_of_node[nid]
            mask = 0
            # A reg evaluation only writes the next-state buffer; its current
            # value changes at commit, which already seeds every reader group
            # (including same-group readers) through pn_seed_reg.  Propagating
            # from the reg node itself would both double-count and point at
            # lower node ids (state reads have no ordering edge).
            if self.pn_node_kind[nid] != "reg":
                for kind, cid in self.consumers.get(nid, []):
                    if kind != "node" or self.group_of_node[cid] != gid:
                        continue
                    o = owner(cid)
                    if o is None or o == nid or o not in self.pn_gmask[gid]:
                        continue
                    mask |= self.pn_gmask[gid][o]
            self.pn_cons[nid] = mask

        # Same-group producer masks (expanded through inlined cones).  Stack
        # locals do not survive a skipped entry, so any evaluated node also
        # needs its same-group producer cone evaluated; seeds are closed under
        # both producer and consumer edges.
        self.pn_prod = {}

        def add_prod_refs(t, gid, out, seen):
            if "node" in t:
                rid = t["node"]
                if self.inlined.get(rid):
                    if rid not in seen:
                        seen.add(rid)
                        add_prod_refs(eir.node(rid).get("expr"), gid, out, seen)
                else:
                    rn = eir.node(rid)
                    if (rn["kind"] in ("comb", "mem_read")
                            and self.group_of_node.get(rid) == gid):
                        out[0] |= self.pn_gmask[gid].get(rid, 0)
                return
            for a in t.get("args", []):
                add_prod_refs(a, gid, out, seen)

        for nid in self.pn_nodes:
            gid = self.group_of_node[nid]
            out = [0]
            expr = eir.node(nid).get("expr")
            if expr is not None:
                add_prod_refs(expr, gid, out, set())
            self.pn_prod[nid] = out[0]

        def close_mask(gid, mask):
            nodes = self.pn_gslots[gid]
            while mask:
                add = 0
                t = mask
                while t:
                    b = t & -t
                    t ^= b
                    nid = nodes[b.bit_length() - 1]
                    add |= self.pn_cons[nid] | self.pn_prod[nid]
                nm = mask | add
                if nm == mask:
                    break
                mask = nm
            return mask

        # Activation seeds, one closed mask per activation target group.
        # Direct readers of the changed value plus their same-group producer
        # and consumer closure (what P2 can precompute per source/group).
        self.pn_seed_field = {}
        for n in eir.nodes:
            nid = n["id"]
            if n["kind"] in ("input", "reg") or not self.field.get(nid):
                continue
            table = {}
            pg = self.group_of_node[nid]
            for kind, cid in self.consumers.get(nid, []):
                if kind != "node" or self.group_of_node[cid] == pg:
                    continue
                add_seed(table, self.group_of_node[cid], cid)
            for gid in list(table):
                table[gid] = close_mask(gid, table[gid])
            self.pn_seed_field[nid] = table

        self.pn_seed_input = {}
        for n in eir.nodes:
            if n["kind"] != "input":
                continue
            table = {}
            for kind, cid in self.consumers.get(n["id"], []):
                if kind != "node":
                    continue
                add_seed(table, self.group_of_node[cid], cid)
            for gid in list(table):
                table[gid] = close_mask(gid, table[gid])
            self.pn_seed_input[n["var"]] = table

        self.pn_seed_reg = {}
        for nid in self.reg_nodes:
            table = {}
            for kind, cid in self.consumers.get(nid, []):
                if kind != "node":
                    continue
                add_seed(table, self.group_of_node[cid], cid)
            for gid in list(table):
                table[gid] = close_mask(gid, table[gid])
            self.pn_seed_reg[nid] = table

        self.pn_seed_mem = {}
        for mem, gids in self.mem_read_groups.items():
            table = {}
            for gid in gids:
                for nid in self.group_nodes[gid]:
                    if eir.node(nid)["kind"] != "mem_read":
                        continue
                    if self.inlined.get(nid):
                        continue
                    table[gid] = table.get(gid, 0) | self.pn_gmask[gid][nid]
            for gid in list(table):
                table[gid] = close_mask(gid, table[gid])
            self.pn_seed_mem[mem] = table

        # Per-node value shadows for comb/mem_read change compares.
        counts = {}
        self.pn_shadow = {}
        for nid in self.pn_nodes:
            if self.pn_node_kind[nid] not in ("comb", "mem_read"):
                continue
            c = self.pn_node_cls[nid]
            idx = counts.get(c, 0)
            counts[c] = idx + 1
            self.pn_shadow[nid] = (c, idx)
        self.pn_shadow_counts = counts

        self.pn_reg_id = {}
        for nid in self.reg_nodes:
            _vid, c, idx = self.reg_slot[nid]
            self.pn_reg_id[(c, idx)] = nid

        self.pn_group_ops = {}
        self.pn_group_sink_ops = {}
        for gid in range(self.n_groups):
            ops = sum(self.pn_node_ops[nid] for nid in self.pn_gslots[gid])
            self.pn_group_ops[gid] = ops
            self.pn_group_sink_ops[gid] = sum(
                self.sink_emit_weight(sid) for sid in self.group_sinks[gid])

    def _compute_stats(self):
        eir = self.eir
        cross = 0
        cross_state = 0
        for n in eir.nodes:
            if n["kind"] in ("input",):
                continue
            if n.get("expr") is None:
                continue
            pg = self.group_of_node[n["id"]]
            for ref in eir.refs(n["expr"]):
                rn = eir.node(ref)
                if rn["kind"] in ("comb", "mem_read"):
                    if self.group_of_node[ref] != pg:
                        cross += 1
                elif rn["kind"] in ("input", "reg"):
                    rg = -1 if rn["kind"] == "input" else self.group_of_node[ref]
                    if rg != pg:
                        cross_state += 1
        for sid, s in enumerate(eir.sinks):
            sg = self.group_of_sink[sid]
            for t in self._sink_trees(s):
                if t is None:
                    continue
                for ref in eir.refs(t):
                    rn = eir.node(ref)
                    if rn["kind"] in ("comb", "mem_read"):
                        if self.group_of_node[ref] != sg:
                            cross += 1
                    elif rn["kind"] in ("input", "reg"):
                        rg = -1 if rn["kind"] == "input" else \
                            self.group_of_node[ref]
                        if rg != sg:
                            cross_state += 1

        n_inlined = sum(1 for n in eir.nodes if self.inlined.get(n["id"]))
        n_fields = sum(self.n_fields.values())
        self.stats = dict(eir.stats)
        self.stats.update({
            "groups": self.n_groups,
            "active_words": self.n_words,
            "active_word_bits": _ACTIVE_WIDTH,
            "M": len(eir.nodes) + len(eir.sinks),
            "M_comb": sum(1 for n in eir.nodes
                          if n["kind"] in ("comb", "mem_read")),
            "M_state": sum(1 for n in eir.nodes
                           if n["kind"] in ("input", "reg")),
            "R": len(self.reg_nodes),
            "M_sink": len(eir.sinks),
            "n_inlined": n_inlined,
            "n_fields": n_fields,
            "C": cross,
            "C_state": cross_state,
        })

    def group_of(self, kind, ident):
        if kind == "node":
            return self.group_of_node[ident]
        return self.group_of_sink[ident]

    def _weight_of_tree(self, t):
        return self._expr_weight(t)

    def node_emit_weight(self, nid):
        if self.inlined.get(nid):
            return 0
        n = self.eir.node(nid)
        if n["kind"] == "input":
            return 0
        return self.profile_ops.get(nid, 0)

    def sink_emit_weight(self, sid):
        total = 0
        for t in self._sink_trees(self.eir.sinks[sid]):
            if t is not None:
                total += self._profile_weight(t)
        return total

    def group_ops(self, gid):
        total = 0
        for nid in self.group_nodes[gid]:
            if self.inlined.get(nid):
                continue
            total += self.node_emit_weight(nid)
        for sid in self.group_sinks[gid]:
            total += self.sink_emit_weight(sid)
        return total


class _CseCtx:
    __slots__ = ("cand", "hoisted", "pre", "counter", "saved")

    def __init__(self, cand):
        self.cand = cand
        self.hoisted = {}
        self.pre = []
        self.counter = 0
        self.saved = 0


class _Emitter:
    def __init__(self, model):
        self.m = model
        self.eir = model.eir
        self.helpers = self._load_helpers()
        self._key_cache = {}
        self._size_cache = {}
        self._group_cand = {}
        self.cse_locals = 0
        self.cse_saved = 0

    def _load_helpers(self):
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "rt", "helpers.inc")
        with open(path, "r") as f:
            return f.read().rstrip("\n")

    def _cse_key(self, t):
        key = self._key_cache.get(id(t))
        if key is not None:
            return key
        if "node" in t:
            key = ("n", t["node"])
        elif "const" in t:
            key = ("k", _const_value(t["const"]), int(t["width"]),
                   bool(t.get("signed", False)))
        else:
            args = tuple(self._cse_key(a) for a in t.get("args", []))
            key = ("o", t["op"], int(t["width"]),
                   bool(t.get("signed", False)), int(t.get("lsb", 0)),
                   int(t.get("count", 1)), args)
        self._key_cache[id(t)] = key
        return key

    def _cse_size(self, t):
        size = self._size_cache.get(id(t))
        if size is not None:
            return size
        if "node" in t or "const" in t:
            size = 0
        else:
            size = 1
            for a in t.get("args", []):
                size += self._cse_size(a)
        self._size_cache[id(t)] = size
        return size

    def _group_candidates(self, gid):
        cached = self._group_cand.get(gid)
        if cached is not None:
            return cached
        m = self.m
        limit = m.cse_max_ops
        if limit == 0:
            self._group_cand[gid] = {}
            return {}
        roots = []
        for nid in m.group_nodes[gid]:
            if m.inlined.get(nid):
                continue
            expr = m.eir.node(nid).get("expr")
            if expr is not None:
                roots.append(expr)
        for sid in m.group_sinks[gid]:
            for t in m._sink_trees(m.eir.sinks[sid]):
                if t is not None:
                    roots.append(t)
        counts = {}
        uncond = {}
        sizes = {}

        def walk(t, cond):
            if "node" in t:
                nid = t["node"]
                if m.inlined.get(nid):
                    walk(m.eir.node(nid)["expr"], cond)
                return
            if "const" in t:
                return
            key = self._cse_key(t)
            counts[key] = counts.get(key, 0) + 1
            if not cond:
                uncond[key] = uncond.get(key, 0) + 1
            size = self._cse_size(t)
            sizes[key] = size
            is_mux = t["op"] == "mux"
            for i, a in enumerate(t.get("args", [])):
                walk(a, cond or (is_mux and i >= 1))

        for root in roots:
            walk(root, False)
        cand = {}
        for key, count in counts.items():
            if count < 2 or uncond.get(key, 0) < 1:
                continue
            size = sizes.get(key, 0)
            if size < 2:
                continue
            if limit > 0 and size > limit:
                continue
            cand[key] = (count, size)
        self._group_cand[gid] = cand
        return cand

    def _cvt(self, expr, frm, to):
        if frm == to:
            return expr
        if to == 0:
            return "gs_to_u64(%s)" % expr
        if to == 1:
            return "gs_to_u128(%s)" % expr
        if frm == 0:
            return "gs_w_from64<%d>(%s)" % (to, expr)
        if frm == 1:
            return "gs_w_from128<%d>(%s)" % (to, expr)
        return "gs_w_resize<%d>(%s)" % (to, expr)

    def _mask(self, expr, cls, width):
        if cls == 0:
            return _wrap(expr, width)
        if cls == 1:
            return "gs_m128((%s), %d)" % (expr, width)
        return "gs_w_mask((%s), %d)" % (expr, width)

    def _finish(self, expr, dcls, ccls, width):
        return self._cvt(self._mask(expr, dcls, width), dcls, ccls)

    def _truth(self, expr, cls):
        if cls >= 2:
            return "gs_w_nonzero(%s)" % expr
        return "((%s) != 0)" % expr

    def _read_node(self, nid, ctx=None, cond=False):
        m = self.m
        n = self.eir.node(nid)
        if n["kind"] == "input":
            vid = n["var"]
            return "in_%s" % m.input_name[vid]
        if n["kind"] == "reg":
            _vid, c, idx = m.reg_slot[nid]
            return "reg%d_[%d]" % (c, idx)
        if m.inlined.get(nid):
            return self._compute(n["expr"], ctx, cond)
        if m.field.get(nid):
            c, idx = m.field_idx[nid]
            return "%s[%d]" % (_arr_of(c), idx)
        return "l%d" % nid

    def _read_tree(self, t, ctx=None, cond=False):
        if "node" in t:
            return self._read_node(t["node"], ctx, cond)
        if "const" in t:
            cls = clsv(int(t["width"]))
            return _lit(_const_value(t["const"]), int(t["width"]), cls)
        return self._compute(t, ctx, cond)

    def _compute(self, t, ctx=None, cond=False):
        if "node" in t or "const" in t:
            return self._read_tree(t, ctx, cond)
        if ctx is not None:
            key = self._cse_key(t)
            name = ctx.hoisted.get(key)
            if name is not None:
                ctx.saved += ctx.cand[key][1]
                return name
            if not cond and key in ctx.cand:
                expr = self._compute_impl(t, ctx, cond)
                name = "cse%d" % ctx.counter
                ctx.counter += 1
                cls = clsv(int(t["width"]))
                ctx.pre.append("%s %s = %s;" % (_type_of(cls), name, expr))
                ctx.hoisted[key] = name
                self.cse_locals += 1
                return name
        return self._compute_impl(t, ctx, cond)

    def _compute_impl(self, t, ctx=None, cond=False):
        eir = self.eir
        if "node" in t or "const" in t:
            return self._read_tree(t, ctx, cond)
        width = int(t["width"])
        name = t["op"]
        signed = bool(t.get("signed", False))
        args = t.get("args", [])
        ccls = clsv(width)
        argw = [eir.tree_width(a) for a in args]
        argc = [clsv(w) for w in argw]
        dcls = max([ccls] + argc) if argc else ccls

        def arg(i):
            return self._cvt(self._read_tree(args[i], ctx, cond),
                             argc[i], dcls)

        def finish(expr):
            return self._finish(expr, dcls, ccls, width)

        def truth(expr, cls):
            return self._truth(expr, cls)

        if name == "not":
            if dcls == 0:
                return _wrap("~(%s)" % arg(0), width)
            if dcls == 1:
                return finish("~(%s)" % arg(0))
            return finish("gs_w_not(%s)" % arg(0))
        if name == "neg":
            if dcls == 0:
                return _wrap("(0ULL - (%s))" % arg(0), width)
            if dcls == 1:
                return finish("((gs_u128)0 - (%s))" % arg(0))
            return finish("gs_w_neg(%s)" % arg(0))
        if name in ("and", "or", "xor", "add", "sub", "mul"):
            opstr = {"and": "&", "or": "|", "xor": "^",
                     "add": "+", "sub": "-", "mul": "*"}[name]
            if dcls == 0:
                return _wrap("((%s) %s (%s))" % (arg(0), opstr, arg(1)), width)
            if dcls == 1:
                return finish("((%s) %s (%s))" % (arg(0), opstr, arg(1)))
            return finish("gs_w_%s(%s, %s)" % (name, arg(0), arg(1)))
        if name in ("div", "mod"):
            if dcls == 0:
                if signed:
                    fn = "gs_sdiv" if name == "div" else "gs_smod"
                    return "%s((%s), (%s), %d)" % (fn, arg(0), arg(1), width)
                opstr = "/" if name == "div" else "%"
                return _wrap("(((%s) == 0) ? 0ULL : ((%s) %s (%s)))"
                             % (arg(1), arg(0), opstr, arg(1)), width)
            if dcls == 1:
                if signed:
                    fn = "gs_sdiv128" if name == "div" else "gs_smod128"
                else:
                    fn = "gs_udiv128" if name == "div" else "gs_umod128"
                return finish("%s((%s), (%s), %d)" % (fn, arg(0), arg(1),
                                                      width))
            fn = ("gs_w_sdiv" if signed else "gs_w_udiv") if name == "div" \
                else ("gs_w_smod" if signed else "gs_w_umod")
            return finish("%s((%s), (%s), %d)" % (fn, arg(0), arg(1), width))
        if name in ("shl", "shr"):
            if dcls == 0:
                opstr = "<<" if name == "shl" else ">>"
                if argw[0] <= 0:
                    return "0ULL"
                return _wrap("(((%s) >= %d) ? 0ULL : ((%s) %s (%s)))"
                             % (arg(1), argw[0], arg(0), opstr, arg(1)), width)
            if dcls == 1:
                fn = "gs_shl128" if name == "shl" else "gs_shr128"
                return finish("(((%s) >= %d) ? (gs_u128)0 : %s((%s), (%s), %d))"
                              % (arg(1), argw[0], fn, arg(0), arg(1), width))
            fn = "gs_w_shl" if name == "shl" else "gs_w_shr"
            return finish("((gs_w_shift_count(%s) >= (uint64_t)%d) ? "
                          "gs_w_zero<%d>() : %s((%s), (%s), %d))"
                          % (arg(1), argw[0], dcls, fn, arg(0), arg(1), width))
        if name == "sar":
            if dcls == 0:
                return _wrap("gs_sar((%s), (%s), %d)"
                             % (arg(0), arg(1), argw[0]), width)
            if dcls == 1:
                return finish("gs_sar128((%s), (%s), %d)"
                              % (arg(0), arg(1), argw[0]))
            return finish("gs_w_sar((%s), (%s), %d)"
                          % (arg(0), arg(1), argw[0]))
        if name in ("eq", "ne"):
            if dcls >= 2:
                cmp = "gs_w_cmp_u(%s, %s)" % (arg(0), arg(1))
                return "((uint64_t)(%s %s 0))" % (
                    cmp, "==" if name == "eq" else "!=")
            opstr = "==" if name == "eq" else "!="
            return "((uint64_t)(((%s) %s (%s)) ? 1ULL : 0ULL))" % (
                arg(0), opstr, arg(1))
        if name in ("lt", "le", "gt", "ge"):
            opstr = {"lt": "<", "le": "<=", "gt": ">",
                     "ge": ">="}[name]
            if dcls >= 2:
                if signed:
                    cmp = "gs_w_cmp_s(%s, %s, %d, %d)" % (
                        arg(0), arg(1), argw[0], argw[1])
                else:
                    cmp = "gs_w_cmp_u(%s, %s)" % (arg(0), arg(1))
                return "((uint64_t)((%s) %s 0 ? 1ULL : 0ULL))" % (cmp, opstr)
            if signed:
                if dcls == 0:
                    x = "gs_sext((%s), %d)" % (arg(0), argw[0])
                    y = "gs_sext((%s), %d)" % (arg(1), argw[1])
                else:
                    x = "gs_sext128((%s), %d)" % (arg(0), argw[0])
                    y = "gs_sext128((%s), %d)" % (arg(1), argw[1])
                return ("((uint64_t)(((int64_t)(%s) %s (int64_t)(%s)) ? "
                        "1ULL : 0ULL))" % (x, opstr, y))
            return "((uint64_t)(((%s) %s (%s)) ? 1ULL : 0ULL))" % (
                arg(0), opstr, arg(1))
        if name in ("logand", "logor"):
            if dcls >= 2:
                nz0 = "gs_w_nonzero(%s)" % arg(0)
                nz1 = "gs_w_nonzero(%s)" % arg(1)
            else:
                nz0 = "((%s) != 0)" % arg(0)
                nz1 = "((%s) != 0)" % arg(1)
            joiner = " && " if name == "logand" else " || "
            return "((uint64_t)((%s%s%s) ? 1ULL : 0ULL))" % (nz0, joiner, nz1)
        if name == "lognot":
            if dcls >= 2:
                return "((uint64_t)(gs_w_nonzero(%s) ? 0ULL : 1ULL))" % arg(0)
            return "((uint64_t)(((%s) == 0) ? 1ULL : 0ULL))" % arg(0)
        if name in ("redand", "redor", "redxor"):
            aw = argw[0]
            ac = argc[0]
            x = self._read_tree(args[0], ctx, cond)
            if ac >= 2:
                return "%s(%s, %d)" % ("gs_w_" + name, x, aw)
            if ac == 1:
                return "%s(%s, %d)" % ("gs_" + name + "128", x, aw)
            if name == "redand":
                return "((uint64_t)(((%s) == 0x%XULL) ? 1ULL : 0ULL))" % (
                    x, _mask_lit(aw))
            if name == "redor":
                return "((uint64_t)(((%s) != 0) ? 1ULL : 0ULL))" % x
            return "((uint64_t)(__builtin_popcountll(%s) & 1ULL))" % x
        if name == "mux":
            cond_expr = self._read_tree(args[0], ctx, cond)
            cond_cls = argc[0]
            dcls2 = max([ccls, argc[1], argc[2]])
            then = self._cvt(self._read_tree(args[1], ctx, True),
                             argc[1], dcls2)
            els = self._cvt(self._read_tree(args[2], ctx, True),
                            argc[2], dcls2)
            return self._finish("((%s) ? (%s) : (%s))"
                                % (truth(cond_expr, cond_cls), then, els),
                                dcls2, ccls, width)
        if name == "concat":
            vals = [self._read_tree(a, ctx, cond) for a in args]
            widths = [eir.tree_width(a) for a in args]
            total = sum(widths)
            offset = total
            terms = []
            for val, aw, ac in zip(vals, widths, argc):
                offset -= aw
                v = self._cvt(val, ac, ccls)
                if ccls == 0:
                    terms.append("(%s)" % v if offset == 0
                                 else "((%s) << %d)" % (v, offset))
                elif ccls == 1:
                    terms.append("gs_shl128_const(%s, %d, %d)"
                                 % (v, offset, total))
                else:
                    terms.append("gs_w_shl_const(%s, %d, %d)"
                                 % (v, offset, total))
            if len(terms) == 1:
                expr = terms[0]
            elif ccls >= 2:
                expr = terms[0]
                for term in terms[1:]:
                    expr = "gs_w_or(%s, %s)" % (expr, term)
            else:
                expr = " | ".join(terms)
            return self._finish(expr, ccls, ccls, width)
        if name == "slice":
            ac = argc[0]
            x = self._read_tree(args[0], ctx, cond)
            lsb = int(t.get("lsb", 0))
            if ac == 0:
                expr = "(0ULL)" if lsb >= 64 else "((%s) >> %d)" % (x, lsb)
            elif ac == 1:
                expr = "gs_shr128_const(%s, %d, 128)" % (x, lsb)
            else:
                expr = "gs_w_shr_const(%s, %d, %d)" % (x, lsb, argw[0])
            return self._cvt(self._mask(expr, ac, width), ac, ccls)
        if name == "sext":
            aw = argw[0]
            x = self._cvt(self._read_tree(args[0], ctx, cond), argc[0], ccls)
            if ccls == 0:
                return _wrap("gs_sext((%s), %d)" % (x, aw), width)
            if ccls == 1:
                return self._mask("gs_sext128((%s), %d)" % (x, aw), 1, width)
            return self._mask("gs_w_sext((%s), %d)" % (x, aw), ccls, width)
        if name == "zext":
            return self._mask(self._cvt(self._read_tree(args[0], ctx, cond),
                                        argc[0], ccls), ccls, width)
        if name == "replicate":
            aw = argw[0]
            x = self._read_tree(args[0], ctx, cond)
            ac = argc[0]
            val = self._cvt(x, ac, ccls)
            count = int(t.get("count", 1))
            total = aw * count
            terms = []
            for k in range(count):
                offset = (count - 1 - k) * aw
                if ccls == 0:
                    terms.append("(%s)" % val if offset == 0
                                 else "((%s) << %d)" % (val, offset))
                elif ccls == 1:
                    terms.append("gs_shl128_const(%s, %d, %d)"
                                 % (val, offset, total))
                else:
                    terms.append("gs_w_shl_const(%s, %d, %d)"
                                 % (val, offset, total))
            if len(terms) == 1:
                expr = terms[0]
            elif ccls >= 2:
                expr = terms[0]
                for term in terms[1:]:
                    expr = "gs_w_or(%s, %s)" % (expr, term)
            else:
                expr = " | ".join(terms)
            return self._finish(expr, ccls, ccls, width)
        raise ValueError("unknown tree op %r" % name)

    def _activate_lines(self, gid, targets):
        cw = gid // _ACTIVE_WIDTH
        same = 0
        words = {}
        for tg in targets:
            tw = tg // _ACTIVE_WIDTH
            if tw == cw:
                same |= 1 << (tg % _ACTIVE_WIDTH)
            else:
                words[tw] = words.get(tw, 0) | (1 << (tg % _ACTIVE_WIDTH))
        out = []
        if same:
            out.append("f |= 0x%02X;" % same)
        for tw in sorted(words):
            out.append("active_[%d] |= 0x%02X;" % (tw, words[tw]))
        return out

    def _set_active_lines(self, targets):
        words = {}
        for tg in targets:
            tw = tg // _ACTIVE_WIDTH
            words[tw] = words.get(tw, 0) | (1 << (tg % _ACTIVE_WIDTH))
        return ["active_[%d] |= 0x%02X;" % (tw, words[tw])
                for tw in sorted(words)]

    def _mem_read_expr(self, n):
        m = self.m
        eir = self.eir
        mv = eir.var(n["mem"])
        mc = m.mem_cls[n["mem"]]
        depth = int(mv.get("array", {}).get("depth", 0)) if mv.get("array") \
            else 0
        addr = self._cvt(self._read_tree(n["expr"]), clsv(eir.tree_width(
            n["expr"])), 0)
        name = "mem_%s" % m.mem_name[n["mem"]]
        zero = _zero_of(mc)
        return addr, "((_a < %d) ? %s[_a] : %s)" % (depth, name, zero), mc, depth

    def _pn_change_block(self, nid, expr, lines, c, decl):
        """Wrap a computed node value with shadow-change and oracle counters.

        The value is still assigned exactly as in the plain model; only a
        shadow compare and counters are added, so semantics are unchanged.
        """
        m = self.m
        gid = m.group_of_node[nid]
        bit = m.pn_gmask[gid][nid]
        cons = m.pn_cons[nid]
        ops = m.pn_node_ops[nid]
        sc, si = m.pn_shadow[nid]
        assert sc == c
        lines.append(decl)
        lines.append("  %s _n = %s;" % (_type_of(c), expr))
        lines.append("  bool _c = (_n != pn_shadow%d_[%d]);" % (c, si))
        lines.append("  pn_shadow%d_[%d] = _n;" % (c, si))
        lines.append("  pn_changes_[%d] += (uint64_t)_c;" % m.pn_slot[nid])
        lines.append("  if (_c) pn_ops_changed_[%d] += %d;" % (gid, ops))
        if m.field.get(nid):
            c2, fi = m.field_idx[nid]
            assert c2 == c
            lines.append("  if (_c) { %s[%d] = _n;" % (_arr_of(c), fi))
            for s in self._activate_lines(gid, m.node_ext.get(nid, [])):
                lines.append("    " + s)
            for tg, mask in sorted(m.pn_seed_field.get(nid, {}).items()):
                lines.append("    pn_dirty_[%d] |= 0x%XULL; ++pn_seed_events_;"
                             % (tg, mask))
            lines.append("  }")
        else:
            lines.append("  l%d = _n;" % nid)
        lines.append("  if (_om & 0x%XULL) {" % bit)
        lines.append("    pn_evals_oracle_[%d]++; pn_oracle_evals_g_[%d]++; "
                     "pn_ops_oracle_[%d] += %d;"
                     % (m.pn_slot[nid], gid, gid, ops))
        if cons:
            lines.append("    if (_c) _om |= 0x%XULL;" % cons)
        lines.append("  }")
        lines.append("}")

    def _emit_node_assign(self, nid, lines, ctx=None):
        m = self.m
        n = self.eir.node(nid)
        if n["kind"] == "input":
            return
        if ctx is not None:
            ctx.pre = []
        if n["kind"] == "reg":
            vid, c, idx = m.reg_slot[nid]
            v = self.eir.var(vid)
            ac = clsv(self.eir.tree_width(n["expr"]))
            val = self._cvt(self._mask(self._read_tree(n["expr"], ctx),
                                       ac, int(v["width"])), ac, c)
            if ctx is not None:
                lines.extend(ctx.pre)
            if m.profile_nodes:
                gid = m.group_of_node[nid]
                bit = m.pn_gmask[gid][nid]
                cons = m.pn_cons[nid]
                ops = m.pn_node_ops[nid]
                lines.append("{ %s _nv = %s;" % (_type_of(c), val))
                lines.append("  reg_next_buf%d_[%d] = _nv;" % (c, idx))
                if m.dirty_regs:
                    lines.append("  if (!dp%d_[%d]) { dp%d_[%d] = 1; "
                                 "dr%d_[nd%d_++] = %d; }"
                                 % (c, idx, c, idx, c, c, idx))
                lines.append("  if (_om & 0x%XULL) {" % bit)
                lines.append("    pn_evals_oracle_[%d]++; "
                             "pn_oracle_evals_g_[%d]++; "
                             "pn_ops_oracle_[%d] += %d;"
                             % (m.pn_slot[nid], gid, gid, ops))
                if cons:
                    lines.append("    if (_nv != reg%d_[%d]) _om |= 0x%XULL;"
                                 % (c, idx, cons))
                lines.append("  }")
                lines.append("}")
            elif m.dirty_regs:
                lines.append("reg_next_buf%d_[%d] = %s;" % (c, idx, val))
                lines.append("if (!dp%d_[%d]) { dp%d_[%d] = 1; "
                             "dr%d_[nd%d_++] = %d; }"
                             % (c, idx, c, idx, c, c, idx))
            else:
                lines.append("reg_next_buf%d_[%d] = %s;" % (c, idx, val))
            return
        if n["kind"] == "mem_read":
            mv = self.eir.var(n["mem"])
            mc = m.mem_cls[n["mem"]]
            depth = int(mv.get("array", {}).get("depth", 0)) if mv.get("array") \
                else 0
            ac = clsv(self.eir.tree_width(n["expr"]))
            addr = self._cvt(self._read_tree(n["expr"], ctx), ac, 0)
            val = self._cvt(self._mask(
                "((_a < %d) ? mem_%s[_a] : %s)"
                % (depth, m.mem_name[n["mem"]], _zero_of(mc)),
                mc, int(n["width"])), mc, m.node_cls[nid])
            if ctx is not None:
                lines.extend(ctx.pre)
            if m.profile_nodes:
                lines.append("{ uint64_t _a = %s;" % addr)
                self._pn_change_block(
                    nid, val, lines, m.node_cls[nid], "  /*addr*/")
                return
            if m.field.get(nid):
                c, fi = m.field_idx[nid]
                lines.append("{ uint64_t _a = %s;" % addr)
                lines.append("  %s _n = %s;" % (_type_of(c), val))
                lines.append("  if (_n != %s[%d]) { %s[%d] = _n;"
                             % (_arr_of(c), fi, _arr_of(c), fi))
                for s in self._activate_lines(m.group_of_node[nid],
                                              m.node_ext.get(nid, [])):
                    lines.append("    " + s)
                if m.gate_nodes:
                    for tg, mask in sorted(
                            m.pn_seed_field.get(nid, {}).items()):
                        lines.append("    pn_dirty_[%d] |= 0x%XULL;"
                                     % (tg, mask))
                lines.append("  } }")
            else:
                lines.append("{ uint64_t _a = %s;" % addr)
                lines.append("  l%d = %s;" % (nid, val))
                lines.append("}")
            return
        if n["kind"] != "comb":
            return
        expr = self._compute(n["expr"], ctx)
        if ctx is not None:
            lines.extend(ctx.pre)
        if m.profile_nodes:
            self._pn_change_block(nid, expr, lines, m.node_cls[nid], "{")
            return
        if m.field.get(nid):
            c, fi = m.field_idx[nid]
            lines.append("{ %s _n = %s;" % (_type_of(c), expr))
            lines.append("  if (_n != %s[%d]) { %s[%d] = _n;"
                         % (_arr_of(c), fi, _arr_of(c), fi))
            for s in self._activate_lines(m.group_of_node[nid],
                                          m.node_ext.get(nid, [])):
                lines.append("    " + s)
            if m.gate_nodes:
                for tg, mask in sorted(
                        m.pn_seed_field.get(nid, {}).items()):
                    lines.append("    pn_dirty_[%d] |= 0x%XULL;" % (tg, mask))
            lines.append("  } }")
        else:
            lines.append("l%d = %s;" % (nid, expr))

    def _emit_sink(self, sid, lines, ctx=None):
        m = self.m
        s = self.eir.sinks[sid]
        kind = s["kind"]
        if ctx is not None:
            ctx.pre = []
        if kind == "mem_write":
            wi = m.mem_write_index[sid]
            mc = m.mw_data_cls[sid]
            mv = self.eir.var(s["mem"])
            width = int(mv["width"])
            en_cls = clsv(self.eir.tree_width(s["enable"]))
            en = self._read_tree(s["enable"], ctx)
            addr = self._cvt(self._read_tree(s["addr"], ctx),
                             clsv(self.eir.tree_width(s["addr"])), 0)
            dc = clsv(self.eir.tree_width(s["data"]))
            data = self._cvt(self._mask(self._read_tree(s["data"], ctx),
                                        dc, width), dc, mc)
            if ctx is not None:
                lines.extend(ctx.pre)
            lines.append("mw_en_[%d] = %s ? 1 : 0;" %
                         (wi, self._truth(en, en_cls)))
            lines.append("if (mw_en_[%d]) {" % wi)
            lines.append("  mw_addr_[%d] = gs_to_u64(%s);" % (wi, addr))
            lines.append("  mw_data%d_[%d] = %s;" % (mc, wi, data))
            lines.append("}")
        elif kind in ("fwrite", "display"):
            si = m.side_index[sid]
            enable = s.get("enable")
            en = None
            if kind == "fwrite" and enable is not None:
                ec = clsv(self.eir.tree_width(enable))
                en = self._truth(self._read_tree(enable, ctx), ec)
            args = list(s.get("args", []))
            vals = ""
            widths = ""
            signs = ""
            if args:
                vals = ", ".join("gs_to_u64(%s)" % self._read_tree(a, ctx)
                                 for a in args)
                widths = ", ".join(str(self.eir.tree_width(a)) for a in args)
                signs = ", ".join("true" if self.eir.tree_signed(a) else "false"
                                  for a in args)
            if ctx is not None:
                lines.extend(ctx.pre)
            indent = ""
            if kind == "fwrite" and enable is not None:
                lines.append("side_en_[%d] = %s ? 1 : 0;" % (si, en))
                lines.append("if (side_en_[%d]) {" % si)
                indent = "  "
            else:
                lines.append("side_en_[%d] = 1;" % si)
            if not args:
                lines.append("%sside_buf_[%d] = gs_fmt(%s, nullptr, nullptr, "
                             "nullptr, 0);" % (indent, si,
                                               cxx_string(s.get("format", ""))))
            else:
                k = len(args)
                lines.append("%s{ uint64_t _fv[%d] = {%s}; int _fw[%d] = {%s}; "
                             "bool _fs[%d] = {%s};"
                             % (indent, k, vals, k, widths, k, signs))
                lines.append("%s  side_buf_[%d] = gs_fmt(%s, _fv, _fw, _fs, "
                             "%d); }" % (indent, si,
                                         cxx_string(s.get("format", "")), k))
            if kind == "fwrite" and enable is not None:
                lines.append("}")
        elif kind == "finish":
            lines.append("finished_ = true;")
        elif kind == "unsupported":
            pass
        else:
            raise ValueError("unknown sink kind %r" % kind)

    def _activation(self, targets):
        return self._set_active_lines(targets)

    def _gate_entry_lines(self, gid):
        return [
            "uint64_t _gm = pn_dirty_[%d];" % gid,
            "pn_dirty_[%d] = 0;" % gid,
        ]

    def _pn_entry_lines(self, gid):
        """Per-entry node-activity bookkeeping, emitted inside the group body.

        The conservative mask walk is exactly the machinery P2 will emit: the
        entry consumes the seed mask, walks nodes in id order (so consumers
        always have a higher slot), and an evaluated node sets its same-group
        consumers without a value compare.
        """
        m = self.m
        nodes = m.pn_gslots[gid]
        n = len(nodes)
        gops = m.pn_group_ops[gid]
        out = [
            "uint64_t _pn_dm = pn_dirty_[%d];" % gid,
            "pn_dirty_[%d] = 0;" % gid,
            "pn_entries_[%d]++;" % gid,
            "pn_entries_step_++;",
            "if (pn_last_[%d] + 1 == cycle_) ++pn_run_[%d]; "
            "else { pn_run_[%d] = 1; ++pn_runs_[%d]; }"
            % (gid, gid, gid, gid),
            "pn_last_[%d] = cycle_;" % gid,
            "if (pn_run_[%d] > pn_maxrun_[%d]) "
            "pn_maxrun_[%d] = pn_run_[%d];" % (gid, gid, gid, gid),
            "pn_ops_entered_ += %d;"
            % (gops + m.pn_group_sink_ops[gid]),
        ]
        if n:
            out.append("static const uint32_t _pn_nd[] = {%s};"
                       % ", ".join(str(m.pn_slot[x]) for x in nodes))
            out.append("static const uint32_t _pn_op[] = {%s};"
                       % ", ".join(str(m.pn_node_ops[x]) for x in nodes))
            out.append("static const uint64_t _pn_cm[] = {%s};"
                       % ", ".join("0x%XULL" % m.pn_cons[x] for x in nodes))
            out.extend([
                "uint64_t _pn_cn = _pn_dm;",
                "uint32_t _pn_nev = 0;",
                "uint64_t _pn_oev = 0;",
                "uint32_t _pn_ent = ++pn_gentno_[%d];" % gid,
                "while (_pn_cn) {",
                "  int _pn_s = __builtin_ctzll(_pn_cn);",
                "  _pn_cn &= _pn_cn - 1;",
                "  { uint32_t _pn_id = _pn_nd[_pn_s];",
                "    if (pn_nlast_[_pn_id] + 1 == _pn_ent) "
                "++pn_nrun_[_pn_id]; "
                "else { pn_nrun_[_pn_id] = 1; ++pn_nruns_[_pn_id]; }",
                "    pn_nlast_[_pn_id] = _pn_ent;",
                "    if (pn_nrun_[_pn_id] > pn_nmaxrun_[_pn_id]) "
                "pn_nmaxrun_[_pn_id] = pn_nrun_[_pn_id]; }",
                "  pn_evals_cons_[_pn_nd[_pn_s]]++;",
                "  _pn_nev++;",
                "  _pn_oev += _pn_op[_pn_s];",
                "  _pn_cn |= _pn_cm[_pn_s];",
                "}",
                "pn_evals_g_[%d] += _pn_nev;" % gid,
                "pn_ops_eval_[%d] += _pn_oev;" % gid,
                "if (_pn_nev == %d) pn_full_entries_++;" % n,
                "if (_pn_nev == 0) pn_zero_entries_++;",
                "pn_hist_nev_[_pn_nev < 36 ? _pn_nev : 35]++;",
                "pn_hist_nev_w_[_pn_nev < 36 ? _pn_nev : 35] += %d;" % gops,
                "unsigned _pn_r = _pn_nev * 10 / %d;" % n,
                "pn_hist_ratio_[_pn_r]++;",
                "pn_hist_ratio_w_[_pn_r] += %d;" % gops,
                "unsigned _pn_ob = (unsigned)(_pn_oev >> 5);",
                "if (_pn_ob > 79) _pn_ob = 79;",
                "pn_hist_ops_[_pn_ob]++;",
                "pn_hist_ops_w_[_pn_ob] += %d;" % gops,
                "uint64_t _om = _pn_dm;",
            ])
        else:
            out.append("uint64_t _om = 0; (void)_om;")
        return out

    def _header(self):
        m = self.m
        lines = []
        add = lines.append
        add("#pragma once")
        add("#include <cstdint>")
        add("#include <cstdio>")
        add("#include <cstring>")
        add("#include <cstdlib>")
        add("#include <string>")
        add("#include <vector>")
        add("#include <array>")
        add("")
        add("using gs_u128 = unsigned __int128;")
        add("using gs_s128 = __int128;")
        add("static constexpr int GSIM_LANES = %d;" % m.max_lanes)
        add("template <int L> struct GsimWideT { uint64_t l[L]; };")
        add("")
        add("/// GSIM-style 2-state execution model. See docs/EIR.md.")
        add("class GsimModel {")
        add(" public:")
        add("  GsimModel();")
        add("  void step();")
        add("  uint64_t cycle() const;")
        add("  bool finished() const;")
        for v, kind in m.ports:
            cname = self._port_cname(v)
            if kind == "input":
                if int(v["width"]) <= 64:
                    add("  void set_%s(uint64_t v);" % cname)
                else:
                    add("  void set_%s(const std::array<uint64_t, "
                        "GSIM_LANES>& v);" % cname)
            if kind in ("input", "output", "reg"):
                add("  %s get_%s() const;" % (self._port_type(v), cname))
        if m.profile:
            add("  uint64_t profile_groups_checked() const;")
            add("  uint64_t profile_groups_active() const;")
            add("  uint64_t profile_ops_evaluated() const;")
        if m.profile_phases or m.profile_nodes:
            add("  ~GsimModel();")
            add("  void profile_dump(const char* prefix) const;")
        add("")
        add(" private:")
        add("  void settle();")
        add("  void commit();")
        for k in range(self._n_chunks()):
            add("  void settle_c%d();" % k)
        add("")
        for c in m.classes:
            add("  std::array<%s, %d> %s;"
                % (_type_of(c), m.n_fields.get(c, 0), _arr_of(c)))
        for c in m.classes:
            add("  std::array<%s, %d> reg%d_;"
                % (_type_of(c), m.n_regs.get(c, 0), c))
            add("  std::array<%s, %d> reg_next_buf%d_;"
                % (_type_of(c), m.n_regs.get(c, 0), c))
        add("  std::array<uint8_t, %d> active_;" % m.n_words)
        for v in m.eir.vars:
            if v["kind"] == "input":
                add("  %s in_%s;" % (_type_of(m.input_cls[v["id"]]),
                                     m.input_name[v["id"]]))
        add("  std::array<uint64_t, %d> mw_en_;" % len(m.mem_writes))
        add("  std::array<uint64_t, %d> mw_addr_;" % len(m.mem_writes))
        for c in sorted(set(m.mw_data_cls.values())) if m.mw_data_cls else []:
            add("  std::array<%s, %d> mw_data%d_;"
                % (_type_of(c), len(m.mem_writes), c))
        add("  std::array<std::string, %d> side_buf_;" % len(m.side_sinks))
        add("  std::array<uint8_t, %d> side_en_;" % len(m.side_sinks))
        if m.dirty_regs:
            for c in sorted(m.n_regs):
                n = m.n_regs[c]
                add("  std::array<uint32_t, %d> dr%d_;" % (n, c))
                add("  uint32_t nd%d_;" % c)
                add("  std::array<uint8_t, %d> dp%d_;" % (n, c))
        for v in m.mem_vars:
            add("  std::vector<%s> mem_%s;"
                % (_type_of(m.mem_cls[v["id"]]), m.mem_name[v["id"]]))
        add("  uint64_t cycle_;")
        add("  bool finished_;")
        if m.profile:
            add("  uint64_t profile_groups_checked_;")
            add("  uint64_t profile_groups_active_;")
            add("  uint64_t profile_ops_evaluated_;")
        if m.profile_phases:
            nch = self._n_chunks()
            add("  uint64_t pp_pre_, pp_commit_, pp_post_, pp_steps_;")
            add("  uint64_t pp_samples_;")
            add("  bool pp_detail_;")
            add("  uint8_t pp_phase_;")
            add("  uint64_t pp_chunk_[%d];" % (2 * nch))
        if m.profile_nodes or m.gate_nodes:
            add("  uint64_t pn_dirty_[%d];" % m.n_groups)
        if m.profile_nodes:
            add("  uint64_t pn_changes_[%d];" % len(m.pn_nodes))
            add("  uint64_t pn_evals_cons_[%d];" % len(m.pn_nodes))
            add("  uint64_t pn_evals_oracle_[%d];" % len(m.pn_nodes))
            add("  uint64_t pn_entries_[%d];" % m.n_groups)
            add("  uint64_t pn_evals_g_[%d];" % m.n_groups)
            add("  uint64_t pn_oracle_evals_g_[%d];" % m.n_groups)
            add("  uint64_t pn_ops_eval_[%d];" % m.n_groups)
            add("  uint64_t pn_ops_oracle_[%d];" % m.n_groups)
            add("  uint64_t pn_ops_changed_[%d];" % m.n_groups)
            add("  uint64_t pn_last_[%d];" % m.n_groups)
            add("  uint32_t pn_run_[%d];" % m.n_groups)
            add("  uint32_t pn_maxrun_[%d];" % m.n_groups)
            add("  uint32_t pn_runs_[%d];" % m.n_groups)
            add("  uint64_t pn_hist_nev_[36];")
            add("  uint64_t pn_hist_nev_w_[36];")
            add("  uint64_t pn_hist_ratio_[11];")
            add("  uint64_t pn_hist_ratio_w_[11];")
            add("  uint64_t pn_hist_ops_[80];")
            add("  uint64_t pn_hist_ops_w_[80];")
            add("  uint64_t pn_hist_gpc_[65];")
            add("  uint64_t pn_entries_step_, pn_entries_total_, pn_max_gpc_;")
            add("  uint64_t pn_steps_, pn_full_entries_, pn_zero_entries_;")
            add("  uint64_t pn_ops_entered_, pn_seed_events_;")
            add("  uint32_t pn_gentno_[%d];" % m.n_groups)
            add("  uint64_t pn_nlast_[%d];" % len(m.pn_nodes))
            add("  uint32_t pn_nrun_[%d];" % len(m.pn_nodes))
            add("  uint32_t pn_nmaxrun_[%d];" % len(m.pn_nodes))
            add("  uint32_t pn_nruns_[%d];" % len(m.pn_nodes))
            for c in sorted(m.pn_shadow_counts):
                add("  std::array<%s, %d> pn_shadow%d_;"
                    % (_type_of(c), m.pn_shadow_counts[c], c))
        add("};")
        add("")
        add("/// Number of top-level ports (inputs then outputs).")
        add("int gsim_port_count();")
        add("/// Name of port i.")
        add("const char* gsim_port_name(int i);")
        add("/// True when port i is a top-level input.")
        add("bool gsim_port_is_input(int i);")
        add("/// Number of 64-bit words in port i's value.")
        add("int gsim_port_lane_count(int i);")
        add("/// 64-bit word lane of port i; lanes are little-endian.")
        add("uint64_t gsim_port_get_lane(const GsimModel& m, int i, int lane);")
        add("/// Set top-level input port i from little-endian 64-bit lanes.")
        add("void gsim_port_set_lanes(GsimModel& m, int i, const uint64_t* "
            "lanes, int n);")
        add("/// Current low 64-bit word of port i.")
        add("uint64_t gsim_port_get(const GsimModel& m, int i);")
        add("/// Set the low 64-bit word of top-level input port i.")
        add("void gsim_port_set(GsimModel& m, int i, uint64_t v);")
        return "\n".join(lines) + "\n"

    def _port_cname(self, v):
        if v["kind"] == "input":
            return self.m.input_name[v["id"]]
        return self.m.output_name[v["id"]]

    def _port_type(self, v):
        if int(v["width"]) <= 64:
            return "uint64_t"
        return "std::array<uint64_t, GSIM_LANES>"

    def _n_chunks(self):
        return (self.m.n_words + self.m.settle_words - 1) // self.m.settle_words

    def _emit_profile_dump(self, add):
        m = self.m
        auto = "  __attribute__((unused)) auto* _unused = this;"
        add("GsimModel::~GsimModel() {")
        add("  const char* _p = std::getenv(\"GSIM_PROFILE_DUMP\");")
        add("  if (_p != nullptr && _p[0] != '\\0') profile_dump(_p);")
        add("}")
        add("")
        add("void GsimModel::profile_dump(const char* prefix) const {")
        add(auto)
        if m.profile_phases:
            nch = self._n_chunks()
            add("  { std::string _p = std::string(prefix) + \".phases.json\";")
            add("    FILE* _f = std::fopen(_p.c_str(), \"w\");")
            add("    if (_f != nullptr) {")
            add('      std::fprintf(_f, "{\\"steps\\":%llu,\\"samples\\":%llu,'
                '\\"pre_ticks\\":%llu,\\"commit_ticks\\":%llu,'
                '\\"post_ticks\\":%llu,\\"chunks\\":[",')
            add("          (unsigned long long)pp_steps_,")
            add("          (unsigned long long)pp_samples_,")
            add("          (unsigned long long)pp_pre_,")
            add("          (unsigned long long)pp_commit_,")
            add("          (unsigned long long)pp_post_);")
            add("      for (int _k = 0; _k < %d; ++_k) std::fprintf(_f, "
                "\"%%s[%%llu,%%llu]\", _k ? \",\" : \"\", "
                "(unsigned long long)pp_chunk_[_k], "
                "(unsigned long long)pp_chunk_[%d + _k]);" % (nch, nch))
            add('      std::fprintf(_f, "]}\\n");')
            add("      std::fclose(_f);")
            add("    } }")
        if m.profile_nodes:
            n_nodes = len(m.pn_nodes)
            n_groups = m.n_groups
            # Metadata tables.
            add("  static const uint32_t _pn_id[%d] = {%s};"
                % (max(1, n_nodes),
                   ", ".join(str(x) for x in m.pn_nodes) if n_nodes else "0"))
            add("  static const uint32_t _pn_grp[%d] = {%s};"
                % (max(1, n_nodes),
                   ", ".join(str(m.group_of_node[x])
                             for x in m.pn_nodes) if n_nodes else "0"))
            kk = {"comb": 0, "reg": 1, "mem_read": 2}
            add("  static const uint8_t _pn_kind[%d] = {%s};"
                % (max(1, n_nodes),
                   ", ".join(str(kk[m.pn_node_kind[x]]) for x in m.pn_nodes)
                   if n_nodes else "0"))
            add('  static const char* const _pn_kn[3] = '
                '{"comb", "reg", "mem_read"};')
            add("  static const uint8_t _pn_cls[%d] = {%s};"
                % (max(1, n_nodes),
                   ", ".join(str(m.pn_node_cls[x]) for x in m.pn_nodes)
                   if n_nodes else "0"))
            add("  static const uint32_t _pn_wid[%d] = {%s};"
                % (max(1, n_nodes),
                   ", ".join(str(m.pn_node_width[x]) for x in m.pn_nodes)
                   if n_nodes else "0"))
            add("  static const uint32_t _pn_ops[%d] = {%s};"
                % (max(1, n_nodes),
                   ", ".join(str(m.pn_node_ops[x]) for x in m.pn_nodes)
                   if n_nodes else "0"))
            # Nodes CSV.
            add("  { std::string _p = std::string(prefix) + \".nodes.csv\";")
            add("    FILE* _f = std::fopen(_p.c_str(), \"w\");")
            add("    if (_f != nullptr) {")
            add('      std::fprintf(_f, "id,group,kind,width_class,width,'
                'ops,changes,evals_cons,evals_oracle,eval_runs,'
                'eval_maxrun\\n");')
            add("      for (int _i = 0; _i < %d; ++_i) std::fprintf(_f, "
                "\"%%u,%%u,%%s,%%u,%%u,%%u,%%llu,%%llu,%%llu,%%u,%%u\\n\", "
                "_pn_id[_i], _pn_grp[_i], _pn_kn[_pn_kind[_i]], "
                "_pn_cls[_i], _pn_wid[_i], _pn_ops[_i], "
                "(unsigned long long)pn_changes_[_i], "
                "(unsigned long long)pn_evals_cons_[_i], "
                "(unsigned long long)pn_evals_oracle_[_i], "
                "pn_nruns_[_i], pn_nmaxrun_[_i]);" % n_nodes)
            add("      std::fclose(_f);")
            add("    } }")
            # Groups CSV.
            n_ops = [m.pn_group_ops[g] for g in range(n_groups)]
            n_sink = [m.pn_group_sink_ops[g] for g in range(n_groups)]
            n_cnt = [len(m.pn_gslots[g]) for g in range(n_groups)]
            add("  static const uint32_t _pn_gops[%d] = {%s};"
                % (max(1, n_groups), ", ".join(str(x) for x in n_ops)))
            add("  static const uint32_t _pn_gsink[%d] = {%s};"
                % (max(1, n_groups), ", ".join(str(x) for x in n_sink)))
            add("  static const uint8_t _pn_gn[%d] = {%s};"
                % (max(1, n_groups), ", ".join(str(x) for x in n_cnt)))
            add("  { std::string _p = std::string(prefix) + \".groups.csv\";")
            add("    FILE* _f = std::fopen(_p.c_str(), \"w\");")
            add("    if (_f != nullptr) {")
            add('      std::fprintf(_f, "id,nodes,ops,sink_ops,entries,'
                'evals_cons,ops_eval,ops_changed,evals_oracle,ops_oracle,'
                'max_run,runs\\n");')
            add("      for (int _g = 0; _g < %d; ++_g) std::fprintf(_f, "
                "\"%%d,%%u,%%u,%%u,%%llu,%%llu,%%llu,%%llu,%%llu,%%llu,"
                "%%u,%%u\\n\", _g, _pn_gn[_g], _pn_gops[_g], _pn_gsink[_g], "
                "(unsigned long long)pn_entries_[_g], "
                "(unsigned long long)pn_evals_g_[_g], "
                "(unsigned long long)pn_ops_eval_[_g], "
                "(unsigned long long)pn_ops_changed_[_g], "
                "(unsigned long long)pn_oracle_evals_g_[_g], "
                "(unsigned long long)pn_ops_oracle_[_g], "
                "pn_maxrun_[_g], pn_runs_[_g]);" % n_groups)
            add("      std::fclose(_f);")
            add("    } }")
            # Summary JSON with histograms.
            add("  { std::string _p = std::string(prefix) + "
                "\".summary.json\";")
            add("    FILE* _f = std::fopen(_p.c_str(), \"w\");")
            add("    if (_f != nullptr) {")
            add("      unsigned long long _oe = 0, _oc = 0, _oo = 0;")
            add("      unsigned long long _ec = 0, _eo = 0;")
            add("      for (int _g = 0; _g < %d; ++_g) {"
                % n_groups)
            add("        _oe += pn_ops_eval_[_g];"
                " _oc += pn_ops_changed_[_g];"
                " _oo += pn_ops_oracle_[_g];")
            add("        _ec += pn_evals_g_[_g];"
                " _eo += pn_oracle_evals_g_[_g]; }")
            add('      std::fprintf(_f, "{\\"steps\\":%llu,'
                '\\"entries\\":%llu,\\"max_entries_per_step\\":%llu,'
                '\\"ops_entered\\":%llu,\\"ops_eval\\":%llu,'
                '\\"ops_changed\\":%llu,\\"ops_oracle\\":%llu,'
                '\\"evals_cons\\":%llu,\\"evals_oracle\\":%llu,'
                '\\"full_entries\\":%llu,\\"zero_entries\\":%llu,'
                '\\"seed_events\\":%llu,",')
            add("          (unsigned long long)pn_steps_,")
            add("          (unsigned long long)pn_entries_total_,")
            add("          (unsigned long long)pn_max_gpc_,")
            add("          (unsigned long long)pn_ops_entered_,")
            add("          _oe, _oc, _oo, _ec, _eo,")
            add("          (unsigned long long)pn_full_entries_,")
            add("          (unsigned long long)pn_zero_entries_,")
            add("          (unsigned long long)pn_seed_events_);")

            def hist(name, arr, size, scale=1):
                add('      std::fprintf(_f, "\\"%s\\":[");' % name)
                add("      for (int _i = 0; _i < %d; ++_i) "
                    "std::fprintf(_f, \"%%s%%llu\", _i ? \",\" : \"\", "
                    "(unsigned long long)%s[_i]);" % (size, arr))
                add('      std::fprintf(_f, "],");')
            hist("hist_nev", "pn_hist_nev_", 36)
            hist("hist_nev_w", "pn_hist_nev_w_", 36)
            hist("hist_ratio", "pn_hist_ratio_", 11)
            hist("hist_ratio_w", "pn_hist_ratio_w_", 11)
            hist("hist_ops", "pn_hist_ops_", 80)
            hist("hist_ops_w", "pn_hist_ops_w_", 80)
            hist("hist_gpc", "pn_hist_gpc_", 65)
            add('      std::fprintf(_f, "\\"hist_ops_bucket\\":32,'
                '\\"hist_gpc_bucket\\":8}\\n");')
            add("      std::fclose(_f);")
            add("    } }")
        add("}")
        add("")

    def _source(self):
        m = self.m
        lines = []
        add = lines.append
        add('#include "model.h"')
        add("#include <cstdint>")
        add("#include <cstdio>")
        add("#include <cstring>")
        add("#include <cstdlib>")
        add("#include <string>")
        add("#include <vector>")
        add("#include <array>")
        add("")
        if m.profile_phases:
            add("#if defined(__x86_64__) || defined(__i386__)")
            add("#include <x86intrin.h>")
            add("static inline uint64_t gs_rdtsc() { return __rdtsc(); }")
            add("#else")
            add("static inline uint64_t gs_rdtsc() { return 0; }")
            add("#endif")
            add("")
        add(self.helpers)
        add("")

        n_chunks = self._n_chunks()
        for k in range(n_chunks):
            start = k * m.settle_words
            end = min(m.n_words, start + m.settle_words)
            add("void GsimModel::settle_c%d() {" % k)
            if m.profile_phases:
                add("  uint64_t _pp_ts = 0;")
                add("  if (pp_detail_) _pp_ts = gs_rdtsc();")
            for w in range(start, end):
                n_valid = min(_ACTIVE_WIDTH, m.n_groups - w * _ACTIVE_WIDTH)
                if n_valid <= 0:
                    continue
                if m.profile:
                    add("  if (active_[%d]) { profile_groups_checked_ += %d;"
                        % (w, n_valid))
                else:
                    add("  if (active_[%d]) {" % w)
                add("    uint8_t f = active_[%d];" % w)
                add("    active_[%d] = 0;" % w)
                for b in range(n_valid):
                    gid = w * _ACTIVE_WIDTH + b
                    if gid in m.ablate:
                        continue
                    body = []
                    for nid in m.group_nodes[gid]:
                        if m.inlined.get(nid):
                            continue
                        if m.field.get(nid):
                            continue
                        n = m.eir.node(nid)
                        if n["kind"] in ("comb", "mem_read"):
                            body.append("%s l%d;"
                                        % (_type_of(m.node_cls[nid]), nid))
                    cand = self._group_candidates(gid)
                    ctx = _CseCtx(cand) if cand else None
                    gated = m.gate_nodes and not m.group_sinks[gid]
                    if gated:
                        for nid in m.group_nodes[gid]:
                            if m.inlined.get(nid):
                                continue
                            sub = []
                            self._emit_node_assign(nid, sub, ctx)
                            if not sub:
                                continue
                            bit = m.pn_gmask[gid][nid]
                            body.append("if (_gm & 0x%XULL) {" % bit)
                            for ln in sub:
                                body.append("  " + ln)
                            cons = m.pn_cons[nid]
                            if cons:
                                body.append("  _gm |= 0x%XULL;" % cons)
                            body.append("}")
                    else:
                        for nid in m.group_nodes[gid]:
                            if m.inlined.get(nid):
                                continue
                            self._emit_node_assign(nid, body, ctx)
                    for sid in m.group_sinks[gid]:
                        self._emit_sink(sid, body, ctx)
                    if not body:
                        continue
                    if m.profile:
                        ops = m.group_ops(gid)
                        if ctx is not None:
                            ops -= ctx.saved
                        if ops < 0:
                            ops = 0
                        self.cse_saved += ctx.saved if ctx is not None else 0
                        add("    if (f & 0x%02X) { profile_groups_active_++; "
                            "profile_ops_evaluated_ += %d;"
                            % (1 << b, ops))
                    else:
                        if ctx is not None:
                            self.cse_saved += ctx.saved
                        add("    if (f & 0x%02X) {" % (1 << b))
                    if m.gate_nodes:
                        for ln in self._gate_entry_lines(gid):
                            add("      " + ln)
                    if m.profile_nodes:
                        for ln in self._pn_entry_lines(gid):
                            add("      " + ln)
                    for ln in body:
                        add("      " + ln)
                    add("    }")
                add("  }")
            if m.profile_phases:
                add("  if (pp_detail_) pp_chunk_[(int)pp_phase_ * %d + %d] "
                    "+= gs_rdtsc() - _pp_ts;" % (n_chunks, k))
            add("}")
            add("")

        add("void GsimModel::settle() {")
        for k in range(self._n_chunks()):
            add("  settle_c%d();" % k)
        add("}")
        add("")

        add("void GsimModel::commit() {")
        if m.dirty_regs:
            act = {}
            for c in sorted(m.n_regs):
                per = {}
                for nid in m.reg_nodes:
                    _vid, rc, idx = m.reg_slot[nid]
                    if rc == c:
                        per[idx] = m.reg_act[nid]
                vals = []
                offs = [0]
                for idx in range(m.n_regs[c]):
                    vals.extend(per.get(idx, []))
                    offs.append(len(vals))
                act[c] = (offs, vals)
                add("  static const uint32_t raoff%d_[%d] = {%s};"
                    % (c, len(offs), ", ".join(str(x) for x in offs)))
                add("  static const uint32_t raenc%d_[%d] = {%s};"
                    % (c, max(1, len(vals)),
                       ", ".join(str(x) for x in vals) if vals else "0"))
            if m.profile_nodes or m.gate_nodes:
                for c in sorted(m.n_regs):
                    ids = []
                    grps = []
                    ops = []
                    soffs = [0]
                    sg = []
                    sm = []
                    for idx in range(m.n_regs[c]):
                        nid = m.pn_reg_id.get((c, idx))
                        ids.append(m.pn_slot[nid] if nid is not None else 0)
                        grps.append(m.group_of_node[nid] if nid is not None
                                    else 0)
                        ops.append(m.pn_node_ops[nid] if nid is not None else 0)
                        if nid is not None:
                            for g, mask in sorted(
                                    m.pn_seed_reg.get(nid, {}).items()):
                                sg.append(g)
                                sm.append(mask)
                        soffs.append(len(sg))
                    if m.profile_nodes:
                        add("  static const uint32_t pn_regid%d_[%d] = {%s};"
                            % (c, len(ids),
                               ", ".join(str(x) for x in ids) if ids else "0"))
                        add("  static const uint32_t pn_reggrp%d_[%d] = {%s};"
                            % (c, len(grps),
                               ", ".join(str(x) for x in grps)
                               if grps else "0"))
                        add("  static const uint32_t pn_regops%d_[%d] = {%s};"
                            % (c, len(ops),
                               ", ".join(str(x) for x in ops) if ops else "0"))
                    add("  static const uint32_t pn_rsoff%d_[%d] = {%s};"
                        % (c, len(soffs),
                           ", ".join(str(x) for x in soffs)))
                    add("  static const uint32_t pn_rsg%d_[%d] = {%s};"
                        % (c, max(1, len(sg)),
                           ", ".join(str(x) for x in sg) if sg else "0"))
                    add("  static const uint64_t pn_rsm%d_[%d] = {%s};"
                        % (c, max(1, len(sm)),
                           ", ".join("0x%XULL" % x for x in sm)
                           if sm else "0"))
            for c in sorted(m.n_regs):
                add("  for (uint32_t _i = 0; _i < nd%d_; ++_i) {" % c)
                add("    uint32_t _r = dr%d_[_i]; dp%d_[_r] = 0;" % (c, c))
                add("    %s _nv = reg_next_buf%d_[_r];"
                    % (_type_of(c), c))
                add("    if (_nv != reg%d_[_r]) { reg%d_[_r] = _nv;"
                    % (c, c))
                add("      for (uint32_t _a = raoff%d_[_r]; "
                    "_a < raoff%d_[_r + 1]; ++_a) {"
                    % (c, c))
                add("        uint32_t _e = raenc%d_[_a]; "
                    "active_[_e >> 8] |= (uint8_t)_e; }" % c)
                if m.profile_nodes or m.gate_nodes:
                    add("      for (uint32_t _b = pn_rsoff%d_[_r]; "
                        "_b < pn_rsoff%d_[_r + 1]; ++_b) { "
                        "pn_dirty_[pn_rsg%d_[_b]] |= pn_rsm%d_[_b];%s }"
                        % (c, c, c, c,
                           " ++pn_seed_events_;" if m.profile_nodes else ""))
                if m.profile_nodes:
                    add("      pn_changes_[pn_regid%d_[_r]]++; "
                        "pn_ops_changed_[pn_reggrp%d_[_r]] += "
                        "pn_regops%d_[_r];" % (c, c, c))
                add("    }")
                add("  }")
                add("  nd%d_ = 0;" % c)
        else:
            for nid in m.reg_nodes:
                vid, c, idx = m.reg_slot[nid]
                add("  { %s _nv = reg_next_buf%d_[%d];"
                    % (_type_of(c), c, idx))
                add("    if (_nv != reg%d_[%d]) { reg%d_[%d] = _nv;"
                    % (c, idx, c, idx))
                for s in self._activation(m.reg_readers.get(nid, [])):
                    add("      " + s)
                if m.profile_nodes:
                    gid = m.group_of_node[nid]
                    add("      pn_changes_[%d]++; pn_ops_changed_[%d] += %d;"
                        % (m.pn_slot[nid], gid, m.pn_node_ops[nid]))
                if m.profile_nodes or m.gate_nodes:
                    for tg, mask in sorted(
                            m.pn_seed_reg.get(nid, {}).items()):
                        add("      pn_dirty_[%d] |= 0x%XULL;%s"
                            % (tg, mask,
                               " ++pn_seed_events_;" if m.profile_nodes
                               else ""))
                add("    } }")
        for v in m.mem_vars:
            add("  bool _mw_%d = false;" % v["id"])
        for sid in m.mem_writes:
            wi = m.mem_write_index[sid]
            s = m.eir.sinks[sid]
            mv = self.eir.var(s["mem"])
            depth = int(mv.get("array", {}).get("depth", 0)) if mv.get("array") \
                else 0
            mc = m.mem_cls[s["mem"]]
            add("  if (mw_en_[%d]) { uint64_t _a = mw_addr_[%d];" % (wi, wi))
            add("    if (_a < %d) mem_%s[_a] = mw_data%d_[%d];"
                % (depth, m.mem_name[s["mem"]], mc, wi))
            add("    _mw_%d = true; }" % s["mem"])
        for v in m.mem_vars:
            add("  if (_mw_%d) {" % v["id"])
            for s in self._activation(m.mem_read_groups.get(v["id"], [])):
                add("    " + s)
            if m.profile_nodes or m.gate_nodes:
                for g, mask in sorted(m.pn_seed_mem.get(v["id"], {}).items()):
                    add("    pn_dirty_[%d] |= 0x%XULL;%s"
                        % (g, mask,
                           " ++pn_seed_events_;" if m.profile_nodes else ""))
            add("  }")
        for sid in m.side_sinks:
            si = m.side_index[sid]
            s = m.eir.sinks[sid]
            add("  if (side_en_[%d]) {" % si)
            if s["kind"] == "display":
                add("    fputs(side_buf_[%d].c_str(), stdout); "
                    "fputc('\\n', stdout); fflush(stdout);" % si)
            else:
                fd = int(s.get("fd", 1))
                add("    { FILE* _fp = (%d == 2) ? stderr : stdout; "
                    "fputs(side_buf_[%d].c_str(), _fp); fflush(_fp); }"
                    % (fd, si))
            add("  }")
        add("}")
        add("")

        add("void GsimModel::step() {")
        if m.profile_nodes:
            add("  pn_entries_step_ = 0;")
        if m.profile_phases:
            add("  uint64_t _pp_t0 = gs_rdtsc();")
            add("  pp_detail_ = ((cycle_ & 127) == 0);")
            add("  pp_phase_ = 0;")
            add("  settle();")
            add("  uint64_t _pp_t1 = gs_rdtsc();")
            add("  commit();")
            add("  uint64_t _pp_t2 = gs_rdtsc();")
            add("  pp_phase_ = 1;")
            add("  settle();")
            add("  uint64_t _pp_t3 = gs_rdtsc();")
            add("  pp_pre_ += _pp_t1 - _pp_t0;")
            add("  pp_commit_ += _pp_t2 - _pp_t1;")
            add("  pp_post_ += _pp_t3 - _pp_t2;")
            add("  pp_steps_++;")
            add("  if (pp_detail_) pp_samples_++;")
        else:
            add("  settle();")
            add("  commit();")
            add("  settle();")
        if m.profile_nodes:
            add("  pn_steps_++;")
            add("  pn_entries_total_ += pn_entries_step_;")
            add("  unsigned _pn_gb = (unsigned)(pn_entries_step_ >> 3);")
            add("  if (_pn_gb > 64) _pn_gb = 64;")
            add("  pn_hist_gpc_[_pn_gb]++;")
            add("  if (pn_entries_step_ > pn_max_gpc_) "
                "pn_max_gpc_ = pn_entries_step_;")
        add("  cycle_++;")
        add("}")
        add("")

        add("GsimModel::GsimModel() {")
        for reason in m.unsupported:
            add("  fprintf(stderr, \"%%s\\n\", %s);"
                % cxx_string("unsupported: " + str(reason)))
        if m.unsupported:
            add("  std::abort();")
        add("  cycle_ = 0;")
        add("  finished_ = false;")
        for c in m.classes:
            add("  %s.fill(%s);" % (_arr_of(c), _zero_of(c)))
        for c in m.classes:
            add("  reg%d_.fill(%s);" % (c, _zero_of(c)))
            add("  reg_next_buf%d_.fill(%s);" % (c, _zero_of(c)))
        for w in range(m.n_words):
            n_valid = min(_ACTIVE_WIDTH, m.n_groups - w * _ACTIVE_WIDTH)
            mask = (1 << max(0, n_valid)) - 1
            add("  active_[%d] = 0x%02X;" % (w, mask))
        if m.dirty_regs:
            for c in sorted(m.n_regs):
                add("  nd%d_ = 0;" % c)
                add("  dp%d_.fill(0);" % c)
        add("  mw_en_.fill(0);")
        add("  mw_addr_.fill(0);")
        for c in sorted(set(m.mw_data_cls.values())) if m.mw_data_cls else []:
            add("  mw_data%d_.fill(%s);" % (c, _zero_of(c)))
        add("  side_en_.fill(0);")
        for v in m.eir.vars:
            if v["kind"] == "input":
                add("  in_%s = %s;" % (m.input_name[v["id"]],
                                      _zero_of(m.input_cls[v["id"]])))
        for nid in m.reg_nodes:
            vid, c, idx = m.reg_slot[nid]
            v = self.eir.var(vid)
            add("  reg%d_[%d] = %s;" % (c, idx, _lit(
                int(str(v.get("init", "0")), 10), int(v["width"]), c)))
        for v in m.mem_vars:
            depth = int(v.get("array", {}).get("depth", 0)) if v.get("array") \
                else 0
            add("  mem_%s.assign(%d, %s);"
                % (m.mem_name[v["id"]], depth, _zero_of(m.mem_cls[v["id"]])))
        if m.profile:
            add("  profile_groups_checked_ = 0;")
            add("  profile_groups_active_ = 0;")
            add("  profile_ops_evaluated_ = 0;")
        if m.profile_phases:
            add("  pp_pre_ = pp_commit_ = pp_post_ = pp_steps_ = 0;")
            add("  pp_samples_ = 0; pp_detail_ = false; pp_phase_ = 0;")
            add("  for (int i = 0; i < %d; ++i) pp_chunk_[i] = 0;"
                % (2 * self._n_chunks()))
        if m.profile_nodes:
            add("  pn_entries_step_ = pn_entries_total_ = pn_max_gpc_ = 0;")
            add("  pn_steps_ = pn_full_entries_ = pn_zero_entries_ = 0;")
            add("  pn_ops_entered_ = pn_seed_events_ = 0;")
            add("  for (int i = 0; i < %d; ++i) pn_gentno_[i] = 0;"
                % m.n_groups)
            add("  for (int i = 0; i < %d; ++i) {" % len(m.pn_nodes))
            add("    pn_changes_[i] = 0; pn_evals_cons_[i] = 0;")
            add("    pn_evals_oracle_[i] = 0; pn_nlast_[i] = ~(uint64_t)0;")
            add("    pn_nrun_[i] = 0; pn_nmaxrun_[i] = 0; pn_nruns_[i] = 0; }")
            add("  for (int i = 0; i < %d; ++i) {" % m.n_groups)
            add("    pn_dirty_[i] = 0;")
            add("    pn_entries_[i] = 0; pn_evals_g_[i] = 0;")
            add("    pn_oracle_evals_g_[i] = 0; pn_ops_eval_[i] = 0;")
            add("    pn_ops_oracle_[i] = 0; pn_ops_changed_[i] = 0;")
            add("    pn_last_[i] = 0; pn_run_[i] = 0; pn_maxrun_[i] = 0;")
            add("    pn_runs_[i] = 0; }")
            add("  for (int i = 0; i < 36; ++i) { "
                "pn_hist_nev_[i] = 0; pn_hist_nev_w_[i] = 0; }")
            add("  for (int i = 0; i < 11; ++i) { "
                "pn_hist_ratio_[i] = 0; pn_hist_ratio_w_[i] = 0; }")
            add("  for (int i = 0; i < 80; ++i) { "
                "pn_hist_ops_[i] = 0; pn_hist_ops_w_[i] = 0; }")
            add("  for (int i = 0; i < 65; ++i) pn_hist_gpc_[i] = 0;")
            for c in sorted(m.pn_shadow_counts):
                add("  pn_shadow%d_.fill(%s);"
                    % (c, _zero_of(c)))
            # Initial state: every group is active, so every emitted node is
            # a seed on the first settle.
            for gid in range(m.n_groups):
                if m.pn_gall[gid]:
                    add("  pn_dirty_[%d] = 0x%XULL;" % (gid, m.pn_gall[gid]))
        if m.gate_nodes and not m.profile_nodes:
            add("  for (int i = 0; i < %d; ++i) pn_dirty_[i] = 0;"
                % m.n_groups)
            for gid in range(m.n_groups):
                if m.pn_gall[gid]:
                    add("  pn_dirty_[%d] = 0x%XULL;" % (gid, m.pn_gall[gid]))
        add("}")
        add("")

        add("uint64_t GsimModel::cycle() const { return cycle_; }")
        add("bool GsimModel::finished() const { return finished_; }")
        add("")

        def emit_port_value(expr, cls):
            add("  std::array<uint64_t, GSIM_LANES> r{};")
            if cls == 1:
                add("  gs_u128 _x = %s;" % expr)
                add("  r[0] = (uint64_t)_x; r[1] = (uint64_t)(_x >> 64);")
            elif cls >= 2:
                add("  %s _x = %s;" % (_type_of(cls), expr))
                add("  for (int i = 0; i < %d; ++i) r[i] = _x.l[i];" % cls)
            add("  return r;")

        for v, kind in m.ports:
            if kind != "input":
                continue
            cname = self._port_cname(v)
            ic = m.input_name[v["id"]]
            vc = m.input_cls[v["id"]]
            width = int(v["width"])
            if width <= 64:
                add("void GsimModel::set_%s(uint64_t val) {" % cname)
                if width < 64:
                    add("  val &= 0x%XULL;" % _mask_lit(width))
                add("  if (val != in_%s) {" % ic)
                add("    in_%s = val;" % ic)
                for s in self._activation(m.input_readers.get(v["id"], [])):
                    add("    " + s)
                if m.profile_nodes or m.gate_nodes:
                    for g, mask in sorted(
                            m.pn_seed_input.get(v["id"], {}).items()):
                        add("    pn_dirty_[%d] |= 0x%XULL;%s"
                            % (g, mask,
                               " ++pn_seed_events_;" if m.profile_nodes
                               else ""))
                add("  }")
                add("}")
                add("uint64_t GsimModel::get_%s() const { return in_%s; }"
                    % (cname, ic))
            else:
                add("void GsimModel::set_%s(const std::array<uint64_t, "
                    "GSIM_LANES>& v) {" % cname)
                if vc == 1:
                    add("  gs_u128 val = (((gs_u128)v[1]) << 64) | v[0];")
                else:
                    add("  %s val = %s;" % (_type_of(vc), _zero_of(vc)))
                    add("  for (int i = 0; i < %d; ++i) val.l[i] = v[i];" % vc)
                add("  val = %s;" % self._mask("val", vc, width))
                add("  if (val != in_%s) {" % ic)
                add("    in_%s = val;" % ic)
                for s in self._activation(m.input_readers.get(v["id"], [])):
                    add("    " + s)
                if m.profile_nodes or m.gate_nodes:
                    for g, mask in sorted(
                            m.pn_seed_input.get(v["id"], {}).items()):
                        add("    pn_dirty_[%d] |= 0x%XULL;%s"
                            % (g, mask,
                               " ++pn_seed_events_;" if m.profile_nodes
                               else ""))
                add("  }")
                add("}")
                add("std::array<uint64_t, GSIM_LANES> GsimModel::get_%s() "
                    "const {" % cname)
                emit_port_value("in_%s" % ic, vc)
                add("}")

        for v, kind in m.ports:
            if kind != "output":
                continue
            cname = self._port_cname(v)
            add("%s GsimModel::get_%s() const {" % (self._port_type(v), cname))
            width = int(v["width"])
            nid = m.driver_node.get(v["id"])
            if nid is None:
                if width <= 64:
                    add("  return 0;")
                else:
                    add("  std::array<uint64_t, GSIM_LANES> r{};")
                    add("  return r;")
            else:
                n = self.eir.node(nid)
                c = m.node_cls[nid]
                if n["kind"] == "input":
                    expr = "in_%s" % m.input_name[n["var"]]
                elif n["kind"] == "reg":
                    _vid, c, idx = m.reg_slot[nid]
                    expr = "reg%d_[%d]" % (c, idx)
                else:
                    fc, fi = m.field_idx[nid]
                    c = fc
                    expr = "%s[%d]" % (_arr_of(fc), fi)
                if width <= 64:
                    add("  return %s;" % self._cvt(expr, c, 0))
                else:
                    emit_port_value(expr, c)
            add("}")

        for v, kind in m.ports:
            if kind != "reg":
                continue
            cname = self._port_cname(v)
            c = clsv(int(v["width"]))
            nid = None
            for rn in m.reg_nodes:
                if self.eir.node(rn)["var"] == v["id"]:
                    nid = rn
                    break
            if nid is None:
                add("%s GsimModel::get_%s() const { return %s; }"
                    % (self._port_type(v), cname, _zero_of(c)))
                continue
            _vid, c, idx = m.reg_slot[nid]
            expr = "reg%d_[%d]" % (c, idx)
            add("%s GsimModel::get_%s() const {" % (self._port_type(v), cname))
            if int(v["width"]) <= 64:
                add("  return %s;" % expr)
            else:
                emit_port_value(expr, c)
            add("}")

        if m.profile:
            add("uint64_t GsimModel::profile_groups_checked() const { return "
                "profile_groups_checked_; }")
            add("uint64_t GsimModel::profile_groups_active() const { return "
                "profile_groups_active_; }")
            add("uint64_t GsimModel::profile_ops_evaluated() const { return "
                "profile_ops_evaluated_; }")
        if m.profile_phases or m.profile_nodes:
            self._emit_profile_dump(add)
        add("")

        add("int gsim_port_count() { return %d; }" % len(m.ports))
        add("const char* gsim_port_name(int i) {")
        add("  static const char* const names[%d] = {%s};"
            % (len(m.ports), ", ".join(cxx_string(v["name"])
                                       for v, _k in m.ports)))
        add("  return (i >= 0 && i < %d) ? names[i] : \"\";" % len(m.ports))
        add("}")
        add("bool gsim_port_is_input(int i) {")
        add("  static const bool inputs[%d] = {%s};"
            % (len(m.ports), ", ".join("true" if k == "input" else "false"
                                       for _v, k in m.ports)))
        add("  return (i >= 0 && i < %d) ? inputs[i] : false;" % len(m.ports))
        add("}")
        add("int gsim_port_lane_count(int i) {")
        add("  static const int counts[%d] = {%s};"
            % (len(m.ports), ", ".join(str(max(1, (int(v["width"]) + 63) // 64))
                                       for v, _k in m.ports)))
        add("  return (i >= 0 && i < %d) ? counts[i] : 0;" % len(m.ports))
        add("}")
        add("uint64_t gsim_port_get_lane(const GsimModel& m, int i, int lane) {")
        add("  (void)m; (void)lane;")
        add("  switch (i) {")
        for i, (v, _k) in enumerate(m.ports):
            cname = self._port_cname(v)
            if int(v["width"]) <= 64:
                add("    case %d: return (lane == 0) ? m.get_%s() : 0;"
                    % (i, cname))
            else:
                add("    case %d: { auto a = m.get_%s(); "
                    "return (lane >= 0 && lane < GSIM_LANES) ? a[lane] : 0; }"
                    % (i, cname))
        add("    default: return 0;")
        add("  }")
        add("}")
        add("void gsim_port_set_lanes(GsimModel& m, int i, const uint64_t* lanes, "
            "int n) {")
        add("  (void)m; (void)lanes; (void)n;")
        add("  switch (i) {")
        for i, (v, k) in enumerate(m.ports):
            if k != "input":
                add("    case %d: break;" % i)
                continue
            cname = self._port_cname(v)
            if int(v["width"]) <= 64:
                add("    case %d: m.set_%s(n > 0 ? lanes[0] : 0); break;"
                    % (i, cname))
            else:
                add("    case %d: { std::array<uint64_t, GSIM_LANES> a{}; "
                    "for (int k = 0; k < n && k < GSIM_LANES; ++k) "
                    "a[k] = lanes[k]; m.set_%s(a); break; }" % (i, cname))
        add("    default: break;")
        add("  }")
        add("}")
        add("uint64_t gsim_port_get(const GsimModel& m, int i) {")
        add("  return gsim_port_get_lane(m, i, 0);")
        add("}")
        add("void gsim_port_set(GsimModel& m, int i, uint64_t v) {")
        add("  gsim_port_set_lanes(m, i, &v, 1);")
        add("}")
        return "\n".join(lines) + "\n"

    def generate(self, out_dir):
        os.makedirs(out_dir, exist_ok=True)
        header = self._header()
        source = self._source()
        self.m.stats["cse_max_ops"] = self.m.cse_max_ops
        self.m.stats["cse_locals"] = self.cse_locals
        self.m.stats["cse_saved_ops"] = self.cse_saved
        with open(os.path.join(out_dir, "model.h"), "w") as f:
            f.write(header)
        with open(os.path.join(out_dir, "model.cpp"), "w") as f:
            f.write(source)
        with open(os.path.join(out_dir, "stats.json"), "w") as f:
            json.dump(self.m.stats, f, sort_keys=True, indent=2)
        return self.m


def generate(eir_path, out_dir, groups_path="auto", cap=35, profile=False,
             inline=True, dirty_regs=False, policy="cost", cse_max_ops=0,
             settle_words=_WORDS_PER_FUNC, profile_phases=False,
             profile_nodes=False, ablate_groups=(), gate_nodes=False):
    obj = _load_json(eir_path)
    eir = _Eir(obj)
    groups = _load_groups(groups_path, eir, cap)
    model = _Model(eir, groups, profile=profile, inline=inline,
                   dirty_regs=dirty_regs, policy=policy,
                   cse_max_ops=cse_max_ops, settle_words=settle_words,
                   profile_phases=profile_phases, profile_nodes=profile_nodes,
                   ablate_groups=ablate_groups, gate_nodes=gate_nodes)
    emitter = _Emitter(model)
    emitter.generate(out_dir)
    return model


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--eir", required=True)
    p.add_argument("--groups", default="auto")
    p.add_argument("--cap", type=int, default=35)
    p.add_argument("--out", required=True)
    p.add_argument("--profile", action="store_true")
    p.add_argument("--policy", default="cost")
    p.add_argument("--no-inline", action="store_true")
    p.add_argument("--dirty-regs", action="store_true")
    p.add_argument("--cse-max-ops", type=int, default=0)
    p.add_argument("--settle-chunk", type=int, default=_WORDS_PER_FUNC)
    p.add_argument("--profile-phases", action="store_true")
    p.add_argument("--profile-nodes", action="store_true")
    p.add_argument("--ablate-groups", default="",
                   help="measurement only: comma-separated group ids to omit")
    p.add_argument("--gate-nodes", action="store_true",
                   help="measurement only: evaluate only conservatively "
                        "dirty nodes (P2 prototype)")
    args = p.parse_args(argv)
    ablate = [int(x) for x in args.ablate_groups.split(",") if x.strip()]
    model = generate(args.eir, args.out, groups_path=args.groups,
                     cap=args.cap, profile=args.profile,
                     inline=not args.no_inline, dirty_regs=args.dirty_regs,
                     policy=args.policy, cse_max_ops=args.cse_max_ops,
                     settle_words=args.settle_chunk,
                     profile_phases=args.profile_phases,
                     profile_nodes=args.profile_nodes,
                     ablate_groups=ablate, gate_nodes=args.gate_nodes)
    print(json.dumps(model.stats, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
