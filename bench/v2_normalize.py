#!/usr/bin/env python3
"""Apply the V2-N normalization passes to the frozen EIR.

    python3 bench/v2_normalize.py --out /tmp/opencode/v2/norm.eir.json \
        --case-min-len 8

Read-only with respect to `out/`; writes only to --out.  Prints pass stats and
the before/after F/M so G1 can be checked without building a model.
"""

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from gen.v2 import passes  # noqa: E402


def tree_ops(t):
    if not isinstance(t, dict) or "node" in t or "const" in t:
        return 0
    n = 1 + sum(tree_ops(a) for a in t.get("args", ()))
    if t.get("op") == "v2_table":
        n += tree_ops(t.get("default"))
    return n


def census(eir):
    f = 0
    for n in eir["nodes"]:
        f += tree_ops(n.get("expr"))
    for s in eir["sinks"]:
        for k in ("addr", "data", "enable"):
            f += tree_ops(s.get(k))
        for a in s.get("args", ()) or ():
            f += tree_ops(a)
    return f, len(eir["nodes"]) + len(eir["sinks"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--eir", default="out/eir/npc.eir.json")
    ap.add_argument("--out", required=True)
    ap.add_argument("--passes", default="ext-fold,case")
    ap.add_argument("--case-min-len", type=int, default=8)
    ap.add_argument("--case-max-width", type=int, default=64)
    args = ap.parse_args()

    with open(args.eir) as f:
        eir = json.load(f)
    f0, m0 = census(eir)
    want = set(p for p in args.passes.split(",") if p)
    stats = {}
    if "ext-fold" in want:
        stats["ext_fold"] = passes.ext_fold(eir)
    if "case" in want:
        stats["case"] = passes.case_switches(
            eir, min_len=args.case_min_len, max_width=args.case_max_width)
    f1, m1 = census(eir)
    out = dict(stats)
    out["F"] = {"before": f0, "after": f1,
                "reduction_pct": round(100.0 * (f0 - f1) / f0, 2)}
    out["M"] = {"before": m0, "after": m1}
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(eir, f)
    print(json.dumps(out, indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
