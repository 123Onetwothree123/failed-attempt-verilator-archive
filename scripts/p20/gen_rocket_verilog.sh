#!/usr/bin/env bash
# P20 M0: elaborate original Rocket Chip and emit Verilog.
#
# Tested configuration:
#   top    = freechips.rocketchip.system.TestHarness
#   config = freechips.rocketchip.system.DefaultSmallConfig
#
# The canonical upstream target is (mill 0.11.x, from the rocket-chip root):
#   mill -i 'emulator[freechips.rocketchip.system.TestHarness,freechips.rocketchip.system.DefaultSmallConfig].mfccompiler.compile'
# Despite the "verilog" name in rocket-chip/Makefile, mfccompiler.compile only
# runs firtool; the C++ emulator is built by emulator[...].verilator.elf.
#
# On this host the mill 0.11.13 bootstrap download was too slow, so this script
# uses the classes that ysyxSoC already compiled from the same, untouched
# rocket-chip tree (Chisel 7.0.0-M2).  See P20-M0-REPORT.md for the caveat.
#
# Environment overrides:
#   ROCKET_SRC   rocket-chip checkout           (default /home/abc/rocket-gen)
#   YSYX_SOC     ysyxSoC checkout with out/     (default /home/abc/ysyx-workbench/ysyxSoC)
#   OUT          output root                    (default $ROCKET_SRC/build)
#   TOP          full top class name
#   CONFIG       full config class name
#   FIRTOOL      firtool binary
#   JAVA         java binary
set -euo pipefail

ROCKET_SRC=${ROCKET_SRC:-/home/abc/rocket-gen}
YSYX_SOC=${YSYX_SOC:-/home/abc/ysyx-workbench/ysyxSoC}
OUT=${OUT:-$ROCKET_SRC/build}
TOP=${TOP:-freechips.rocketchip.system.TestHarness}
CONFIG=${CONFIG:-freechips.rocketchip.system.DefaultSmallConfig}
FIRTOOL=${FIRTOOL:-$YSYX_SOC/patch/firtool/firtool-1.105.0/bin/firtool}
JAVA=${JAVA:-/usr/lib/jvm/java-17-openjdk/bin/java}

TOP_MODULE=${TOP##*.}
ELAB=$OUT/elab
VDIR=$OUT/v
mkdir -p "$ELAB" "$VDIR"

# The harness reads ./bootrom/bootrom.img relative to the current directory.
cd "$ROCKET_SRC"

# Build a run classpath from mill's cached metadata: upstream module classes
# plus the top module's own classes and resources (the FIRRTL blackboxes).
CP=$(python3 - "$YSYX_SOC" <<'PY'
import json, os, sys
root = sys.argv[1]
out = os.path.join(root, "out", "rocketchip")
deps = json.load(open(os.path.join(out, "compileClasspath.json")))["value"]
cp = [os.path.join(out, "compile.dest", "classes"),
      os.path.join(root, "rocket-chip", "src", "main", "resources")]
for entry in deps:
    path = entry.split(":", 3)[-1] if entry.startswith(("qref:", "ref:")) else entry
    if os.path.exists(path):
        cp.append(path)
print(":".join(cp))
PY
)

"$JAVA" -Xmx8g -XX:MaxMetaspaceSize=1g -cp "$CP" \
  freechips.rocketchip.diplomacy.Main \
  --dir "$ELAB" --top "$TOP" --config "$CONFIG"

# firtool flags follow mfccompiler.compile.  firtool >= 1.105 no longer accepts
# '-dedup' (dedup is the default); with an old firtool add '-dedup' back.
"$FIRTOOL" "$ELAB/$TOP_MODULE.fir" \
  --annotation-file="$ELAB/$TOP_MODULE.anno.json" \
  --disable-annotation-unknown -O=debug --split-verilog \
  --preserve-values=named \
  --output-annotation-file="$VDIR/mfc.anno.json" -o="$VDIR"

echo "Verilog: $VDIR ($(ls "$VDIR"/*.sv | wc -l) files)"
