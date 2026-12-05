"""C++ codegen for the GSIM-style SV backend (G2).

Emits model.h / model.cpp implementing the GsimModel ABI with 8-bit coarse
activity words and the three-phase step() (pre-edge settle, commit, post-edge
settle). Supports widths <= 64; wider ops / vars make the constructor abort
with a clear reason.
"""

import json
import os

from . import ir as ir_mod
from . import group as group_mod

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

_ACTIVE_WIDTH = 8


def sanitize(name, used):
    out = []
    for c in name:
        if c.isalnum() or c == "_":
            out.append(c)
        else:
            out.append("_")
    s = "".join(out)
    if not s:
        s = "v"
    if s[0].isdigit():
        s = "_" + s
    if s in _CXX_KEYWORDS:
        s = "v_" + s
    base = s
    i = 1
    while s in used:
        s = "%s_%d" % (base, i)
        i += 1
    used.add(s)
    return s


def cxx_string(s):
    out = []
    for ch in s:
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


def _mask_lit(w):
    return (1 << w) - 1


class _Model:
    def __init__(self, ir, cap, profile):
        self.ir = ir
        self.cap = cap
        self.profile = profile
        self.unsupported_reasons = []

        self._collect_unsupported()

        self.data_op_ids = [
            o.id for o in ir.ops if not o.is_const and o.op != "unsupported"]
        self.op_set = set(self.data_op_ids)

        part = group_mod.partition(ir, cap=cap)
        self.groups = part.groups
        self.group_of = part.group_of
        self.stats = part.stats
        self.n_groups = len(self.groups)
        self.n_words = max(1, (self.n_groups + _ACTIVE_WIDTH - 1) // _ACTIVE_WIDTH)

        self._build_successors()
        self._build_fields()
        self._build_regs()
        self._build_mems()
        self._build_ports()
        self._build_side_effects()
        self._build_activation()

    def _collect_unsupported(self):
        for o in self.ir.ops:
            if o.op == "unsupported":
                self.unsupported_reasons.append(
                    "op %d unsupported: %s" % (o.id, o.reason or "no reason"))
            elif o.width > 64:
                self.unsupported_reasons.append(
                    "op %d (%s) width %d > 64" % (o.id, o.op, o.width))
        for v in self.ir.vars:
            if v.width > 64:
                self.unsupported_reasons.append(
                    "var %d (%s) width %d > 64" % (v.id, v.name, v.width))

    def _build_successors(self):
        succ = {oid: [] for oid in self.data_op_ids}
        for o in self.ir.ops:
            if o.is_const or o.op == "unsupported":
                continue
            for aid in list(o.args) + list(o.fmt_args):
                if aid in self.op_set:
                    succ[aid].append(o.id)
        self.succ = succ

    def _build_fields(self):
        self.top_output_driver = set()
        for vid in self.ir.outputs:
            v = self.ir.var(vid)
            if v.kind == "output":
                drv = self.ir.drivers.get(vid)
                if drv is not None:
                    self.top_output_driver.add(drv)

        self.field = {}
        for oid in self.data_op_ids:
            ext = any(self.group_of[s] != self.group_of[oid] for s in self.succ[oid])
            self.field[oid] = ext or (oid in self.top_output_driver)

        self.field_idx = {}
        idx = 0
        for oid in self.data_op_ids:
            if self.field[oid]:
                self.field_idx[oid] = idx
                idx += 1
        self.n_fields = idx

    def _build_regs(self):
        reg_ops = sorted((o.id, o.reg) for o in self.ir.ops if o.op == "reg_next")
        self.reg_ops = reg_ops
        self.reg_idx = {reg: i for i, (_opid, reg) in enumerate(reg_ops)}
        self.n_regs = len(reg_ops)

    def _build_mems(self):
        self.mem_vars = [v for v in self.ir.vars if v.kind == "mem"]
        self.mem_idx = {v.id: i for i, v in enumerate(self.mem_vars)}
        self.n_mems = len(self.mem_vars)
        self.mem_write_ops = sorted(o.id for o in self.ir.ops if o.op == "mem_write")
        self.mem_write_idx = {oid: i for i, oid in enumerate(self.mem_write_ops)}
        self.n_mem_writes = len(self.mem_write_ops)

    def _build_ports(self):
        self.top_inputs = []
        self.top_outputs_comb = []
        self.top_outputs_reg = []
        for vid in self.ir.outputs:
            v = self.ir.var(vid)
            if v.kind == "input":
                self.top_inputs.append(v)
            elif v.kind == "output":
                self.top_outputs_comb.append(v)
            elif v.kind == "reg":
                self.top_outputs_reg.append(v)

        used = set()
        self.input_cname = {}
        for v in self.top_inputs:
            self.input_cname[v.id] = sanitize(v.name, used)
        self.mem_cname = {}
        for v in self.mem_vars:
            self.mem_cname[v.id] = sanitize(v.name, used)
        self.port_cname = {}
        for v in self.top_inputs:
            self.port_cname[v.id] = self.input_cname[v.id]
        for v in self.top_outputs_comb:
            self.port_cname[v.id] = sanitize(v.name, used)
        for v in self.top_outputs_reg:
            self.port_cname[v.id] = sanitize(v.name, used)

        self.ports = []
        for vid in self.ir.outputs:
            v = self.ir.var(vid)
            if v.kind == "input":
                self.ports.append((v, "input"))
            elif v.kind == "output":
                self.ports.append((v, "output"))
            elif v.kind == "reg":
                self.ports.append((v, "reg"))

    def _build_side_effects(self):
        self.side_effect_ops = sorted(
            o.id for o in self.ir.ops if o.op in ("fwrite", "display"))
        self.side_effect_idx = {oid: i for i, oid in enumerate(self.side_effect_ops)}
        self.n_side_effects = len(self.side_effect_ops)

    def _build_activation(self):
        self.input_reader_groups = {}
        self.reg_reader_groups = {}
        self.mem_reader_groups = {}
        for o in self.ir.ops:
            if o.op == "var":
                v = self.ir.var(o.var)
                gid = self.group_of[o.id]
                if v.kind == "input":
                    self.input_reader_groups.setdefault(v.id, set()).add(gid)
                elif v.kind == "reg":
                    self.reg_reader_groups.setdefault(v.id, set()).add(gid)
            elif o.op == "mem_read":
                self.mem_reader_groups.setdefault(o.mem, set()).add(self.group_of[o.id])

        self.ext_succ_groups = {}
        for oid in self.data_op_ids:
            if not self.field[oid]:
                continue
            gs = set()
            for s in self.succ[oid]:
                sg = self.group_of[s]
                if sg != self.group_of[oid]:
                    gs.add(sg)
            self.ext_succ_groups[oid] = sorted(gs)


# ---------------------------------------------------------------------------
# Expression emission
# ---------------------------------------------------------------------------

def _wrap(expr, w):
    if w >= 64:
        return "(%s)" % expr
    return "((%s) & 0x%XULL)" % (expr, _mask_lit(w))


def _concat_expr(refs, widths, w):
    total = sum(widths)
    if len(refs) == 1:
        return _wrap(refs[0], w)
    terms = []
    offset = total
    for ref, aw in zip(refs, widths):
        offset -= aw
        if offset == 0:
            terms.append("(%s)" % ref)
        else:
            terms.append("((%s) << %d)" % (ref, offset))
    return _wrap(" | ".join(terms), w)


def _compute_expr(op, ir, read):
    w = op.width
    name = op.op
    a = lambda i: read(op.args[i])
    if name == "not":
        return _wrap("(~(%s))" % a(0), w)
    if name == "neg":
        return _wrap("(0ULL - (%s))" % a(0), w)
    if name == "and":
        return _wrap("((%s) & (%s))" % (a(0), a(1)), w)
    if name == "or":
        return _wrap("((%s) | (%s))" % (a(0), a(1)), w)
    if name == "xor":
        return _wrap("((%s) ^ (%s))" % (a(0), a(1)), w)
    if name == "add":
        return _wrap("((%s) + (%s))" % (a(0), a(1)), w)
    if name == "sub":
        return _wrap("((%s) - (%s))" % (a(0), a(1)), w)
    if name == "mul":
        return _wrap("((%s) * (%s))" % (a(0), a(1)), w)
    if name == "div":
        if op.signed:
            return "gs_sdiv((%s), (%s), %d)" % (a(0), a(1), w)
        return _wrap("(((%s) == 0) ? 0ULL : ((%s) / (%s)))" % (a(1), a(0), a(1)), w)
    if name == "mod":
        if op.signed:
            return "gs_smod((%s), (%s), %d)" % (a(0), a(1), w)
        return _wrap("(((%s) == 0) ? 0ULL : ((%s) %% (%s)))" % (a(1), a(0), a(1)), w)
    if name == "shl":
        return _wrap("(((%s) >= 64) ? 0ULL : ((%s) << (%s)))" % (a(1), a(0), a(1)), w)
    if name == "shr":
        return _wrap("(((%s) >= 64) ? 0ULL : ((%s) >> (%s)))" % (a(1), a(0), a(1)), w)
    if name == "sar":
        return _wrap("gs_sar((%s), (%s), %d)" % (a(0), a(1), ir.op(op.args[0]).width), w)
    if name == "eq":
        return "(((%s) == (%s)) ? 1ULL : 0ULL)" % (a(0), a(1))
    if name == "ne":
        return "(((%s) != (%s)) ? 1ULL : 0ULL)" % (a(0), a(1))
    if name in ("lt", "le", "gt", "ge"):
        opstr = {"lt": "<", "le": "<=", "gt": ">", "ge": ">="}[name]
        if op.signed:
            x = "gs_sext((%s), %d)" % (a(0), ir.op(op.args[0]).width)
            y = "gs_sext((%s), %d)" % (a(1), ir.op(op.args[1]).width)
            return "(((int64_t)(%s) %s (int64_t)(%s)) ? 1ULL : 0ULL)" % (x, opstr, y)
        return "(((%s) %s (%s)) ? 1ULL : 0ULL)" % (a(0), opstr, a(1))
    if name == "logand":
        return "((((%s) != 0) && ((%s) != 0)) ? 1ULL : 0ULL)" % (a(0), a(1))
    if name == "logor":
        return "((((%s) != 0) || ((%s) != 0)) ? 1ULL : 0ULL)" % (a(0), a(1))
    if name == "lognot":
        return "(((%s) == 0) ? 1ULL : 0ULL)" % a(0)
    if name == "redand":
        return "(((%s) == 0x%XULL) ? 1ULL : 0ULL)" % (a(0), _mask_lit(ir.op(op.args[0]).width))
    if name == "redor":
        return "(((%s) != 0) ? 1ULL : 0ULL)" % a(0)
    if name == "redxor":
        return "((__builtin_popcountll(%s) & 1ULL))" % a(0)
    if name == "mux":
        return _wrap("(((%s) != 0) ? (%s) : (%s))" % (a(0), a(1), a(2)), w)
    if name == "concat":
        refs = [read(x) for x in op.args]
        widths = [ir.op(x).width for x in op.args]
        return _concat_expr(refs, widths, w)
    if name == "slice":
        return _wrap("((%s) >> %d)" % (a(0), op.lsb), w)
    if name == "sext":
        return _wrap("gs_sext((%s), %d)" % (a(0), ir.op(op.args[0]).width), w)
    if name == "zext":
        return _wrap("(%s)" % a(0), w)
    if name == "replicate":
        aw = ir.op(op.args[0]).width
        return _concat_expr([a(0)] * op.count, [aw] * op.count, w)
    raise ValueError("unknown op %r" % name)


# ---------------------------------------------------------------------------
# Header / source emission
# ---------------------------------------------------------------------------

def _generate_header(m):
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
    add("/// GSIM-style 2-state execution model. See docs/CODEGEN.md for the ABI.")
    add("class GsimModel {")
    add(" public:")
    add("  GsimModel();")
    add("  void step();")
    add("  uint64_t cycle() const;")
    add("  bool finished() const;")
    for v in m.top_inputs:
        c = m.port_cname[v.id]
        add("  void set_%s(uint64_t v);" % c)
        add("  uint64_t get_%s() const;" % c)
    for v in m.top_outputs_comb:
        c = m.port_cname[v.id]
        add("  uint64_t get_%s() const;" % c)
    for v in m.top_outputs_reg:
        c = m.port_cname[v.id]
        add("  uint64_t get_%s() const;" % c)
    if m.profile:
        add("  uint64_t profile_groups_checked() const;")
        add("  uint64_t profile_groups_active() const;")
        add("  uint64_t profile_ops_evaluated() const;")
    add("")
    add(" private:")
    add("  void settle();")
    add("  void commit();")
    for gid in range(m.n_groups):
        add("  inline void g%d(uint8_t& f);" % gid)
    add("")
    add("  std::array<uint64_t, %d> v;" % m.n_fields)
    add("  std::array<uint64_t, %d> reg_;" % m.n_regs)
    add("  std::array<uint64_t, %d> reg_next_buf_;" % m.n_regs)
    add("  std::array<uint8_t, %d> active_;" % m.n_words)
    for v in m.top_inputs:
        add("  uint64_t in_%s;" % m.input_cname[v.id])
    add("  std::array<uint64_t, %d> mem_write_en_;" % m.n_mem_writes)
    add("  std::array<uint64_t, %d> mem_write_addr_;" % m.n_mem_writes)
    add("  std::array<uint64_t, %d> mem_write_data_;" % m.n_mem_writes)
    add("  std::array<std::string, %d> side_buf_;" % m.n_side_effects)
    for v in m.mem_vars:
        add("  std::vector<uint64_t> mem_%s;" % m.mem_cname[v.id])
    add("  uint64_t cycle_;")
    add("  bool finished_;")
    if m.profile:
        add("  uint64_t profile_groups_checked_;")
        add("  uint64_t profile_groups_active_;")
        add("  uint64_t profile_ops_evaluated_;")
    add("};")
    add("")
    add("/// Number of top-level ports (inputs then outputs).")
    add("int gsim_port_count();")
    add("/// Name of port i.")
    add("const char* gsim_port_name(int i);")
    add("/// True when port i is a top-level input.")
    add("bool gsim_port_is_input(int i);")
    add("/// Current value of port i.")
    add("uint64_t gsim_port_get(const GsimModel& m, int i);")
    add("/// Set top-level input port i; outputs are ignored.")
    add("void gsim_port_set(GsimModel& m, int i, uint64_t v);")
    return "\n".join(lines) + "\n"


_HELPERS = r"""
static inline uint64_t gs_mask(uint64_t v, int w) {
  if (w >= 64) return v;
  if (w <= 0) return 0;
  return v & ((1ULL << w) - 1ULL);
}

static inline uint64_t gs_sext(uint64_t v, int w) {
  if (w >= 64) return v;
  if (w <= 0) return 0;
  int s = 64 - w;
  return (uint64_t)((int64_t)(v << s) >> s);
}

static inline uint64_t gs_sar(uint64_t a, uint64_t b, int w) {
  int64_t sa = (int64_t)gs_sext(a, w);
  if (b >= 64) return gs_mask((uint64_t)(sa < 0 ? -1 : 0), w);
  return gs_mask((uint64_t)(sa >> (int)b), w);
}

static inline uint64_t gs_sdiv(uint64_t a, uint64_t b, int w) {
  int64_t sa = (int64_t)gs_sext(a, w);
  int64_t sb = (int64_t)gs_sext(b, w);
  if (sb == 0) return 0;
  if (sa == INT64_MIN && sb == -1) return gs_mask((uint64_t)sa, w);
  return gs_mask((uint64_t)(sa / sb), w);
}

static inline uint64_t gs_smod(uint64_t a, uint64_t b, int w) {
  int64_t sa = (int64_t)gs_sext(a, w);
  int64_t sb = (int64_t)gs_sext(b, w);
  if (sb == 0) return 0;
  if (sa == INT64_MIN && sb == -1) return 0;
  return gs_mask((uint64_t)(sa % sb), w);
}

static std::string gs_fmt(const char* fmt, const uint64_t* vals,
                          const int* widths, const bool* sgns, int n) {
  std::string out;
  int ai = 0;
  for (const char* p = fmt; *p; ++p) {
    char c = *p;
    if (c == '\\') {
      ++p;
      if (!*p) break;
      char e = *p;
      switch (e) {
        case 'n': out.push_back('\n'); break;
        case 't': out.push_back('\t'); break;
        case 'r': out.push_back('\r'); break;
        case '\\': out.push_back('\\'); break;
        case '"': out.push_back('"'); break;
        default: out.push_back(e); break;
      }
      continue;
    }
    if (c != '%') { out.push_back(c); continue; }
    ++p;
    if (!*p) { out.push_back('%'); break; }
    char spec = *p;
    if (spec == '%') { out.push_back('%'); continue; }
    uint64_t val = (ai < n) ? vals[ai] : 0;
    int w = (ai < n) ? widths[ai] : 0;
    bool sgn = (ai < n) ? sgns[ai] : false;
    ++ai;
    char tmp[80];
    switch (spec) {
      case 'c': out.push_back((char)(val & 0xFF)); break;
      case 'd': case 'D':
        if (sgn) { snprintf(tmp, sizeof(tmp), "%lld", (long long)gs_sext(val, w)); }
        else { snprintf(tmp, sizeof(tmp), "%llu", (unsigned long long)val); }
        out += tmp; break;
      case 'x': case 'h':
        snprintf(tmp, sizeof(tmp), "%llx", (unsigned long long)val); out += tmp; break;
      case 'X': case 'H':
        snprintf(tmp, sizeof(tmp), "%llX", (unsigned long long)val); out += tmp; break;
      case 'b': case 'B':
        for (int i = w - 1; i >= 0; --i)
          out.push_back(((val >> i) & 1ULL) ? '1' : '0');
        break;
      case 'o': case 'O':
        snprintf(tmp, sizeof(tmp), "%llo", (unsigned long long)val); out += tmp; break;
      default:
        out += "<%"; out.push_back(spec); out += '>';
        break;
    }
  }
  return out;
}
"""


def activate_groups(group_ids):
    by_word = {}
    for gid in group_ids:
        by_word[gid // _ACTIVE_WIDTH] = by_word.get(gid // _ACTIVE_WIDTH, 0)
        by_word[gid // _ACTIVE_WIDTH] |= (1 << (gid % _ACTIVE_WIDTH))
    out = []
    for w in sorted(by_word):
        out.append("active_[%d] |= 0x%02Xu;" % (w, by_word[w]))
    return out


def _generate_source(m):
    ir = m.ir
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
    add(_HELPERS.rstrip("\n"))
    add("")

    def read(oid):
        o = ir.op(oid)
        if o.is_const:
            v = ir_mod.mask_py(int(o.value or 0), o.width)
            if o.width == 64:
                return "0x%016XULL" % v
            return "0x%XULL" % v
        if m.field[oid]:
            return "v[%d]" % m.field_idx[oid]
        return "l%d" % oid

    def activate_in_group(gid, succ_groups):
        same = []
        later = {}
        gw = gid // _ACTIVE_WIDTH
        for sg in succ_groups:
            sw = sg // _ACTIVE_WIDTH
            if sw == gw:
                same.append(sg)
            else:
                later.setdefault(sw, []).append(sg)
        out = []
        if same:
            mask = 0
            for sg in same:
                mask |= (1 << (sg % _ACTIVE_WIDTH))
            out.append("f |= 0x%02Xu;" % mask)
        for sw in sorted(later):
            mask = 0
            for sg in later[sw]:
                mask |= (1 << (sg % _ACTIVE_WIDTH))
            out.append("active_[%d] |= 0x%02Xu;" % (sw, mask))
        return out

    def emit_field_op(oid, expr):
        fi = m.field_idx[oid]
        add("  { uint64_t _n = %s; if (_n != v[%d]) { v[%d] = _n;" % (expr, fi, fi))
        for s in activate_in_group(m.group_of[oid], m.ext_succ_groups[oid]):
            add("    %s" % s)
        add("  } }")

    def emit_local_op(oid, expr):
        add("  l%d = %s;" % (oid, expr))

    for gid, members in enumerate(m.groups):
        add("inline void GsimModel::g%d(uint8_t& f) {" % gid)
        local_ops = []
        for oid in members:
            o = ir.op(oid)
            if o.op in ("reg_next", "mem_write", "fwrite", "display", "finish"):
                continue
            if not m.field[oid]:
                local_ops.append(oid)
        for oid in local_ops:
            add("  uint64_t l%d;" % oid)
        for oid in members:
            o = ir.op(oid)
            name = o.op
            if name == "var":
                v = ir.var(o.var)
                if v.kind == "reg":
                    val = "reg_[%d]" % m.reg_idx[o.var]
                else:
                    val = "in_%s" % m.input_cname[o.var]
                if m.field[oid]:
                    emit_field_op(oid, val)
                else:
                    emit_local_op(oid, val)
            elif name == "reg_next":
                ri = m.reg_idx[o.reg]
                add("  reg_next_buf_[%d] = %s;" % (ri, _wrap(read(o.args[0]), o.width)))
            elif name == "mem_read":
                mv = ir.var(o.mem)
                addr = read(o.args[0])
                depth = mv.array.get("depth", 0) if mv.array else 0
                val = _wrap("((%s) < %d ? mem_%s[(%s)] : 0ULL)"
                            % (addr, depth, m.mem_cname[o.mem], addr), o.width)
                if m.field[oid]:
                    emit_field_op(oid, val)
                else:
                    emit_local_op(oid, val)
            elif name == "mem_write":
                wi = m.mem_write_idx[oid]
                en = read(o.args[2])
                addr = read(o.args[0])
                data = read(o.args[1])
                add("  if (%s) {" % en)
                add("    mem_write_en_[%d] = 1;" % wi)
                add("    mem_write_addr_[%d] = %s;" % (wi, addr))
                add("    mem_write_data_[%d] = %s;" % (wi, data))
                add("  } else {")
                add("    mem_write_en_[%d] = 0;" % wi)
                add("  }")
            elif name in ("fwrite", "display"):
                si = m.side_effect_idx[oid]
                k = len(o.fmt_args)
                if k == 0:
                    add("  side_buf_[%d] = gs_fmt(%s, nullptr, nullptr, nullptr, 0);"
                        % (si, cxx_string(o.format or "")))
                else:
                    vals = ", ".join(read(x) for x in o.fmt_args)
                    ws = ", ".join(str(ir.op(x).width) for x in o.fmt_args)
                    ss = ", ".join("true" if ir.op(x).signed else "false"
                                   for x in o.fmt_args)
                    add("  { uint64_t _fv[%d] = {%s}; int _fw[%d] = {%s}; bool _fs[%d] = {%s};"
                        % (k, vals, k, ws, k, ss))
                    add("    side_buf_[%d] = gs_fmt(%s, _fv, _fw, _fs, %d); }"
                        % (si, cxx_string(o.format or ""), k))
            elif name == "finish":
                add("  finished_ = true;")
            else:
                expr = _compute_expr(o, ir, read)
                if m.field[oid]:
                    emit_field_op(oid, expr)
                else:
                    emit_local_op(oid, expr)
        add("}")
        add("")

    # settle
    add("void GsimModel::settle() {")
    for w in range(m.n_words):
        if w * _ACTIVE_WIDTH >= m.n_groups:
            break
        n_valid = min(_ACTIVE_WIDTH, m.n_groups - w * _ACTIVE_WIDTH)
        if m.profile:
            add("  if (active_[%d]) { profile_groups_checked_ += %d;" % (w, n_valid))
        else:
            add("  if (active_[%d]) {" % w)
        add("    uint8_t f = active_[%d];" % w)
        add("    active_[%d] = 0;" % w)
        for b in range(n_valid):
            gid = w * _ACTIVE_WIDTH + b
            if m.profile:
                add("    if (f & 0x%02Xu) { profile_groups_active_++; profile_ops_evaluated_ += %d; g%d(f); }"
                    % (1 << b, len(m.groups[gid]), gid))
            else:
                add("    if (f & 0x%02Xu) g%d(f);" % (1 << b, gid))
        add("  }")
    add("}")
    add("")

    # commit
    add("void GsimModel::commit() {")
    for i in range(m.n_regs):
        add("  { uint64_t _nv = reg_next_buf_[%d]; if (_nv != reg_[%d]) { reg_[%d] = _nv;"
            % (i, i, i))
        for s in activate_groups(m.reg_reader_groups.get(m.reg_ops[i][1], [])):
            add("    %s" % s)
        add("  } }")
    for v in m.mem_vars:
        add("  bool _mw_%d = false;" % v.id)
    for wi, oid in enumerate(m.mem_write_ops):
        o = ir.op(oid)
        mv = ir.var(o.mem)
        depth = mv.array.get("depth", 0) if mv.array else 0
        add("  if (mem_write_en_[%d]) { uint64_t _a = mem_write_addr_[%d];"
            % (wi, wi))
        add("    if (_a < %d) mem_%s[_a] = mem_write_data_[%d] & 0x%XULL;"
            % (depth, m.mem_cname[o.mem], wi, _mask_lit(mv.width)))
        add("    _mw_%d = true; }" % o.mem)
    for v in m.mem_vars:
        add("  if (_mw_%d) {" % v.id)
        for s in activate_groups(m.mem_reader_groups.get(v.id, [])):
            add("    %s" % s)
        add("  }")
    for si, oid in enumerate(m.side_effect_ops):
        o = ir.op(oid)
        if o.op == "display":
            add("  fputs(side_buf_[%d].c_str(), stdout); fputc('\\n', stdout); fflush(stdout);" % si)
        else:
            add("  { FILE* _fp = (%d == 2) ? stderr : stdout; fputs(side_buf_[%d].c_str(), _fp); fflush(_fp); }"
                % (o.fd, si))
    add("}")
    add("")

    # step
    add("void GsimModel::step() {")
    add("  settle();")
    add("  commit();")
    add("  settle();")
    add("  cycle_++;")
    add("}")
    add("")

    # constructor
    add("GsimModel::GsimModel() {")
    if m.unsupported_reasons:
        for reason in m.unsupported_reasons:
            add("  fprintf(stderr, \"%%s\\n\", %s);"
                % cxx_string("unsupported: " + reason))
        add("  std::abort();")
    add("  cycle_ = 0;")
    add("  finished_ = false;")
    if m.n_fields > 0:
        add("  v.fill(0);")
    add("  reg_.fill(0);")
    add("  reg_next_buf_.fill(0);")
    add("  active_.fill(0xFF);")
    add("  mem_write_en_.fill(0);")
    add("  mem_write_addr_.fill(0);")
    add("  mem_write_data_.fill(0);")
    for v in m.top_inputs:
        add("  in_%s = 0;" % m.input_cname[v.id])
    for _opid, reg in m.reg_ops:
        rv = ir.var(reg)
        init = ir_mod.mask_py(int(rv.init or 0), rv.width)
        add("  reg_[%d] = 0x%XULL;" % (m.reg_idx[reg], init))
    for v in m.mem_vars:
        depth = v.array.get("depth", 0) if v.array else 0
        add("  mem_%s.assign(%d, 0);" % (m.mem_cname[v.id], depth))
    if m.profile:
        add("  profile_groups_checked_ = 0;")
        add("  profile_groups_active_ = 0;")
        add("  profile_ops_evaluated_ = 0;")
    add("}")
    add("")

    add("uint64_t GsimModel::cycle() const { return cycle_; }")
    add("bool GsimModel::finished() const { return finished_; }")
    add("")

    for v in m.top_inputs:
        c = m.port_cname[v.id]
        ic = m.input_cname[v.id]
        add("void GsimModel::set_%s(uint64_t val) {" % c)
        if v.width < 64:
            add("  val &= 0x%XULL;" % _mask_lit(v.width))
        add("  if (val != in_%s) {" % ic)
        add("    in_%s = val;" % ic)
        for s in activate_groups(m.input_reader_groups.get(v.id, [])):
            add("    %s" % s)
        add("  }")
        add("}")
        add("uint64_t GsimModel::get_%s() const { return in_%s; }" % (c, ic))
    for v in m.top_outputs_comb:
        c = m.port_cname[v.id]
        drvid = ir.drivers.get(v.id)
        if drvid is None:
            add("uint64_t GsimModel::get_%s() const { return 0; }" % c)
            continue
        drv = _const_literal_if_const(ir, drvid)
        if drv is not None:
            add("uint64_t GsimModel::get_%s() const { return %s; }" % (c, drv))
        else:
            fi = m.field_idx[drvid]
            add("uint64_t GsimModel::get_%s() const { return v[%d]; }" % (c, fi))
    for v in m.top_outputs_reg:
        c = m.port_cname[v.id]
        ri = m.reg_idx[v.id]
        add("uint64_t GsimModel::get_%s() const { return reg_[%d]; }" % (c, ri))
    if m.profile:
        add("uint64_t GsimModel::profile_groups_checked() const { return profile_groups_checked_; }")
        add("uint64_t GsimModel::profile_groups_active() const { return profile_groups_active_; }")
        add("uint64_t GsimModel::profile_ops_evaluated() const { return profile_ops_evaluated_; }")
    add("")
    add("int gsim_port_count() { return %d; }" % len(m.ports))
    add("const char* gsim_port_name(int i) {")
    add("  static const char* const names[%d] = {%s};"
        % (len(m.ports), ", ".join(cxx_string(v.name) for v, _k in m.ports)))
    add("  return (i >= 0 && i < %d) ? names[i] : \"\";" % len(m.ports))
    add("}")
    add("bool gsim_port_is_input(int i) {")
    add("  static const bool inputs[%d] = {%s};"
        % (len(m.ports), ", ".join("true" if k == "input" else "false"
                                   for _v, k in m.ports)))
    add("  return (i >= 0 && i < %d) ? inputs[i] : false;" % len(m.ports))
    add("}")
    add("uint64_t gsim_port_get(const GsimModel& m, int i) {")
    add("  switch (i) {")
    for i, (v, k) in enumerate(m.ports):
        add("    case %d: return m.get_%s();" % (i, m.port_cname[v.id]))
    add("    default: return 0;")
    add("  }")
    add("}")
    add("void gsim_port_set(GsimModel& m, int i, uint64_t x) {")
    add("  switch (i) {")
    for i, (v, k) in enumerate(m.ports):
        if k == "input":
            add("    case %d: m.set_%s(x); break;" % (i, m.port_cname[v.id]))
        else:
            add("    case %d: (void)x; break;" % i)
    add("    default: break;")
    add("  }")
    add("}")

    return "\n".join(lines) + "\n"


def _const_literal(op):
    v = ir_mod.mask_py(int(op.value or 0), op.width)
    if op.width == 64:
        return "0x%016XULL" % v
    return "0x%XULL" % v


def _const_literal_if_const(ir, oid):
    op = ir.op(oid)
    if op.is_const:
        return _const_literal(op)
    return None


def generate(ir, out_dir, cap=35, profile=False):
    m = _Model(ir, cap, profile)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "model.h"), "w") as f:
        f.write(_generate_header(m))
    with open(os.path.join(out_dir, "model.cpp"), "w") as f:
        f.write(_generate_source(m))
    with open(os.path.join(out_dir, "stats.json"), "w") as f:
        json.dump(m.stats, f, sort_keys=True, indent=2)
    return m


def main(argv):
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--ir", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--max-supernode", type=int, default=35)
    p.add_argument("--profile", action="store_true")
    args = p.parse_args(argv)
    ir = ir_mod.load_ir(args.ir)
    m = generate(ir, args.out, cap=args.max_supernode, profile=args.profile)
    print(json.dumps(m.stats, sort_keys=True, indent=2))


if __name__ == "__main__":
    import sys
    main(sys.argv[1:])
