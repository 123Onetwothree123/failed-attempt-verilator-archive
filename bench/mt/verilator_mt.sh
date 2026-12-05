#!/usr/bin/env bash
# Build and run Verilator MT variants of the ysyx NPC without touching the
# existing single-thread binary.
#
#   bench/mt/verilator_mt.sh build 2 4 8
#   bench/mt/verilator_mt.sh run 1 2 4 8 [rounds]
#
# Builds are isolated by overriding NPC_OBJ_DIR and BIN_NPC on the make command
# line; CONFIG_SIM_THREADS is a make override and is not part of the build
# signature, so without this override the MT build would overwrite the
# single-thread object/binary directory.
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
NPC=${NPC_REPO:-/home/abc/ysyx-workbench/npc}
OUT=$ROOT/out/mt/verilator
RES=$ROOT/bench/results/mt/verilator
LOCK=/home/abc/gsim-probe/build.lock
CPUS=${VERILATOR_CPUS:-3,4,5}
IMG=${NPC_IMAGE:-/home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/build/microbench-riscv64gc-npc.bin}
GOLDEN=0a299bbfbc1b5533f05cf5f1531d69ede36c1b5f8d940db8d5d1506207b76e5e
MIN_FREE_GIB=6

mkdir -p "$OUT" "$RES"

hash_file=$(ls -t "$NPC"/build/generated/config_hash.mk 2>/dev/null | head -1)
sig_file="$NPC/build/generated/build_signature.mk"
CONFIG_HASH=$(sed -n 's/^CONFIG_HASH := //p' "$hash_file")
BUILD_SIG=$(sed -n 's/^BUILD_SIGNATURE := //p' "$sig_file")
BASE="$NPC/build/$CONFIG_HASH/$BUILD_SIG"
ORIG="$BASE/ysyx_26030103_npc"

bin_for() { echo "$OUT/t$1/npc_t$1"; }

check_free() {
  local avail
  avail=$(free -g | awk '/^Mem:/ {print $7}')
  if [ "${avail:-0}" -lt "$MIN_FREE_GIB" ]; then
    echo "abort: only ${avail} GiB available" >&2
    exit 3
  fi
}

build_one() {
  local n=$1
  local dir="$OUT/t$n"
  local bin
  bin=$(bin_for "$n")
  check_free
  mkdir -p "$dir"
  rm -f "$bin"
  if [ ! -x "$ORIG" ]; then
    echo "missing reference binary $ORIG" >&2
    exit 2
  fi
  local before after
  before=$(sha256sum "$ORIG" | cut -d' ' -f1)
  echo "build T=$n -> $bin" | tee "$RES/t$n.build.log"
  set +e
  flock "$LOCK" taskset -c "$CPUS" make -C "$NPC" -j2 NPROC=2 \
    CONFIG_SIM_THREADS="$n" \
    NPC_OBJ_DIR="$dir/obj_dir_riscv32e_npc_SimTop" \
    BIN_NPC="$bin" "$bin" >> "$RES/t$n.build.log" 2>&1
  local rc=$?
  set -e
  after=$(sha256sum "$ORIG" | cut -d' ' -f1)
  if [ "$before" != "$after" ]; then
    echo "REFERENCE BINARY CHANGED: $ORIG" >&2
    exit 4
  fi
  if [ $rc -ne 0 ] || [ ! -x "$bin" ]; then
    echo "build T=$n FAILED rc=$rc (see $RES/t$n.build.log)" >&2
    exit $rc
  fi
  {
    echo "binary=$bin"
    echo "sha256=$(sha256sum "$bin" | cut -d' ' -f1)"
    echo "text_bytes=$(size "$bin" | tail -1 | awk '{print $1}')"
    echo "config_hash=$CONFIG_HASH"
    echo "build_signature=$BUILD_SIG"
    echo "original_unchanged=$after"
  } > "$RES/t$n.build.meta"
  tail -3 "$RES/t$n.build.log"
}

run_one() {
  local n=$1
  local rounds=${2:-3}
  local bin dir
  bin=$(bin_for "$n")
  dir="$OUT/t$n"
  if [ ! -x "$bin" ] && [ "$n" = "1" ] && [ -x "$ORIG" ]; then
    bin="$ORIG"
  fi
  check_free
  if [ ! -x "$bin" ]; then
    echo "missing $bin" >&2
    exit 2
  fi
  mkdir -p "$dir"
  : > "$RES/t$n.run.csv"
  echo "round,wall_s,user_s,sys_s,uart_sha256,uart_bytes,exit" >> "$RES/t$n.run.csv"
  local i
  for i in $(seq 1 "$rounds"); do
    local t0 t1 rc
    set +e
    TIMEFORMAT='%R %U %S'
    { time taskset -c "$CPUS" "$bin" "$IMG" > "$dir/round$i.stdout" 2> "$dir/round$i.uart"; } 2> "$dir/round$i.time"
    rc=$?
    set -e
    read -r wall user sys < "$dir/round$i.time"
    local sha bytes
    sha=$(sha256sum "$dir/round$i.uart" | cut -d' ' -f1)
    bytes=$(wc -c < "$dir/round$i.uart")
    echo "$i,$wall,$user,$sys,$sha,$bytes,$rc" >> "$RES/t$n.run.csv"
    echo "T=$n round=$i wall=$wall user=$user uart=$sha ($bytes B) rc=$rc"
  done
}

cmd=${1:-}
shift || true
case "$cmd" in
  build)
    for n in "$@"; do build_one "$n"; done
    ;;
  run)
    rounds=3
    if [ $# -gt 0 ] && [[ ${!#} =~ ^[0-9]+$ ]] && [ "$#" -gt 1 ]; then
      rounds=${!#}
      set -- "${@:1:$#-1}"
    fi
    for n in "$@"; do run_one "$n" "$rounds"; done
    ;;
  *)
    echo "usage: $0 build N... | run N... [rounds]" >&2
    exit 2
    ;;
esac
