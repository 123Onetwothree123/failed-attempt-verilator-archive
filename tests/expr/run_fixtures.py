#!/usr/bin/env python3
"""Differential fixture runner for the N2 expression passes.

Applies ``patterns,bits`` to every ``tests/fixtures/*.ir.json`` and compares a
deterministic ``gen.interp`` trace of the original and optimized IR (outputs,
side effects, registers, memories).  With ``--npc`` it also runs a short
synthetic trace on ``out/stage0.ir.json``.
"""

import argparse
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from expr_common import check_differential, make_plan, report, ROOT  # noqa: E402
from gen import ir as ir_mod  # noqa: E402


def run_fixtures(cycles=12, seed=1):
    failures = 0
    paths = sorted(glob.glob(os.path.join(
        ROOT, "tests", "fixtures", "*.ir.json")))
    for path in paths:
        with open(path) as f:
            raw = json.load(f)
        actions = make_plan(ir_mod.IR(raw), cycles, seed)
        try:
            ok, detail = check_differential(raw, actions)
        except Exception as exc:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            ok, detail = False, "%s: %s" % (type(exc).__name__, exc)
        name = "fixture:" + os.path.basename(path)
        if not report(name, ok, detail):
            failures += 1
    return failures, len(paths)


def run_npc(path, cycles=3, seed=1):
    with open(path) as f:
        raw = json.load(f)
    actions = make_plan(ir_mod.IR(raw), cycles, seed)
    try:
        ok, detail = check_differential(raw, actions)
    except Exception as exc:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        ok, detail = False, "%s: %s" % (type(exc).__name__, exc)
    name = "npc-short-trace:" + os.path.basename(path)
    report(name, ok, detail)
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--cycles", type=int, default=12)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--npc")
    a = ap.parse_args(argv)
    failures, total = run_fixtures(a.cycles, a.seed)
    if a.npc:
        failures += run_npc(a.npc, 3, a.seed)
        total += 1
    print("RESULT %s failures=%d fixtures=%d"
          % ("PASS" if failures == 0 else "FAIL", failures, total))
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
