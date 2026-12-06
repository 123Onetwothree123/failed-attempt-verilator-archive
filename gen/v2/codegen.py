#!/usr/bin/env python3
"""v2 codegen entry (design skeleton).

    python3 -m gen.v2.codegen --eir out/eir/npc.eir.json \
        --groups out/eir/npc.groups.g192.json --out /tmp/v2model \
        --passes ext-fold,case,lazy-arm --mode ungated

Refuses to run until ``gen/v2/pipeline.py`` is implemented.  The v1 entry
(``python3 -m gen.eir.codegen``) remains the only product generator.
"""

import argparse
import sys

from . import pipeline


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--eir", required=True)
    ap.add_argument("--groups", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--passes", default="")
    ap.add_argument("--mode", choices=("gated", "ungated"), default="gated")
    ap.add_argument("--case-min-len", type=int, default=8)
    ap.add_argument("--plan-out", default=None)
    args = ap.parse_args(argv)

    passes = tuple(p for p in args.passes.split(",") if p)
    try:
        p = pipeline.run(args.eir, args.groups, args.out, passes=passes,
                         mode=args.mode, case_min_len=args.case_min_len)
    except NotImplementedError as exc:
        print("v2 codegen is not implemented: %s" % exc, file=sys.stderr)
        return 2
    if args.plan_out:
        import json
        with open(args.plan_out, "w") as f:
            json.dump(p, f, indent=1, sort_keys=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
