#!/usr/bin/env python3
"""Summarize GSIM_BITMISS dumps: totals, top skipped groups, top missed fields."""

import argparse
import json


def load(path):
    totals = {}
    groups = []
    fields = []
    with open(path, "r") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line:
                continue
            parts = line.split()
            head = parts[0]
            if head.startswith("cycles="):
                for p in parts:
                    k, v = p.split("=", 1)
                    totals[k] = int(v)
            elif head == "GROUP":
                rec = {}
                for p in parts[1:]:
                    if "=" not in p:
                        continue
                    k, v = p.split("=", 1)
                    if k == "label":
                        rec[k] = v
                    else:
                        rec[k] = int(v)
                groups.append(rec)
            elif head == "FIELD":
                rec = {}
                name = None
                for i, p in enumerate(parts[1:]):
                    if p.startswith("name="):
                        name = " ".join(parts[1 + i:])[5:]
                        break
                    k, v = p.split("=", 1)
                    rec[k] = int(v)
                rec["name"] = name or ""
                fields.append(rec)
    return totals, groups, fields


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump", required=True)
    ap.add_argument("--a", type=float, default=20513.8)
    ap.add_argument("--top", type=int, default=20)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    totals, groups, fields = load(args.dump)
    cycles = totals.get("cycles", 0)
    skip_ops = totals.get("skip_ops", 0)
    skip_entries = totals.get("skip_entries", 0)
    edge_misses = totals.get("edge_misses", 0)
    edge_ops = totals.get("edge_miss_ops", 0)
    result = {
        "cycles": cycles,
        "a_ops_per_cycle": args.a,
        "edge_misses": edge_misses,
        "edge_miss_ops": edge_ops,
        "edge_miss_ops_per_cycle": edge_ops / cycles if cycles else 0,
        "edge_miss_pct_a": 100.0 * edge_ops / cycles / args.a
        if cycles and args.a else 0,
        "group_skip_entries": skip_entries,
        "group_skip_ops": skip_ops,
        "group_skip_entries_per_cycle": skip_entries / cycles if cycles else 0,
        "group_skip_ops_per_cycle": skip_ops / cycles if cycles else 0,
        "group_skip_pct_a": 100.0 * skip_ops / cycles / args.a
        if cycles and args.a else 0,
    }
    top_groups = sorted(groups, key=lambda r: -r.get("skip_ops", 0))[:args.top]
    top_fields = sorted(fields, key=lambda r: -r.get("misses", 0))[:args.top]
    result["top_groups"] = top_groups
    result["top_fields"] = top_fields
    text = json.dumps(result, indent=1)
    if args.out:
        with open(args.out, "w") as f:
            f.write(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
