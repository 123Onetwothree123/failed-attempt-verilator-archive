#!/bin/bash
# P21: extract/build/run the Rocket design through the EIR toolchain.
#
# This reproduces the EIR section of P21-REPORT.md.  It needs the ready-to-run
# Rocket assets from the GSIM tree (read-only) and our own repo for ir/gen.
# The generated model is patched in $WORK/model only; ir/ and gen/ are
# untouched.
#
# Known state: extraction and codegen succeed, but the model never writes its
# main memory (see report), so the timing is an upper bound, not a workload
# baseline.

set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
GSIM=${GSIM:-/home/abc/xiangshan-gsim-bench/gsim}
WORK=${WORK:-/home/abc/p21-work/eir}
PROBE=${PROBE:-/home/abc/gsim-probe}
SV=$GSIM/ready-to-run/difftest/TestHarness-rocket.sv
IMAGE=$GSIM/ready-to-run/bin/microbench-rocket.bin
CYCLES=${CYCLES:-2000000}

mkdir -p "$WORK" "$ROOT/out/eir"
export PYTHONINTMAXSTRDIGITS=0

run_locked() { local lock=$1 min=$2; shift 2; flock -w 3600 "$lock" "$PROBE/memguard.sh" "$min" -- "$@"; }

# 1. Verilator JSON netlist -> v1 IR.
VERILATOR_ROOT=/usr/share/verilator run_locked "$PROBE/build.lock" 10 \
  python3 "$ROOT/ir/extract.py" --verilator-json --top TestHarness \
  --out "$ROOT/out/eir/rocket.ir.json" --outdir "$WORK/vjson" "$SV"

# 2. v1 IR -> EIR -> groups (g128: 35 nodes / 128 ops per group).
python3 -m gen.eir.build --ir "$ROOT/out/eir/rocket.ir.json" \
  --out "$ROOT/out/eir/rocket.eir.json" --policy cost
python3 -m gen.eir.group --eir "$ROOT/out/eir/rocket.eir.json" \
  --out "$ROOT/out/eir/rocket.groups.g128.json" --cap 35 --cap-ops 128

# 3. EIR -> C++ (default g128 / chunk 4 / maskor).
python3 -m gen.eir.codegen --eir "$ROOT/out/eir/rocket.eir.json" \
  --groups "$ROOT/out/eir/rocket.groups.g128.json" --cap 128 \
  --out "$WORK/model" --dirty-regs --activation=maskor --settle-chunk 4 \
  --lazy-pre --commit-changed

# 4. Patch the generated model in the work dir: expose the Rocket memory and
#    register banks, and bypass the blanket abort for the two async-reset
#    reset-synchronizer flops (documented in the report).
python3 - "$WORK/model" <<'PY'
import sys
d = sys.argv[1]
h = open(d + "/model.h").read()
if "mem_ram" not in h:
    acc = '''  std::vector<uint64_t>& mem_ram() { return mem_mem_srams_mem_ext_Memory; }
  uint64_t state_hash() const {
    uint64_t h = 1469598103934665603ULL;
    for (uint64_t w : reg0_) {
      for (int b = 0; b < 8; ++b) { h ^= (w >> (8 * b)) & 0xff; h *= 1099511628211ULL; }
    }
    for (gs_u128 w : reg1_) {
      for (int b = 0; b < 16; ++b) { h ^= (uint64_t)((w >> (8 * b)) & 0xff); h *= 1099511628211ULL; }
    }
    return h;
  }
'''
    h = h.replace("  void set_reset(uint64_t v);\n",
                  "  void set_reset(uint64_t v);\n" + acc, 1)
    open(d + "/model.h", "w").write(h)
c = open(d + "/model.cpp").read()
if "  std::abort();\n" in c:
    c = c.replace("  std::abort();\n",
                  "  // P21: async-reset guard bypassed (reset synchronizers).\n", 1)
    open(d + "/model.cpp", "w").write(c)
print("patched", d)
PY

# 5. Build and run.
run_locked "$PROBE/build.lock" 10 \
  clang++ -O1 -std=c++17 -I "$WORK/model" "$WORK/model/model.cpp" \
  "$ROOT/bench/p21_rocket_main.cpp" -o "$WORK/eir_rocket"
run_locked "$PROBE/bench.lock" 6 \
  taskset -c 0 "$WORK/eir_rocket" "$IMAGE" "$CYCLES" --hash
