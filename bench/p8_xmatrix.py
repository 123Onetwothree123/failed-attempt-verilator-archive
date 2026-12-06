#!/usr/bin/env python3
"""Summarize the P8 clang-PGO cross-image matrix (train x test)."""
import json
import sys

TESTS = ["A", "B", "C"]
NAMES = ["trainA", "trainB", "trainC"]
rows = {}
for test in TESTS:
    d = json.load(open("bench/results/p8/x-%s/ab.json" % test))
    base = d["plain"]["median_s"]
    rows[test] = {"plain": base, "ok": d["plain"]["all_ok"]}
    for name in NAMES:
        rows[test][name] = d[name]["median_s"]
        rows[test][name + "_gain"] = base / d[name]["median_s"]
        rows[test][name + "_ok"] = d[name]["all_ok"]
print("plain medians:", {t: round(rows[t]["plain"], 4) for t in TESTS})
print("train\\test   " + "".join("%16s" % t for t in TESTS))
for name in NAMES:
    cells = []
    for t in TESTS:
        cells.append("%9.4f (%5.1f%%)"
                     % (rows[t][name], 100 * (rows[t][name + "_gain"] - 1)))
    print("%-12s" % name + "".join("%18s" % c for c in cells))
print("all_ok:", all(rows[t][n + "_ok"] for t in TESTS
                    for n in NAMES))
if len(sys.argv) > 1:
    print("gains json:", json.dumps(
        {t: {n: round(rows[t][n + "_gain"], 4) for n in NAMES}
         for t in TESTS}))
