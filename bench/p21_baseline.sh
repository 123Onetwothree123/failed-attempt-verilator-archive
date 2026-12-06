#!/bin/bash
# P21: Verilator and GSIM baselines for the ready-to-run Rocket microbench.
#
# Uses the GSIM tree read-only as a benchmark input (same RTL + same image as
# GSIM), and keeps every build artifact under WORK.  Run as:
#
#   bench/p21_baseline.sh
#
# Environment:
#   GSIM   GSIM source tree        (default /home/abc/xiangshan-gsim-bench/gsim)
#   WORK   artifact directory      (default /home/abc/p21-work)
#   PROBE  lock/memguard directory (default /home/abc/gsim-probe)
#   RUNS   timed repetitions       (default 3)
#
# Notes:
#   * /usr/bin/time is not installed here, so every make invocation gets
#     TIME= (the GSIM Makefile otherwise fails with "No such file").
#   * The GSIM harness stops at CYCLE_MAX_PERF only when PERF or PERF_CYCLE is
#     defined, and only at a progress checkpoint.  Passing
#     -DPERF_CYCLE -DCYCLE_MAX_SIM=2000000 makes both simulators stop at
#     exactly 2,000,000 cycles (CYCLE_MAX_SIM/100 = 20,000-cycle checkpoints).
#   * The GSIM working tree in this environment has a pre-existing local
#     Makefile edit that compiles MODE=0 at -O1 (upstream: -O3).  This script
#     runs both: the tree default (-O1) and -O3 via PGO_CFLAGS=-O3.

set -euo pipefail

GSIM=${GSIM:-/home/abc/xiangshan-gsim-bench/gsim}
WORK=${WORK:-/home/abc/p21-work}
PROBE=${PROBE:-/home/abc/gsim-probe}
RUNS=${RUNS:-3}
IMAGE=ready-to-run/bin/microbench-rocket.bin
CYCLE_DEFS="-DPERF_CYCLE -DCYCLE_MAX_SIM=2000000"
VERI_FLAGS="-DVERILATOR $CYCLE_DEFS"
GSIM_FLAGS="-DGSIM $CYCLE_DEFS"
COMMON="dutName=rocket NAME=TestHarness TIME="
LOGS=$WORK/logs
mkdir -p "$LOGS"

run_locked() { # LOCK MIN_GB command...
  local lock=$1 min=$2
  shift 2
  flock -w 3600 "$lock" "$PROBE/memguard.sh" "$min" -- "$@"
}

timed() { # LOG command...
  local log=$1
  shift
  local t0 t1 rc
  t0=$(date +%s.%N)
  set +e
  "$@" >"$log" 2>&1
  rc=$?
  set -e
  t1=$(date +%s.%N)
  awk -v a="$t0" -v b="$t1" -v r="$rc" \
    'BEGIN{printf "exit=%d wall=%.3f\n", r, b-a}' | tee -a "$log"
  return $rc
}

build_veri() { # BUILD_DIR OPT
  local dir=$1 opt=$2
  timed "$LOGS/veri-gen-$opt.log" \
    run_locked "$PROBE/build.lock" 10 \
    make -C "$GSIM" -j2 compile-veri $COMMON BUILD_DIR="$dir" \
    MODE_FLAGS="$VERI_FLAGS"
  if [ "$opt" = O1 ]; then
    timed "$LOGS/veri-build-$opt.log" \
      run_locked "$PROBE/build.lock" 10 \
      make -C "$GSIM" -j2 "$dir/rocket/VTestHarness" $COMMON BUILD_DIR="$dir" \
      CXX=clang++ MODE_FLAGS="$VERI_FLAGS"
  else
    # The Makefile recipe hardcodes OPT_FAST=-O1, so drive the generated
    # Verilator makefile directly with the same command and -O3.
    timed "$LOGS/veri-build-$opt.log" \
      run_locked "$PROBE/build.lock" 10 \
      make -j2 OPT_FAST="-O3" CXX=clang++ -s -C "$dir/rocket/verilator" \
      -f "$dir/rocket/verilator/VTestHarness.mk"
    ln -sf "$dir/rocket/verilator/VTestHarness" "$dir/rocket/VTestHarness"
  fi
}

build_gsim() { # BUILD_DIR OPT
  local dir=$1 opt=$2 extra=()
  [ "$opt" = O3 ] && extra=(PGO_CFLAGS=-O3)
  timed "$LOGS/gsim-build-$opt.log" \
    run_locked "$PROBE/build.lock" 10 \
    make -C "$GSIM" -j2 build-gsim BUILD_DIR="$dir"
  timed "$LOGS/gsim-gen-$opt.log" \
    run_locked "$PROBE/build.lock" 10 \
    make -C "$GSIM" compile -j2 $COMMON BUILD_DIR="$dir" MODE=0
  timed "$LOGS/gsim-build-emu-$opt.log" \
    run_locked "$PROBE/build.lock" 10 \
    make -C "$GSIM" build-emu -j2 $COMMON BUILD_DIR="$dir" MODE=0 \
    "${extra[@]}" MODE_FLAGS="$GSIM_FLAGS"
}

run_veri() { # BUILD_DIR TAG
  local dir=$1 tag=$2 r
  for ((r = 1; r <= RUNS; r++)); do
    timed "$LOGS/veri-run-$tag-r$r.log" \
      run_locked "$PROBE/bench.lock" 6 \
      taskset -c 0 make -C "$GSIM" run-veri $COMMON BUILD_DIR="$dir" \
      mainargs="$IMAGE" MODE_FLAGS="$VERI_FLAGS"
  done
}

run_gsim() { # BUILD_DIR TAG
  local dir=$1 tag=$2 r
  for ((r = 1; r <= RUNS; r++)); do
    timed "$LOGS/gsim-run-$tag-r$r.log" \
      run_locked "$PROBE/bench.lock" 6 \
      taskset -c 0 make -C "$GSIM" run $COMMON BUILD_DIR="$dir" MODE=0 \
      mainargs="$IMAGE" MODE_FLAGS="$GSIM_FLAGS"
  done
}

build_veri "$WORK/veri"    O1
build_veri "$WORK/veri-o3" O3
build_gsim "$WORK/gsim"    O1
build_gsim "$WORK/gsim-o3" O3

run_veri "$WORK/veri"    O1
run_veri "$WORK/veri-o3" O3
run_gsim "$WORK/gsim"    O1
run_gsim "$WORK/gsim-o3" O3

# Pure design output (both simulators print it on stderr; the harness progress
# lines are the only interleaved text).  Compare after removing progress.
for side in veri gsim; do
  perl -pe 's/cycles \d+ \(\d+ ms, \d+ per sec\) simulation process [\d.]+% \n//g' \
    "$LOGS/$side-run-O3-r1.log" > "$LOGS/$side-design.txt" 2>/dev/null || true
done
