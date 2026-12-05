#!/usr/bin/env python3
"""G1 graph extractor: Verilator --json-only netlist -> gsim-sv-ir JSON.

Reads one or more .tree.json files (optionally with a .tree.meta.json beside
them) and emits the frozen IR from docs/IR.md.  A --verilator-json mode runs
the verilator_bin frontend first.
"""

import argparse
import json
import os
import re
import resource
import subprocess
import sys
import time

FORMAT = "gsim-sv-ir"
VERSION = 1

COMPARE_OPS = {
    "EQ": ("eq", False), "NEQ": ("ne", False),
    "LT": ("lt", False), "LTS": ("lt", True),
    "LTE": ("le", False), "LTES": ("le", True),
    "GT": ("gt", False), "GTS": ("gt", True),
    "GTE": ("ge", False), "GTES": ("ge", True),
}


class ExtractionError(Exception):
    pass


def parse_const(name):
    """Return (value, signed, has_unknown) for a Verilator CONST name."""
    s = name
    neg = False
    if s.startswith("-"):
        neg = True
        s = s[1:]
    m = re.match(r"^(\d+)?'([sS]?)([bodh])(.*)$", s)
    if m:
        width = int(m.group(1)) if m.group(1) else None
        sflag, base, digits = m.group(2), m.group(3), m.group(4)
    else:
        m2 = re.match(r"^'([sS]?)([bodh])(.*)$", s)
        if m2:
            width = None
            sflag, base, digits = m2.groups()
        else:
            m3 = re.match(r"^'([01xzXZ])(.*)$", s)
            if m3:
                return (0, False, m3.group(1).lower() in "xz")
            raise ExtractionError("unparseable constant: %r" % name)
    signed = bool(sflag)
    base = base.lower()
    has_unknown = False
    value = 0
    if base == "b":
        for ch in digits:
            if ch in "xXzZ?":
                has_unknown = True
                value = (value << 1) | 0
            elif ch in "01":
                value = (value << 1) | int(ch)
    elif base == "o":
        for ch in digits:
            if ch in "xXzZ?":
                has_unknown = True
                value = (value << 3) | 0
            elif ch in "01234567":
                value = (value << 3) | int(ch, 8)
    elif base == "d":
        for ch in digits:
            if ch in "xXzZ?":
                has_unknown = True
                value = value * 10
            elif ch in "0123456789":
                value = value * 10 + int(ch)
    elif base == "h":
        for ch in digits:
            if ch in "xXzZ?":
                has_unknown = True
                value = (value << 4) | 0
            elif ch in "0123456789abcdefABCDEF":
                value = (value << 4) | int(ch, 16)
    else:
        raise ExtractionError("bad base in %r" % name)
    if neg:
        if width is None:
            width = 32
        value = (-value) & ((1 << width) - 1)
    return value, signed, has_unknown


class TypeTable:
    def __init__(self, netlist):
        self.by_addr = {}
        misc = netlist.get("miscsp") or []
        for entry in misc:
            if entry.get("type") == "TYPETABLE":
                for t in entry.get("typesp") or []:
                    self.by_addr[t.get("addr")] = t

    def resolve(self, addr):
        if addr is None or addr not in self.by_addr:
            return {"width": 1, "signed": False, "mem": 0}
        t = self.by_addr[addr]
        ty = t.get("type")
        if ty == "UNPACKARRAYDTYPE":
            depth = 1
            rng = t.get("rangep") or t.get("declRangep")
            if rng:
                depth = self._range_size(rng[0])
            sub = self.resolve(t.get("refDTypep"))
            return {"width": sub["width"], "signed": sub["signed"],
                    "mem": depth, "elem": sub}
        if ty == "PACKARRAYDTYPE":
            sub = self.resolve(t.get("refDTypep"))
            width = sub["width"]
            rng = t.get("rangep")
            if rng:
                width = self._range_size(rng[0]) * width
            return {"width": width, "signed": sub["signed"], "mem": 0}
        rng = t.get("range")
        width = self._range_size_str(rng) if rng is not None else 1
        return {"width": width, "signed": "signed" in t, "mem": 0}

    @staticmethod
    def _range_size(rng):
        left = rng.get("leftp") or []
        right = rng.get("rightp") or []
        hi = lo = 0
        if left and left[0].get("type") == "CONST":
            hi, _, _ = parse_const(left[0]["name"])
        if right and right[0].get("type") == "CONST":
            lo, _, _ = parse_const(right[0]["name"])
        return abs(hi - lo) + 1

    @staticmethod
    def _range_size_str(rng):
        m = re.match(r"^\s*\[?\s*(-?\d+)\s*:\s*(-?\d+)\s*\]?\s*$", rng)
        if m:
            return abs(int(m.group(1)) - int(m.group(2))) + 1
        return 1


