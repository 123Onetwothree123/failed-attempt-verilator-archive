#!/usr/bin/env bash
# P8-A cross-image clang PGO matrix: train on the 200k prefix of A/B/C,
# build one -march=x86-64-v3 PGO binary per training image.
#
#   bench/p8_xpgo.sh
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
LOCK=/home/abc/gsim-probe/build.lock
BENCH_LOCK=/home/abc/gsim-probe/bench.lock
CPU=${BUILD_CPUS:-13,14}
MODEL=${P8_MODEL:-$ROOT/out/p8/base}
OUT=${P8_XPGO:-$ROOT/out/p8/xpgo}
BIN=$OUT/bin
A=${P8_A:-/home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin}
B=${P8_B:-$ROOT/bench/data/microbench_variant_test4x.bin}
C=${P8_C:-$ROOT/bench/data/coremark5-riscv64gc-npc.bin}
mkdir -p "$BIN" "$OUT"

flock "$LOCK" taskset -c "$CPU" clang++ -O3 -std=c++17 \
  -fprofile-instr-generate="$OUT/c.profraw" -I "$MODEL" \
  "$MODEL/model.cpp" "$ROOT/bench/npc_main.cpp" -o "$BIN/pgogen"

for tag in A B C; do
  case $tag in A) IMG=$A;; B) IMG=$B;; C) IMG=$C;; esac
  flock "$BENCH_LOCK" taskset -c "$CPU" \
    "$BIN/pgogen" "$IMG" 200000 --uart-out "$OUT/train_$tag.uart" \
    > "$OUT/train_$tag.log" 2>&1
  mv "$OUT/c.profraw" "$OUT/c_$tag.profraw"
  llvm-profdata merge -o "$OUT/c_$tag.profdata" "$OUT/c_$tag.profraw"
  flock "$LOCK" taskset -c "$CPU" clang++ -O3 -std=c++17 \
    -march=x86-64-v3 -fprofile-instr-use="$OUT/c_$tag.profdata" \
    -I "$MODEL" "$MODEL/model.cpp" "$ROOT/bench/npc_main.cpp" \
    -o "$BIN/pgo_v3_$tag"
  printf 'train %s -> %s (%d B .text)\n' "$tag" "$BIN/pgo_v3_$tag" \
    "$(size -A "$BIN/pgo_v3_$tag" | awk '$1==".text"{print $2}')"
done
