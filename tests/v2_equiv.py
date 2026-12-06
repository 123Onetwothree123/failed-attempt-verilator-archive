#!/usr/bin/env python3
"""Flatten+interp equivalence for the V2-N normalization passes.

Every fixture is lowered back to the v1 EIR shape after the passes, then run
through `gen.interp` and compared with the original.  This is the guard against
the class of bug that made `gen/eir/opt.py` re-cut silently drop values.
"""

import copy
import glob
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(HERE, "eir_opt"))

import eir_ref  # noqa: E402
from gen.v2 import passes  # noqa: E402

E1 = "/home/abc/gsim-sv-proto-s2e1/out/eir/fixtures"


def fixtures():
    out = sorted(glob.glob(os.path.join(HERE, "eir_opt", "fixtures",
                                        "*.eir.json")))
    out += sorted(glob.glob(os.path.join(HERE, "eir_codegen", "fixtures",
                                         "*.eir.json")))
    if os.path.isdir(E1):
        out += sorted(glob.glob(os.path.join(E1, "*.eir.json")))
    return out


def main():
    failures = 0
    paths = fixtures()
    for path in paths:
        eir = eir_ref.load(path)
        out = copy.deepcopy(eir)
        passes.ext_fold(out)
        passes.case_switches(out, min_len=2)
        passes.lower_tables(out)
        eir_ref.validate(out)
        ok = eir_ref.compare_eir(os.path.basename(path), eir, out,
                                 cycles=25, seeds=(1, 2))
        print("%s %s" % ("PASS" if ok else "FAIL", os.path.basename(path)))
        if not ok:
            failures += 1
    print("RESULT %s failures=%d fixtures=%d"
          % ("PASS" if failures == 0 else "FAIL", failures, len(paths)))
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
