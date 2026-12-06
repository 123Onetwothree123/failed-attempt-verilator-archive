#!/usr/bin/env python3
"""P17 regression check for loop/part-select memory writes.

Chisel emits SRAM writes as
  for (i=0;i<2;i++) if (wmask[i]) ram[addr][i*256 +: 256] <= wdata[i*256 +: 256];
The extractor must unroll the constant loop, resolve the part-select and emit
mem_write sinks with byte/bit masks. Before P17 it dropped them, leaving every
I/D/L2 cache array read-only.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "out", "p17-repro")


def run(sv, top, ir):
    os.makedirs(OUT, exist_ok=True)
    subprocess.run(
        [sys.executable, os.path.join(ROOT, "ir", "extract.py"),
         "--verilator-json", "--top", top, sv,
         "--outdir", os.path.join(OUT, "obj"),
         "--out", ir, "--stats-out", ir + ".stats"],
        check=True, stdout=subprocess.DEVNULL)


def main():
    ir = os.path.join(OUT, "loop_mem.ir.json")
    run(os.path.join(ROOT, "tests", "p17", "loop_mem.sv"), "t", ir)
    obj = json.load(open(ir))
    writes = [o for o in obj["ops"] if o["op"] == "mem_write"]
    assert len(writes) == 2, "expected two half-word writes, got %d" % len(writes)
    assert all("mask" in w for w in writes), "part writes need masks"
    assert not [u for u in obj["stats"]["unsupported"] if "LOOP" in u], \
        obj["stats"]["unsupported"]
    print("PASS loop_mem: %d masked mem_write sinks" % len(writes))


if __name__ == "__main__":
    main()
