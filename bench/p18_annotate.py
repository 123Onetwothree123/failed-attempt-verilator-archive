#!/usr/bin/env python3
"""P18: attribute cachegrind Ir/I1mr/Bcm to generated-model constructs."""

import re
import sys
from collections import Counter, defaultdict

MODEL = sys.argv[1] if len(sys.argv) > 1 else "out/p18/fmt/model.cpp"
CG = sys.argv[2] if len(sys.argv) > 2 else \
    "bench/results/p18/cg/cg30k_fmt.out"
STEPS = int(sys.argv[3]) if len(sys.argv) > 3 else 33827


def load_model(path):
    src = open(path).read().splitlines()
    chunks = {}
    for i, line in enumerate(src, 1):
        m = re.match(r"void GsimModel::(settle_c\d+)\(\)", line)
        if not m:
            continue
        j = i
        depth = 0
        while j <= len(src):
            depth += src[j - 1].count("{") - src[j - 1].count("}")
            if depth <= 0 and j > i:
                break
            j += 1
        chunks[m.group(1)] = (i, j)
    return src, chunks


def categorize(line):
    s = line.strip()
    if re.search(r"active_\[[^\]]+\] \|=", line):
        return "act_or"
    if "_t = (uint64_t)(_n != _old)" in line:
        return "field_cmp"
    if re.match(r"fv64_\[\d+\] = _n;", s):
        return "field_store"
    if s.startswith("if (active_["):
        return "word_check"
    if s.startswith("if (f & 0x"):
        return "group_test"
    if s.startswith("reg_next_buf"):
        return "reg_store"
    if s.startswith("if (_n != reg"):
        return "reg_cmp"
    if s.startswith("{ uint64_t _n =") or s.startswith("{ gs_u128 _n =") \
            or s.startswith("{ GsimWideT") or re.match(r"l\d+ = ", s) \
            or s.startswith("{ uint64_t _old"):
        return "expr"
    if s.startswith("uint64_t f = active_") or s.startswith("active_[") and \
            s.endswith("= 0;"):
        return "word_consume"
    if s.startswith("if (_nv != reg"):
        return "commit_cmp"
    if s.startswith("uint32_t _e = raenc"):
        return "commit_act"
    if s.startswith("for (uint32_t _a = raoff"):
        return "commit_act"
    if s.startswith("uint64_t _nv = reg_next") or s.startswith("gs_u128 _nv"):
        return "commit_load"
    return "other"


def main():
    src, chunks = load_model(MODEL)
    per_line = defaultdict(lambda: [0, 0, 0])
    fl = None
    ev_ir = ev_i1 = ev_bcm = None
    for line in open(CG):
        if line.startswith("events:"):
            ev = line.split()[1:]
            ev_ir, ev_i1, ev_bcm = ev.index("Ir"), ev.index("I1mr"), \
                ev.index("Bcm")
            continue
        if line.startswith("fl="):
            fl = line[3:].strip()
            continue
        if fl and fl.endswith("/model.cpp"):
            m = re.match(r"^(\d+) ((?:\d+ ?)+)$", line)
            if m:
                ln = int(m.group(1))
                vals = [int(x) for x in m.group(2).split()]
                per_line[ln][0] += vals[ev_ir]
                per_line[ln][1] += vals[ev_i1]
                per_line[ln][2] += vals[ev_bcm]
    cat = defaultdict(lambda: [0, 0, 0])
    for ln, (ir, i1, bcm) in per_line.items():
        c = categorize(src[ln - 1]) if 0 < ln <= len(src) else "unknown"
        cat[c][0] += ir
        cat[c][1] += i1
        cat[c][2] += bcm
    tot = sum(v[0] for v in cat.values())
    ti1 = sum(v[1] for v in cat.values())
    tbcm = sum(v[2] for v in cat.values())
    print("model Ir total %d, per step %.0f" % (tot, tot / STEPS))
    print("%-14s %9s %6s %10s %6s %9s %6s"
          % ("item", "Ir/step", "Ir%", "I1mr/step", "I1%", "Bcm/step", "Bcm%"))
    for c, v in sorted(cat.items(), key=lambda kv: -kv[1][0]):
        print("%-14s %9.0f %6.1f %10.1f %6.1f %9.1f %6.1f"
              % (c, v[0] / STEPS, 100 * v[0] / tot, v[1] / STEPS,
                 100 * v[1] / ti1, v[2] / STEPS, 100 * v[2] / tbcm))
    chunk = defaultdict(lambda: [0, 0, 0])
    line_chunk = {}
    for name, (a, b) in chunks.items():
        for ln in range(a, b + 1):
            line_chunk[ln] = name
    for ln, (ir, i1, bcm) in per_line.items():
        c = line_chunk.get(ln, "outside")
        chunk[c][0] += ir
        chunk[c][1] += i1
        chunk[c][2] += bcm
    print("\nchunk          Ir/step  I1mr/step  Bcm/step")
    for k in sorted(chunk, key=lambda x: (x != "outside", x)):
        v = chunk[k]
        if v[0]:
            print("%-13s %8.0f %9.1f %9.1f"
                  % (k, v[0] / STEPS, v[1] / STEPS, v[2] / STEPS))


if __name__ == "__main__":
    main()
