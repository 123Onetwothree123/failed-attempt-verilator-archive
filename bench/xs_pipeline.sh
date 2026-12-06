#!/bin/bash
# P17: XiangShan mini-chisel6 (cmark) EIR pipeline.
#
# Every heavy step is wrapped in memguard (available >= 10 GiB before a build).
# Usage: bench/xs_pipeline.sh <stage...>
#   json extract eir group codegen build ref run-prefix run-full
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
GUARD=/home/abc/gsim-probe/memguard.sh
RTL=/home/abc/rtlmeter/designs/XiangShan/src
OUT=$ROOT/out
IMAGE=$ROOT/designs/xs-tests/cmark/program.bin
GEN_FILES=(
  "$RTL/common/assert.v" "$RTL/common/SimJTAG.v" "$RTL/common/FlashHelper.v"
  "$RTL/common/LogPerfHelper.v" "$RTL/common/MemRWHelper.v"
  "$RTL/common/SDCardHelper.v" "$RTL/common/STD_CLKGT_func.v"
  "$RTL/mini-chisel6/arrays.v" "$RTL/mini-chisel6/constantin.v"
  "$RTL/mini-chisel6/Difftest.v" "$RTL/mini-chisel6/SimTop.v"
)
INCS=(-I"$RTL/common" -I"$RTL/mini-chisel6")

stage_json() {
  mkdir -p "$OUT/ir/xs-obj"
  "$GUARD" 10 -- env VERILATOR_ROOT=/home/abc/verilator \
    /home/abc/verilator/bin/verilator_bin --json-only --no-timing \
    -Wno-fatal --top-module SimTop "${INCS[@]}" \
    +define+PRINTF_COND=0 +define+VERILATOR_5=1 \
    "${GEN_FILES[@]}" --Mdir "$OUT/ir/xs-obj"
}

stage_extract() {
  "$GUARD" 10 -- python3 "$ROOT/ir/extract.py" \
    "$OUT/ir/xs-obj/VSimTop.tree.json" --top SimTop --clock clock \
    --reset reset --dpi-const "$OUT/ir/xs.dpi-const.json" \
    --ext-ram-depth 134217728 --tolerate-unsupported \
    --out "$OUT/ir/xs2.ir.json" --stats-out "$OUT/ir/xs2.stats.json"
}

stage_eir() {
  "$GUARD" 10 -- python3 -m gen.eir.build --ir "$OUT/ir/xs2.ir.json" \
    --out "$OUT/eir/xs.eir.json" --policy cost
}

stage_group() {
  "$GUARD" 10 -- python3 -m gen.eir.group --eir "$OUT/eir/xs.eir.json" \
    --out "$OUT/eir/xs.groups.g192.json" --cap 35 --cap-ops 192 \
    --json-report "$OUT/eir/xs.groups.g192.report.json"
}

stage_codegen() {
  "$GUARD" 10 -- python3 -m gen.eir.codegen --eir "$OUT/eir/xs.eir.json" \
    --groups "$OUT/eir/xs.groups.g192.json" --cap 192 --out "$OUT/model-xs" \
    --dirty-regs --activation=maskor --lazy-pre --commit-changed --ext-mem
}

stage_build() {
  "$GUARD" 10 -- clang++ -O1 -std=c++17 -fbracket-depth=100000 \
    -I "$OUT/model-xs" "$OUT/model-xs/model.cpp" "$ROOT/bench/xs_main.cpp" \
    -o "$OUT/model-xs/xs"
}

stage_ref() {
  mkdir -p "$OUT/vxs"
  "$GUARD" 10 -- env VERILATOR_ROOT=/home/abc/verilator \
    /home/abc/verilator/bin/verilator --cc --exe --build --timing -j 2 \
    -Wno-fatal --quiet-stats --top-module SimTop --Mdir "$OUT/vxs" \
    -CFLAGS "-O2" "${INCS[@]}" +define+PRINTF_COND=0 +define+VERILATOR_5=1 \
    "${GEN_FILES[@]}" "$ROOT/bench/xs_verilator_main.cpp" -o xsv
}

stage_run_prefix() {
  "$GUARD" 6 -- "$OUT/model-xs/xs" "$IMAGE" 200000 \
    --uart-out "$OUT/xs-prefix.uart"
}

stage_run_full() {
  "$GUARD" 6 -- "$OUT/model-xs/xs" "$IMAGE" 293571 \
    --uart-out "$OUT/xs-full.uart"
}

for s in "$@"; do "stage_$s"; done