class UnionFind:
    def __init__(self):
        self.parent = {}

    def add(self, x):
        if x not in self.parent:
            self.parent[x] = x

    def find(self, x):
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


class Signal:
    __slots__ = ("name", "width", "signed", "var_type", "direction",
                 "is_top", "is_mem", "depth", "written_dly")

    def __init__(self, name, node, typ):
        self.name = name
        self.var_type = node.get("varType")
        self.direction = node.get("direction")
        self.is_top = bool(node.get("isPrimaryIO"))
        self.is_mem = typ.get("mem", 0) > 0
        self.depth = typ.get("mem", 0)
        self.width = typ["width"]
        self.signed = typ["signed"]
        self.written_dly = False


class Netlist:
    def __init__(self, tree_path, meta_path=None, top=None, clock="clock",
                 reset="reset"):
        self.top = top
        self.clock = clock
        self.reset = reset
        self.files = {}
        with open(tree_path, "r", encoding="utf-8") as f:
            self.netlist = json.load(f)
        if meta_path and os.path.exists(meta_path):
            with open(meta_path, "r", encoding="utf-8") as f:
                meta = json.load(f)
            for fid, info in (meta.get("files") or {}).items():
                self.files[fid] = info.get("filename") or info.get("realpath")
        self.types = TypeTable(self.netlist)
        self.mods = {}
        for m in self.netlist.get("modulesp") or []:
            self.mods[m["name"]] = m
        if self.top is None:
            self.top = self.netlist["modulesp"][0]["name"]

    def loc(self, locstr):
        if not locstr or "," not in locstr:
            return None
        fid, rest = locstr.split(",", 1)
        line = rest.split(":", 1)[0]
        fname = self.files.get(fid)
        if fname is None:
            return None
        return "%s:%s" % (os.path.basename(fname), line)

    def dtype(self, node):
        return self.types.resolve(node.get("dtypep"))


class Elaborator:
    def __init__(self, netlist):
        self.nl = netlist
        self.signals = []
        self.sig_index = {}
        self.uf = UnionFind()
        self.statements = []
        self.pin_drivers = []
        self.var_instances = {}
        self.fwrite = None
        self.is_verif = set()

    @staticmethod
    def _verif(name):
        return ("Verification" in name) or ("Assert" in name)

    def elaborate(self):
        for name in self.nl.mods:
            if self._verif(name):
                self.is_verif.add(name)
        self._module(self.nl.mods[self.nl.top], "")
        return self

    def _new_signal(self, path, var_node):
        name = var_node.get("name")
        if name.startswith("_RANDOM"):
            return None
        typ = self.nl.dtype(var_node)
        flat = (path + "." + name) if path else name
        if flat in self.sig_index:
            return self.sig_index[flat]
        idx = len(self.signals)
        self.signals.append(Signal(flat, var_node, typ))
        self.sig_index[flat] = idx
        self.uf.add(idx)
        return idx

    def _module(self, mod, path):
        sigmap = {}
        for stmt in mod.get("stmtsp") or []:
            if stmt.get("type") == "VAR":
                idx = self._new_signal(path, stmt)
                if idx is not None:
                    sigmap[stmt.get("addr")] = idx
                    self.var_instances.setdefault(stmt.get("addr"), []) \
                        .append(idx)
        for stmt in mod.get("stmtsp") or []:
            t = stmt.get("type")
            if t == "ALWAYS":
                self._scan_fwrite(stmt, sigmap)
                if mod["name"] not in self.is_verif:
                    self.statements.append((sigmap, stmt))
            elif t == "CELL":
                child = self.nl.mods.get(stmt.get("modName"))
                if child is None:
                    raise ExtractionError("unknown module %s"
                                          % stmt.get("modName"))
                cpath = (path + "." + stmt["name"]) if path else stmt["name"]
                csigmap = self._module(child, cpath)
                for pin in stmt.get("pinsp") or []:
                    self._connect(sigmap, csigmap, pin)
            elif t == "INITIAL":
                pass
        return sigmap

    def _connect(self, sigmap, csigmap, pin):
        child_idx = csigmap.get(pin.get("modVarp"))
        if child_idx is None:
            return
        ex = pin.get("exprp")
        if not isinstance(ex, list) or not ex:
            return
        expr = ex[0]
        if expr.get("type") == "VARREF":
            parent_idx = sigmap.get(expr.get("varp"))
            if parent_idx is not None:
                self.uf.union(child_idx, parent_idx)
        else:
            self.pin_drivers.append((child_idx, expr, sigmap))

    def _scan_fwrite(self, node, sigmap, found=None):
        if found is None:
            found = []
            self._scan_fwrite(node, sigmap, found)
            if found:
                self.fwrite = found[0]
            return
        if isinstance(node, dict):
            if node.get("type") == "DISPLAY" and "filep" in node:
                found.append((node, sigmap))
            for k, v in node.items():
                if k in ("dtypep", "varp", "modp", "modVarp", "typep",
                         "refDTypep", "childDTypep"):
                    continue
                self._scan_fwrite(v, sigmap, found)
        elif isinstance(node, list):
            for x in node:
                self._scan_fwrite(x, sigmap, found)


