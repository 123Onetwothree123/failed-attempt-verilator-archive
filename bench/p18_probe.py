#!/usr/bin/env python3
"""P18 measurement-only transform of a generated model.cpp.

Adds TSC accumulators (step / pre-settle / commit / post-settle / per chunk)
and dynamic event counters.  Never used for correctness or shipped builds.
"""

import re
import sys


TOP = r'''
extern "C" {
unsigned long long p18_cyc[80];
unsigned long long p18_cnt[8];
}
namespace {
inline unsigned long long p18_tsc() {
  unsigned a, d;
  __asm__ __volatile__("rdtscp" : "=a"(a), "=d"(d) : : "rcx", "memory");
  return ((unsigned long long)d << 32) | (unsigned long long)a;
}
}  // namespace
'''

BOTTOM = r'''
namespace {
struct P18Dump {
  ~P18Dump() {
    std::fprintf(stderr, "P18CYC");
    for (int i = 0; i < 80; ++i)
      std::fprintf(stderr, " %llu", p18_cyc[i]);
    std::fprintf(stderr, "\nP18CNT");
    for (int i = 0; i < 8; ++i)
      std::fprintf(stderr, " %llu", p18_cnt[i]);
    std::fprintf(stderr, "\n");
  }
} p18_dump;
}  // namespace
'''


def wrap_step(s):
    old = """void GsimModel::step() {
  if (in_dirty_) { in_dirty_ = false; settle(); }
  commit();
  settle();
  cycle_++;
}"""
    new = """void GsimModel::step() {
  unsigned long long _p0 = p18_tsc();
  if (in_dirty_) { in_dirty_ = false;
    unsigned long long _t = p18_tsc(); settle(); p18_cyc[1] += p18_tsc() - _t; }
  { unsigned long long _t = p18_tsc(); commit(); p18_cyc[2] += p18_tsc() - _t; }
  { unsigned long long _t = p18_tsc(); settle(); p18_cyc[3] += p18_tsc() - _t; }
  p18_cyc[0] += p18_tsc() - _p0;
  cycle_++;
}"""
    assert old in s, "step body not found"
    return s.replace(old, new, 1)


def wrap_settle(s):
    m = re.search(r"void GsimModel::settle\(\) \{\n((?:  settle_c\d+\(\);\n)+)\}", s)
    assert m, "settle() not found"
    n = 0
    body = []
    for line in m.group(1).splitlines():
        name = line.strip().split("(")[0]
        body.append("  { unsigned long long _t = p18_tsc(); %s(); "
                    "p18_cyc[%d] += p18_tsc() - _t; }" % (name, 10 + n))
        n += 1
    body.append("  ++p18_cnt[5];")
    body.append("  p18_cnt[6] += 100;")
    new = "void GsimModel::settle() {\n" + "\n".join(body) + "\n}"
    return s[:m.start()] + new + s[m.end():]


def counters(s):
    s = re.sub(r"(uint64_t _t = \(uint64_t\)\(_n != _old\);)",
               r"\1 ++p18_cnt[0]; p18_cnt[1] += _t;", s)
    s = re.sub(r"(fv64_\[\d+\] = _n;)",
               r"\1 ++p18_cnt[2];", s)
    s = re.sub(r"(active_\[[^\]]+\] \|= [^;]+;)",
               r"\1 ++p18_cnt[3];", s)
    return s


def main():
    src, dst = sys.argv[1], sys.argv[2]
    s = open(src).read()
    s = s.replace('#include "model.h"', '#include "model.h"\n' + TOP, 1)
    s = wrap_step(s)
    s = wrap_settle(s)
    s = counters(s)
    s = s + BOTTOM
    open(dst, "w").write(s)


if __name__ == "__main__":
    main()
