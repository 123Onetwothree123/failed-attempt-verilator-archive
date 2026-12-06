#!/usr/bin/env python3
"""Patch a copy of GSIM's emu/emu.cpp to expose Rocket correctness state.

Adds:
  * a print whenever TestHarness io_success changes (it is tied 0 in this
    design, but this proves it);
  * an FNV-1a hash of the whole 32 Mi x 64 bit Rocket memory array at
    CYCLE_MAX_SIM.

Used only for the correctness cross-check, never for timing.  The input file
is read from the GSIM tree and is not modified; write the copy elsewhere.

Usage:
  python3 bench/p21_check_harness.py <gsim>/emu/emu.cpp out/emu_check.cpp
"""
import sys

src, dst = sys.argv[1], sys.argv[2]
text = open(src).read()

anchor = "int main(int argc, char** argv) {"
assert text.count(anchor) == 1
helper = r'''static int succ_state = -1;
static void check_success(uint64_t cycle) {
#if defined(VERILATOR)
  int s = ref->io_success ? 1 : 0;
#elif defined(GSIM)
  int s = dut->get_io$$success() ? 1 : 0;
#else
  int s = 0;
#endif
  if (s != succ_state) {
    printf("[check] io_success=%d at cycle %llu\n", s, (unsigned long long)cycle);
    fflush(stdout);
    succ_state = s;
  }
  if (cycle == CYCLE_MAX_SIM) {
    uint64_t h = 1469598103934665603ULL;
    const size_t nwords = 33554432;
    for (size_t i = 0; i < nwords; ++i) {
#if defined(VERILATOR)
      uint64_t w = ref->rootp->TestHarness__DOT__mem__DOT__srams__DOT__mem_ext__DOT__Memory[i];
      for (int b = 0; b < 8; ++b) {
        h ^= (w >> (8 * b)) & 0xff;
        h *= 1099511628211ULL;
      }
#elif defined(GSIM)
      for (int b = 0; b < 8; ++b) {
        h ^= dut->mem$srams$mem[i][b];
        h *= 1099511628211ULL;
      }
#endif
    }
    printf("[check] mem_hash=%016llx at cycle %llu\n",
           (unsigned long long)h, (unsigned long long)cycle);
    fflush(stdout);
  }
}

'''
text = text.replace(anchor, helper + anchor)

anchor2 = "    cycles ++;\n"
assert text.count(anchor2) == 1
text = text.replace(anchor2, anchor2 + "    check_success(cycles);\n")
open(dst, "w").write(text)
print("wrote", dst)