class IRBuilder:
    def __init__(self, elaborator):
        self.el = elaborator
        self.nl = elaborator.nl
        self.ops = []
        self.var_ops = {}
        self.driver_ops = {}
        self.reg_next_ops = {}
        self.const_cache = {}
        self.unsupported = []
        self._comb_cache = {}
        self._ff_cache = {}
        self._canonical = None
        self._var_ids = None
        self._var_order = None

    def canonical(self):
        if self._canonical is not None:
            return self._var_ids
        groups = {}
        for i in range(len(self.el.signals)):
            r = self.el.uf.find(i)
            groups.setdefault(r, []).append(i)
        var_order = []
        for r, members in groups.items():
            cname = min(self.el.signals[m].name for m in members)
            var_order.append((cname, r, members))
        var_order.sort(key=lambda x: x[0])
        var_ids = {}
        for var_id, (_, r, members) in enumerate(var_order):
            for m in members:
                var_ids[m] = var_id
        self._var_ids = var_ids
        self._var_order = var_order
        self._canonical = True
        return var_ids

    def var_id(self, sig_idx):
        return self._var_ids[sig_idx]

    def signal_kind(self, sig_idx):
        s = self.el.signals[sig_idx]
        if s.is_mem:
            return "mem"
        if s.var_type == "VAR" or s.written_dly:
            return "reg"
        if s.is_top and s.direction == "INPUT":
            return "input"
        if s.is_top and s.direction == "OUTPUT":
            return "output"
        return "wire"

    def add_op(self, op, width, signed, args, **extra):
        d = {"op": op, "width": width, "signed": signed, "args": list(args)}
        d.update(extra)
        self.ops.append(d)
        return len(self.ops) - 1

    def const_op(self, value, width, signed):
        key = (value, width, signed)
        if key in self.const_cache:
            return self.const_cache[key]
        h = self.add_op("const", width, signed, [], value=str(value))
        self.const_cache[key] = h
        return h

    def var_op(self, sig_idx):
        if sig_idx in self.var_ops:
            return self.var_ops[sig_idx]
        s = self.el.signals[sig_idx]
        h = self.add_op("var", s.width, s.signed, [], var=self.var_id(sig_idx))
        self.var_ops[sig_idx] = h
        return h

    def unsupported_op(self, width, reason):
        self.unsupported.append(reason)
        return self.add_op("unsupported", width, False, [], reason=reason)

    def value_of(self, sig_idx):
        kind = self.signal_kind(sig_idx)
        if kind in ("input", "reg"):
            return self.var_op(sig_idx)
        if kind == "mem":
            return self.unsupported_op(self.el.signals[sig_idx].width,
                                       "direct read of memory signal")
        return self.build_driver(sig_idx)

    def build_driver(self, sig_idx):
        if sig_idx in self.driver_ops:
            return self.driver_ops[sig_idx]
        if sig_idx in self.assignw_map:
            rhs, sigmap = self.assignw_map[sig_idx]
            h = self.eval_expr(rhs, sigmap)
            self.driver_ops[sig_idx] = h
            return h
        if sig_idx in self.pin_map:
            expr, sigmap = self.pin_map[sig_idx]
            h = self.eval_expr(expr, sigmap)
            self.driver_ops[sig_idx] = h
            return h
        if sig_idx in self.comb_targets:
            bidx = self.comb_targets[sig_idx]
            env = self.comb_block_result(bidx)
            if sig_idx in env:
                self.driver_ops[sig_idx] = env[sig_idx]
                return env[sig_idx]
        s = self.el.signals[sig_idx]
        h = self.unsupported_op(s.width, "no driver for %s" % s.name)
        self.driver_ops[sig_idx] = h
        return h

    def build_reg_next(self, sig_idx):
        if sig_idx in self.reg_next_ops:
            return self.reg_next_ops[sig_idx]
        value = None
        bidx = self.dly_targets.get(sig_idx)
        if bidx is not None:
            env = self.ff_block_result(bidx)
            value = env.get(sig_idx)
        s = self.el.signals[sig_idx]
        if value is None:
            value = self.unsupported_op(s.width, "no next-state for %s"
                                        % s.name)
        h = self.add_op("reg_next", s.width, s.signed, [value],
                        reg=self.var_id(sig_idx))
        self.reg_next_ops[sig_idx] = h
        return h

    def comb_block_result(self, bidx):
        if bidx in self._comb_cache:
            return self._comb_cache[bidx]
        sigmap, always = self.blocks[bidx]
        env = {}
        self._process_block(always.get("stmtsp") or [], sigmap, "comb", env, [])
        self._comb_cache[bidx] = env
        return env

    def ff_block_result(self, bidx):
        if bidx in self._ff_cache:
            return self._ff_cache[bidx]
        sigmap, always = self.blocks[bidx]
        env = {}
        self._process_block(always.get("stmtsp") or [], sigmap, "ff", env, [])
        self._ff_cache[bidx] = env
        return env

    def eval_expr(self, node, sigmap):
        t = node.get("type")
        dtype = self.nl.dtype(node)
        width = dtype["width"]
        signed = dtype["signed"]
        loc = self.nl.loc(node.get("loc"))

        if t == "CONST":
            val, sgn, _ = parse_const(node.get("name"))
            return self.const_op(val, width, sgn)

        if t == "VARREF":
            sig_idx = sigmap.get(node.get("varp"))
            if sig_idx is None:
                return self.unsupported_op(width, "unresolved varref %s"
                                           % node.get("name"))
            return self.value_of(sig_idx)

        if t == "VARXREF":
            vidx = self._resolve_xref(node)
            if vidx is None:
                return self.unsupported_op(width, "unresolved varxref %s"
                                           % node.get("name"))
            return self.value_of(vidx)

        if t == "COND":
            c = self.eval_expr(node["condp"][0], sigmap)
            th = self.eval_expr(node["thenp"][0], sigmap)
            el = self.eval_expr(node["elsep"][0], sigmap)
            return self.add_op("mux", width, signed, [c, th, el], loc=loc)

        if t == "SEL":
            frm = self.eval_expr(node["fromp"][0], sigmap)
            lsb = self._const_int(node.get("lsbp"))
            return self.add_op("slice", width, signed, [frm], lsb=lsb, loc=loc)

        if t == "CONCAT":
            leaves = []
            self._collect_concat(node, sigmap, leaves)
            return self.add_op("concat", width, signed, leaves, loc=loc)

        if t == "REPLICATE":
            src = self.eval_expr(node["srcp"][0], sigmap)
            count = self._const_int(node.get("countp"))
            return self.add_op("replicate", width, signed, [src], count=count,
                               loc=loc)

        if t in ("EXTEND", "EXTENDS"):
            child = self.eval_expr(node["lhsp"][0], sigmap)
            op = "sext" if t == "EXTENDS" else "zext"
            return self.add_op(op, width, signed, [child], loc=loc)

        if t == "ARRAYSEL":
            frm = node["fromp"][0]
            mem_sig = sigmap.get(frm.get("varp"))
            addr = self.eval_expr(node["bitp"][0], sigmap)
            if mem_sig is None:
                return self.unsupported_op(width, "arraysel on non-memory")
            return self.add_op("mem_read", width, signed, [addr],
                               mem=self.var_id(mem_sig), loc=loc)

        if t in COMPARE_OPS:
            a = self.eval_expr(node["lhsp"][0], sigmap)
            b = self.eval_expr(node["rhsp"][0], sigmap)
            op, sgn = COMPARE_OPS[t]
            return self.add_op(op, 1, sgn, [a, b], loc=loc)

        binops = {"ADD": "add", "SUB": "sub", "MUL": "mul",
                  "DIV": "div", "DIVS": "div",
                  "MODDIV": "mod", "MODDIVS": "mod",
                  "AND": "and", "OR": "or", "XOR": "xor",
                  "SHIFTL": "shl", "SHIFTR": "shr", "SHIFTRS": "sar",
                  "LOGAND": "logand", "LOGOR": "logor"}
        if t in binops:
            a = self.eval_expr(node["lhsp"][0], sigmap)
            b = self.eval_expr(node["rhsp"][0], sigmap)
            op = binops[t]
            sgn = signed
            if t in ("DIVS", "MODDIVS", "SHIFTRS"):
                sgn = True
            return self.add_op(op, width, sgn, [a, b], loc=loc)

        unops = {"NOT": "not", "NEGATE": "neg", "LOGNOT": "lognot"}
        if t in unops:
            a = self.eval_expr(node["lhsp"][0], sigmap)
            return self.add_op(unops[t], width, signed, [a], loc=loc)

        redops = {"REDOR": "redor", "REDAND": "redand", "REDXOR": "redxor"}
        if t in redops:
            a = self.eval_expr(node["lhsp"][0], sigmap)
            return self.add_op(redops[t], 1, False, [a], loc=loc)

        if t in ("DISPLAY", "STOP", "SFORMATF", "TIME", "SCOPENAME"):
            return self.unsupported_op(width, "ignored construct %s" % t)

        return self.unsupported_op(width, "unknown expression %s" % t)

    def _collect_concat(self, node, sigmap, leaves):
        if node.get("type") == "CONCAT":
            self._collect_concat(node["lhsp"][0], sigmap, leaves)
            self._collect_concat(node["rhsp"][0], sigmap, leaves)
        else:
            leaves.append(self.eval_expr(node, sigmap))

    def _const_int(self, lst):
        if isinstance(lst, list) and lst and lst[0].get("type") == "CONST":
            val, _, _ = parse_const(lst[0]["name"])
            return val
        return 0

    def _resolve_xref(self, node):
        insts = self.el.var_instances.get(node.get("varp"))
        if not insts:
            return None
        if len(insts) == 1:
            return insts[0]
        dotted = node.get("dotted")
        if dotted:
            for i in insts:
                if self.el.signals[i].name.endswith(dotted):
                    return i
        return None

    def _process_block(self, stmts, sigmap, mode, env, guards):
        for stmt in stmts:
            self._process_stmt(stmt, sigmap, mode, env, guards)

    def _process_stmt(self, stmt, sigmap, mode, env, guards):
        t = stmt.get("type")
        if t == "BEGIN":
            self._process_block(stmt.get("stmtsp") or [], sigmap, mode, env,
                                guards)
        elif t == "IF":
            self._process_if(stmt, sigmap, mode, env, guards)
        elif t == "CASE":
            self._process_case(stmt, sigmap, mode, env, guards)
        elif t in ("ASSIGN", "ASSIGNDLY"):
            self._process_assign(stmt, sigmap, mode, env, guards)

    def _process_if(self, stmt, sigmap, mode, env, guards):
        cond = self.eval_expr(stmt["condp"][0], sigmap)
        then_env = {}
        else_env = {}
        guards.append(cond)
        self._process_block(stmt.get("thensp") or [], sigmap, mode,
                            then_env, guards)
        guards.pop()
        guards.append(self.add_op("not", 1, False, [cond]))
        self._process_block(stmt.get("elsesp") or [], sigmap, mode,
                            else_env, guards)
        guards.pop()
        for tg in set(then_env) | set(else_env):
            tv = then_env.get(tg)
            if tv is None:
                tv = env.get(tg, self._default_old(tg, sigmap, mode))
            ev = else_env.get(tg)
            if ev is None:
                ev = env.get(tg, self._default_old(tg, sigmap, mode))
            w = self.el.signals[tg].width
            env[tg] = self.add_op("mux", w, False, [cond, tv, ev])

    def _process_case(self, stmt, sigmap, mode, env, guards):
        case_expr = self.eval_expr(stmt["exprp"][0], sigmap)
        case_type = stmt.get("caseType") or "CASE"
        item_envs = []
        default_env = None
        for item in stmt.get("itemsp") or []:
            condsp = item.get("condsp") or []
            e = {}
            if condsp:
                match = self._case_match(case_expr, condsp, case_type, sigmap)
                guards.append(match)
                self._process_block(item.get("stmtsp") or [], sigmap, mode, e,
                                    guards)
                guards.pop()
                item_envs.append((match, e))
            else:
                guards.append(self.const_op(1, 1, False))
                self._process_block(item.get("stmtsp") or [], sigmap, mode, e,
                                    guards)
                guards.pop()
                default_env = e
        targets = set()
        for _, e in item_envs:
            targets |= set(e)
        if default_env is not None:
            targets |= set(default_env)
        for tg in targets:
            base = None
            if default_env is not None:
                base = default_env.get(tg)
            if base is None:
                base = env.get(tg, self._default_old(tg, sigmap, mode))
            result = base
            for match, e in item_envs:
                if tg in e:
                    w = self.el.signals[tg].width
                    result = self.add_op("mux", w, False, [match, e[tg], result])
            env[tg] = result

    def _case_match(self, case_expr, condsp, case_type, sigmap):
        cond_node = condsp[0]
        w = self.nl.dtype(cond_node)["width"]
        if cond_node.get("type") == "CONST":
            val, sgn, unknown = parse_const(cond_node["name"])
            if case_type in ("CASEZ", "CASEX") and unknown:
                keep = self._keep_mask(cond_node["name"])
                masked_val = self.const_op(val & keep, w, False)
                masked_expr = self.add_op("and", w, False,
                                          [case_expr, self.const_op(keep, w,
                                                                    False)])
                return self.add_op("eq", 1, False, [masked_expr, masked_val])
            return self.add_op("eq", 1, False,
                               [case_expr, self.const_op(val, w, sgn)])
        other = self.eval_expr(cond_node, sigmap)
        return self.add_op("eq", 1, False, [case_expr, other])

    def _keep_mask(self, name):
        s = name
        if s.startswith("-"):
            s = s[1:]
        m = re.match(r"^(\d+)?'[sS]?([bodh])(.*)$", s)
        if not m:
            return (1 << 32) - 1
        base = m.group(2).lower()
        digits = m.group(3)
        mask = 0
        if base == "b":
            for ch in digits:
                mask <<= 1
                if ch not in "xXzZ?":
                    mask |= 1
        elif base == "o":
            for ch in digits:
                mask <<= 3
                if ch not in "xXzZ?":
                    mask |= 7
        elif base == "d":
            for ch in digits:
                mask = mask * 10
                if ch not in "xXzZ?":
                    mask += 9
        elif base == "h":
            for ch in digits:
                mask <<= 4
                if ch not in "xXzZ?":
                    mask |= 15
        return mask

    def _process_assign(self, stmt, sigmap, mode, env, guards):
        lhsp = stmt.get("lhsp")
        rhsp = stmt.get("rhsp")
        if not isinstance(lhsp, list) or not lhsp:
            return
        if not isinstance(rhsp, list) or not rhsp:
            return
        lval = lhsp[0]
        if lval.get("type") == "ARRAYSEL":
            mem_sig = sigmap.get(lval["fromp"][0].get("varp"))
            if mem_sig is None:
                return
            addr = self.eval_expr(lval["bitp"][0], sigmap)
            data = self.eval_expr(rhsp[0], sigmap)
            enable = self._conj_guards(guards)
            self.add_op("mem_write", self.el.signals[mem_sig].width, False,
                        [addr, data, enable], mem=self.var_id(mem_sig))
            return
        if lval.get("type") == "VARREF":
            tg = sigmap.get(lval.get("varp"))
            if tg is None:
                return
            env[tg] = self.eval_expr(rhsp[0], sigmap)
            return
        self._process_partial_lvalue(lval, rhsp[0], sigmap, mode, env)

    def _process_partial_lvalue(self, lval, rhs, sigmap, mode, env):
        t = lval.get("type")
        if t == "SEL":
            tg = sigmap.get(lval["fromp"][0].get("varp"))
            if tg is None:
                return
            lsb = self._const_int(lval.get("lsbp"))
            wsel = self.nl.dtype(lval)["width"]
            old = env.get(tg)
            if old is None:
                old = self._default_old(tg, sigmap, mode)
            val = self.eval_expr(rhs, sigmap)
            tw = self.el.signals[tg].width
            hi = lsb + wsel
            parts = [self.add_op("slice", tw - hi, False, [old], lsb=hi)]
            parts.append(val)
            if lsb > 0:
                parts.append(self.add_op("slice", lsb, False, [old], lsb=0))
            env[tg] = self.add_op("concat", tw, False, parts)
            return
        if t == "CONCAT":
            self._concat_lvalue(lval, rhs, sigmap, mode, env)
            return
        self.unsupported.append("partial lvalue %s" % t)

    def _concat_lvalue(self, lval, rhs, sigmap, mode, env):
        pieces = []
        self._collect_lvalue(lval, pieces)
        val = self.eval_expr(rhs, sigmap)
        total = 0
        for lv in pieces:
            total += self.nl.dtype(lv)["width"]
        offset = total
        for lv in pieces:
            w = self.nl.dtype(lv)["width"]
            offset -= w
            sub = self.add_op("slice", w, False, [val], lsb=offset) \
                if total != w else val
            if lv.get("type") == "VARREF":
                tg = sigmap.get(lv.get("varp"))
                if tg is not None:
                    env[tg] = sub
            elif lv.get("type") == "SEL":
                tg = sigmap.get(lv["fromp"][0].get("varp"))
                if tg is None:
                    continue
                lsb = self._const_int(lv.get("lsbp"))
                wsel = self.nl.dtype(lv)["width"]
                old = env.get(tg, self._default_old(tg, sigmap, mode))
                tw = self.el.signals[tg].width
                hi = lsb + wsel
                parts = [self.add_op("slice", tw - hi, False, [old], lsb=hi)]
                parts.append(sub)
                if lsb > 0:
                    parts.append(self.add_op("slice", lsb, False, [old], lsb=0))
                env[tg] = self.add_op("concat", tw, False, parts)

    def _collect_lvalue(self, lval, pieces):
        if lval.get("type") == "CONCAT":
            self._collect_lvalue(lval["lhsp"][0], pieces)
            self._collect_lvalue(lval["rhsp"][0], pieces)
        else:
            pieces.append(lval)

    def _conj_guards(self, guards):
        if not guards:
            return self.const_op(1, 1, False)
        result = guards[0]
        for g in guards[1:]:
            result = self.add_op("and", 1, False, [result, g])
        return result

    def _default_old(self, tg, sigmap, mode):
        s = self.el.signals[tg]
        if self.signal_kind(tg) == "reg":
            return self.var_op(tg)
        return self.const_op(0, s.width, s.signed)

    # ------------------------------------------------------------------
    def build(self):
        self.canonical()
        assignw_map = {}
        pin_map = {}
        self.blocks = []
        self.comb_targets = {}
        self.dly_targets = {}

        for sigmap, always in self.el.statements:
            kw = always.get("keyword")
            if kw == "cont_assign":
                for st in always.get("stmtsp") or []:
                    if st.get("type") != "ASSIGNW":
                        continue
                    lhsp = st.get("lhsp")
                    rhsp = st.get("rhsp")
                    if isinstance(lhsp, list) and lhsp and \
                            lhsp[0].get("type") == "VARREF" and \
                            isinstance(rhsp, list) and rhsp:
                        tg = sigmap.get(lhsp[0].get("varp"))
                        if tg is not None:
                            assignw_map[tg] = (rhsp[0], sigmap)
            else:
                bidx = len(self.blocks)
                self.blocks.append((sigmap, always))
                if kw == "always_comb":
                    for tg in self._block_targets(always, sigmap, "ASSIGN"):
                        self.comb_targets.setdefault(tg, bidx)
                else:
                    for tg in self._block_targets(always, sigmap, "ASSIGNDLY"):
                        self.dly_targets.setdefault(tg, bidx)
                    self._mark_dly(always, sigmap)

        for child_idx, expr, sigmap in self.el.pin_drivers:
            pin_map[child_idx] = (expr, sigmap)

        self.assignw_map = assignw_map
        self.pin_map = pin_map

        for i in range(len(self.el.signals)):
            if self.signal_kind(i) in ("wire", "output"):
                self.build_driver(i)
        for i in range(len(self.el.signals)):
            if self.signal_kind(i) == "reg":
                self.build_reg_next(i)
        self.build_fwrite()

        ordered = self.topo_sort()
        return self.emit(ordered)

    def _mark_dly(self, node, sigmap):
        if isinstance(node, dict):
            if node.get("type") == "ASSIGNDLY":
                lhsp = node.get("lhsp")
                if isinstance(lhsp, list) and lhsp and \
                        lhsp[0].get("type") == "VARREF":
                    tg = sigmap.get(lhsp[0].get("varp"))
                    if tg is not None:
                        self.el.signals[tg].written_dly = True
            for k, v in node.items():
                if k in ("dtypep", "varp", "modp", "modVarp", "typep",
                         "refDTypep", "childDTypep"):
                    continue
                self._mark_dly(v, sigmap)
        elif isinstance(node, list):
            for x in node:
                self._mark_dly(x, sigmap)

    def _block_targets(self, always, sigmap, stmt_type):
        targets = set()

        def rec(node):
            if isinstance(node, dict):
                if node.get("type") == stmt_type:
                    lhsp = node.get("lhsp")
                    if isinstance(lhsp, list) and lhsp:
                        lv = lhsp[0]
                        if lv.get("type") == "VARREF":
                            tg = sigmap.get(lv.get("varp"))
                            if tg is not None:
                                targets.add(tg)
                        elif lv.get("type") == "SEL":
                            tg = sigmap.get(lv["fromp"][0].get("varp"))
                            if tg is not None:
                                targets.add(tg)
                for k, v in node.items():
                    if k in ("dtypep", "varp", "modp", "modVarp", "typep",
                             "refDTypep", "childDTypep"):
                        continue
                    rec(v)
            elif isinstance(node, list):
                for x in node:
                    rec(x)
        rec(always)
        return targets

    def build_fwrite(self):
        if self.el.fwrite is None:
            return
        node, sigmap = self.el.fwrite
        filep = node.get("filep")
        fd = 2
        if isinstance(filep, list) and filep and filep[0].get("type") == "CONST":
            val, _, _ = parse_const(filep[0]["name"])
            if val == 0x80000002:
                fd = 2
            else:
                fd = val
        fmt = "%c"
        fmt_args = []
        fmtp = node.get("fmtp")
        if isinstance(fmtp, list) and fmtp and fmtp[0].get("type") == "SFORMATF":
            sfmt = fmtp[0]
            if sfmt.get("name"):
                fmt = sfmt["name"]
            for e in sfmt.get("exprsp") or []:
                fmt_args.append(self.eval_expr(e, sigmap))
        self.add_op("fwrite", 1, False, [], fd=fd, format=fmt,
                    fmt_args=fmt_args)

    def topo_sort(self):
        n = len(self.ops)
        visited = [False] * n
        temp = [False] * n
        result = []

        def dfs(i):
            if visited[i]:
                return
            if temp[i]:
                return
            temp[i] = True
            for a in self.ops[i].get("args") or []:
                if 0 <= a < n:
                    dfs(a)
            temp[i] = False
            visited[i] = True
            result.append(i)

        for i in range(n):
            dfs(i)
        return result

    def emit(self, ordered):
        new_id = [0] * len(self.ops)
        for pos, old in enumerate(ordered):
            new_id[old] = pos
        new_ops = []
        for old in ordered:
            op = dict(self.ops[old])
            op["id"] = new_id[old]
            op["args"] = [new_id[a] for a in op.get("args") or []]
            if "fmt_args" in op:
                op["fmt_args"] = [new_id[a] for a in op["fmt_args"]]
            new_ops.append(op)

        vars_list = []
        for var_id, (cname, r, members) in enumerate(self._var_order):
            s = self.el.signals[members[0]]
            kind = self.signal_kind(members[0])
            v = {"id": var_id, "name": s.name, "width": s.width,
                 "signed": s.signed, "kind": kind}
            if s.is_top:
                v["top"] = True
                v["direction"] = s.direction.lower()
            else:
                v["top"] = False
            if kind == "reg":
                v["init"] = "0"
            if kind == "mem":
                v["array"] = {"depth": s.depth}
            vars_list.append(v)

        drivers = []
        for var_id, (cname, r, members) in enumerate(self._var_order):
            rep = members[0]
            if self.signal_kind(rep) in ("wire", "output"):
                h = self.driver_ops.get(rep)
                if h is not None:
                    drivers.append({"var": var_id, "op": new_id[h]})
        drivers.sort(key=lambda d: d["var"])

        outputs = [var_id for var_id, (c, r, m) in enumerate(self._var_order)
                   if self.el.signals[m[0]].is_top]

        n_regs = sum(1 for v in vars_list if v["kind"] == "reg")
        n_mems = sum(1 for v in vars_list if v["kind"] == "mem")
        max_width = max((v["width"] for v in vars_list), default=0)
        op_hist = {}
        for o in new_ops:
            op_hist[o["op"]] = op_hist.get(o["op"], 0) + 1

        return {
            "format": FORMAT, "version": VERSION,
            "design": self.nl.top, "clock": self.nl.clock,
            "reset": self.nl.reset, "reset_active_high": True,
            "vars": vars_list, "ops": new_ops, "drivers": drivers,
            "outputs": outputs,
            "stats": {"n_vars": len(vars_list), "n_ops": len(new_ops),
                      "n_regs": n_regs, "n_mems": n_mems,
                      "max_width": max_width, "op_hist": op_hist,
                      "unsupported": sorted(set(self.unsupported))},
        }


