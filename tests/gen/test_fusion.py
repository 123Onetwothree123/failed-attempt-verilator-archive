#!/usr/bin/env python3
"""N3 codegen tests: value fusion and per-value wide specialization.

Fusion checks run on ``fusion_shared.ir.json``: op 3 feeds two mux arms and an
outside consumer, so it must stay materialized, while the single-use chain
(ops 4, 5, 7, 8, 9, 10) must be inlined. The same fixture is run off/on
against the reference interpreter. Wide checks assert that a 129-bit design
uses 3 lanes and a 1017-bit design uses 16.
"""

import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from gen import codegen, ir as ir_mod, run_synth

FIX = os.path.join(ROOT, "tests", "gen", "fusion_shared.ir.json")


def local_refs(text, oid):
    return len(re.findall(r"\bl%d\b" % oid, text))


def check_fusion():
    ir = ir_mod.load_ir(FIX)
    work = tempfile.mkdtemp(prefix="gsim-fusion-", dir="/tmp/opencode")
    codegen.generate(ir, work, cap=35)
    text = open(os.path.join(work, "model.cpp")).read()
    ok = True
    for oid in (3, 6):
        if local_refs(text, oid) < 2:
            print("FAIL fusion: shared op %d not materialized" % oid)
            ok = False
    for oid in (4, 5, 7, 8, 9, 10):
        if local_refs(text, oid) != 0:
            print("FAIL fusion: single-use op %d still has a local" % oid)
            ok = False
    if text.count("?") < 2:
        print("FAIL fusion: mux did not stay a conditional expression")
        ok = False
    for cap in (1, 35):
        good, _ = run_synth.run(FIX, cap, 40, 1)
        if not good:
            print("FAIL fusion semantics: cap %d" % cap)
            ok = False
    if ok:
        print("PASS fusion shared-value / lazy-mux")
    return ok


def check_wide():
    cases = [("wide_129.ir.json", 3), ("wide_1017.ir.json", 16)]
    ok = True
    for name, lanes in cases:
        path = os.path.join(ROOT, "tests", "fixtures", name)
        ir = ir_mod.load_ir(path)
        work = tempfile.mkdtemp(prefix="gsim-wide-", dir="/tmp/opencode")
        codegen.generate(ir, work, cap=35)
        text = open(os.path.join(work, "model.h")).read()
        want = "GsimWideT<%d>" % lanes
        if want not in text:
            print("FAIL wide: %s missing %s" % (name, want))
            ok = False
        if lanes != 16 and "GsimWideT<16>" in text:
            print("FAIL wide: %s pays 16 lanes" % name)
            ok = False
    if ok:
        print("PASS wide specialization by lane count")
    return ok


def main():
    ok = check_fusion()
    ok = check_wide() and ok
    print("RESULT %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
