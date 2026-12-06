#!/usr/bin/env python3
"""Smoke test for the v2 interface skeleton.

Checks that the artifacts the design depends on exist and load, and that the
unimplemented entry points fail loudly instead of silently generating a model.
Run from the worktree root:

    python3 tests/v2_smoke.py
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from gen.v2 import pipeline  # noqa: E402

EIR = os.path.join(ROOT, "out/eir/npc.eir.json")
GROUPS = os.path.join(ROOT, "out/eir/npc.groups.g192.json")
CENSUS = os.path.join(ROOT, "bench/results/v2/census.json")
CASES = os.path.join(ROOT, "bench/results/v2/case.json")


def main():
    failures = []
    for path in (EIR, GROUPS, CENSUS, CASES):
        if not os.path.exists(path):
            failures.append("missing %s" % path)
    if failures:
        print("FAIL: " + "; ".join(failures))
        return 1

    with open(EIR) as f:
        eir = json.load(f)
    with open(GROUPS) as f:
        groups = json.load(f)
    with open(CENSUS) as f:
        census = json.load(f)
    with open(CASES) as f:
        cases = json.load(f)

    assert eir["format"] == "gsim-sv-eir"
    assert eir["version"] == 1
    assert groups["format"] == "gsim-sv-eir-groups"
    assert len(groups["groups"]) == 795
    assert census["structure"]["fields"] > 0
    assert cases["chains"] > 0

    for fn, name in ((pipeline.normalize, "normalize"),
                     (pipeline.plan, "plan"),
                     (pipeline.emit, "emit")):
        try:
            if name == "normalize":
                fn(eir)
            elif name == "plan":
                fn(eir, groups)
            else:
                fn(eir, {}, "/tmp/never")
        except NotImplementedError:
            pass
        else:
            failures.append("%s() should be NotImplemented" % name)

    if failures:
        print("FAIL: " + "; ".join(failures))
        return 1
    print("PASS: v2 skeleton and inputs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
