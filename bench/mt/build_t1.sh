#!/usr/bin/env bash
# Build the frozen T=1 reference: Stage 4b maskor + g192 groups, plain -O3.
#
#   bench/mt/build_t1.sh
#
# Writes out/mt/model_t1, out/mt/npc_t1 and bench/results/mt/t1.build.meta.
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
LOCK=/home/abc/gsim-probe/build.lock
CPUS=${BUILD_CPUS:-3,4,5}
MODEL=${T1_MODEL_DIR:-$ROOT/out/mt/model_t1}
BIN=${T1_BINARY:-$ROOT/out/mt/npc_t1}
RES=$ROOT/bench/results/mt
EIR=${T1_EIR:-$ROOT/out/eir/npc.eir.json}
GROUPS_FILE=${T1_GROUPS:-$ROOT/out/eir/npc.groups.g192.json}

mkdir -p "$MODEL" "$(dirname "$BIN")" "$RES"

flock "$LOCK" taskset -c "$CPUS" python3 -m gen.eir.codegen \
  --eir "$EIR" --groups "$GROUPS_FILE" --cap 192 \
  --activation maskor --dirty-regs --out "$MODEL" > "$MODEL.stats.log"

flock "$LOCK" taskset -c "$CPUS" g++ -O3 -std=c++17 -I "$MODEL" \
  "$MODEL/model.cpp" "$ROOT/bench/npc_main.cpp" -o "$BIN"

{
  echo "model=$MODEL"
  echo "model_cpp_sha256=$(sha256sum "$MODEL/model.cpp" | cut -d' ' -f1)"
  echo "model_h_sha256=$(sha256sum "$MODEL/model.h" | cut -d' ' -f1)"
  echo "stats_sha256=$(sha256sum "$MODEL/stats.json" | cut -d' ' -f1)"
  echo "binary=$BIN"
  echo "binary_sha256=$(sha256sum "$BIN" | cut -d' ' -f1)"
  echo "text_bytes=$(size "$BIN" | tail -1 | awk '{print $1}')"
  echo "groups=$(python3 -c "import json;print(json.load(open('$MODEL/stats.json'))['groups'])")"
  echo "eir=$EIR"
  echo "eir_sha256=$(sha256sum "$EIR" | cut -d' ' -f1)"
  echo "groups_file=$GROUPS_FILE"
  echo "groups_sha256=$(sha256sum "$GROUPS_FILE" | cut -d' ' -f1)"
  echo "flags=-O3 -std=c++17"
  echo "generator=--cap 192 --activation maskor --dirty-regs"
} > "$RES/t1.build.meta"

cat "$RES/t1.build.meta"
