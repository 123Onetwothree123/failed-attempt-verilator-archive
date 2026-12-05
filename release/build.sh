#!/usr/bin/env bash
# Reproducible release build for the GSIM-style NPC model.
#
# Default: clang++ -O3, P7 model (g192, maskor, lazy-pre, commit-changed).
# Backup: GCC -O3 plain, or GCC PGO trained on the first 200k cycles.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
OUT=${OUT:-$ROOT/out/release}
EIR=${EIR:-$ROOT/out/eir/npc.eir.json}
GROUP_FILE=${GROUP_FILE:-$ROOT/out/eir/npc.groups.g192.json}
MODEL=${MODEL:-$OUT/model}
MAIN=${MAIN:-$ROOT/bench/npc_main.cpp}
TRAIN_IMAGE=${TRAIN_IMAGE:-/home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin}
TRAIN_CYCLES=${TRAIN_CYCLES:-200000}
BUILD_LOCK=${BUILD_LOCK:-}
KIND=clang
CXX=clang++
FLAGS="-O3 -std=c++17"
REGEN=0

usage() {
  cat <<EOF
usage: $0 [--pgo|--gcc|--clang] [--regenerate] [--out DIR] [--model DIR]
  --pgo         GCC -O3 + profile-generate/train/profile-use (workload-specific)
  --gcc         GCC -O3 plain
  --clang       clang++ -O3 plain (default)
  --regenerate  rerun gen.eir.codegen even if MODEL/model.cpp exists
  --out DIR     output root (default: $OUT)
  --model DIR   model source directory (default: $OUT/model)
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --pgo) KIND=gcc-pgo; CXX=g++; shift ;;
    --gcc) KIND=gcc; CXX=g++; shift ;;
    --clang) KIND=clang; CXX=clang++; shift ;;
    --regenerate) REGEN=1; shift ;;
    --out) OUT=$2; MODEL=$2/model; shift 2 ;;
    --model) MODEL=$2; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
done

mkdir -p "$OUT"

locked() {
  if [ -n "$BUILD_LOCK" ]; then
    flock "$BUILD_LOCK" "$@"
  else
    "$@"
  fi
}

if [ "$REGEN" = 1 ] || [ ! -f "$MODEL/model.cpp" ]; then
  mkdir -p "$MODEL"
  (cd "$ROOT" && python3 -m gen.eir.codegen --eir "$EIR" --groups "$GROUP_FILE" \
    --cap 192 --out "$MODEL" --dirty-regs --activation=maskor --lazy-pre \
    --commit-changed)
fi

BIN=$OUT/npc
compile() {
  locked "$CXX" $FLAGS -I "$MODEL" "$MODEL/model.cpp" "$MAIN" -o "$BIN" "$@"
}

case "$KIND" in
  clang|gcc)
    compile
    ;;
  gcc-pgo)
    PROFILE=$OUT/pgo-profile
    rm -rf "$PROFILE"
    mkdir -p "$PROFILE"
    compile "-fprofile-generate=$PROFILE"
    # The training run is expected to stop at the cycle cap (exit 1).
    locked taskset -c "${TRAIN_CPU:-2}" "$BIN" "$TRAIN_IMAGE" \
      "$TRAIN_CYCLES" >/dev/null 2>&1 || true
    if ! find "$PROFILE" -name '*.gcda' -print -quit | grep -q .; then
      echo "PGO training produced no .gcda in $PROFILE" >&2
      exit 1
    fi
    compile "-fprofile-use=$PROFILE" -fprofile-correction
    ;;
esac

echo "built $BIN ($KIND, $("$CXX" --version | head -1))"
echo "  flags: $FLAGS"
if command -v size >/dev/null 2>&1; then
  size -A "$BIN" | awk '$1==".text"{print "  .text: "$2" B"}'
fi
sha256sum "$BIN"