def run_verilator(sv_files, top, out_dir):
    bin_dir = os.environ.get("VERILATOR_ROOT", "/home/abc/verilator")
    verilator = os.path.join(bin_dir, "bin", "verilator_bin")
    if not os.path.exists(verilator):
        raise ExtractionError("verilator_bin not found at %s" % verilator)
    os.makedirs(out_dir, exist_ok=True)
    cmd = [verilator, "--json-only", "--no-timing", "-Wno-fatal",
           "--top-module", top] + list(sv_files) + ["--Mdir", out_dir]
    env = dict(os.environ)
    env["VERILATOR_ROOT"] = bin_dir
    subprocess.run(cmd, check=True, env=env,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return os.path.join(out_dir, "V%s.tree.json" % top)


def extract(tree_path, meta_path=None, top=None, clock="clock", reset="reset"):
    t0 = time.time()
    nl = Netlist(tree_path, meta_path, top=top, clock=clock, reset=reset)
    el = Elaborator(nl).elaborate()
    result = IRBuilder(el).build()
    wall = time.time() - t0
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    return result, wall, rss


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("inputs", nargs="*")
    ap.add_argument("--verilator-json", action="store_true")
    ap.add_argument("--top", default=None)
    ap.add_argument("--clock", default="clock")
    ap.add_argument("--reset", default="reset")
    ap.add_argument("--out", default=None)
    ap.add_argument("--stats-out", default=None)
    ap.add_argument("--outdir", default=None)
    args = ap.parse_args(argv)

    if args.verilator_json:
        outdir = args.outdir or os.path.join(os.getcwd(), "obj")
        tree = run_verilator(args.inputs, args.top, outdir)
        inputs = [tree]
    else:
        inputs = args.inputs
    if not inputs:
        ap.error("no input files")

    result = None
    for path in inputs:
        meta = path[:-len(".tree.json")] + ".tree.meta.json"
        res, wall, rss = extract(path, meta if os.path.exists(meta) else None,
                                 top=args.top, clock=args.clock,
                                 reset=args.reset)
        if result is None:
            result = res
        else:
            raise ExtractionError("multiple inputs not supported yet")
        sys.stderr.write("extracted %s: %d vars, %d ops in %.2fs (%.1f MB)\n"
                         % (path, res["stats"]["n_vars"],
                            res["stats"]["n_ops"], wall, rss))

    out = args.out or "design.ir.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, separators=(",", ":"))
    stats_out = args.stats_out or (out[:-len(".ir.json")] + ".stats.json")
    with open(stats_out, "w", encoding="utf-8") as f:
        json.dump(result["stats"], f, indent=2, sort_keys=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
