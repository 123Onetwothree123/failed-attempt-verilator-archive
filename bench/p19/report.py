#!/usr/bin/env python3
"""Summarize the P19 design-suite results into P19-MATRIX.md."""

from __future__ import annotations

import json
import sys
from pathlib import Path

RESULTS = Path("bench/results/p19")

CROSS_NAMES = {
    "A": (),
    "B": tuple("cfg_bus%d" % i for i in range(8)),
    "Brc": tuple("cfg_bus%d" % i for i in range(8)),
    "C": tuple("out%d" % i for i in range(7)),
    "D": ("bus_bus",),
    "Drc": ("bus_bus",),
    "F": (),
}


def cross_activity(entry, design):
    names = entry.get("verify", {}).get("1", {}).get("names")
    pchanges = entry.get("verify", {}).get("1", {}).get("pchanges")
    if not names or not pchanges:
        return 0.0
    names = names.split(",")
    counts = [int(x) for x in pchanges.split(",")]
    by_name = dict(zip(names, counts))
    want = [n for n in CROSS_NAMES.get(design, ()) if n in by_name]
    if not want:
        return 0.0
    cycles = entry.get("verify", {}).get("1", {}).get("cycles", 20000)
    return max(by_name[n] for n in want) / cycles


def design_row(design, entry):
    summary = entry.get("summary", {})
    masks = entry.get("masks") or {}
    meta = entry.get("meta", {})
    cross = meta.get("cross", {})

    def speed(t):
        return summary.get(str(t), {}).get("speedup")

    def rss_mb(t):
        return round(summary.get(str(t), {}).get("rss_kb", 0) / 1024.0, 1)

    slice4 = masks.get("slice", {}).get("4", {})
    slice8 = masks.get("slice", {}).get("8", {})
    cross4 = cross.get("4", {})
    return {
        "design": design,
        "wall_t1": summary.get("1", {}).get("wall_s"),
        "speedup_t2": speed(2),
        "speedup_t4": speed(4),
        "speedup_t8": speed(8),
        "cross_fields_t4": cross4.get("cross_fields", 0 if design == "A"
                                      else None),
        "cross_pairs_t4": cross4.get("cross_pairs", 0 if design == "A"
                                     else None),
        "cross_activity": cross_activity(entry, design),
        "activity_rate": masks.get("activity_rate"),
        "busiest_t4": slice4.get("busiest_share_mean"),
        "busiest_t4_p90": slice4.get("busiest_share_p90"),
        "busiest_t8": slice8.get("busiest_share_mean"),
        "rss_mb": rss_mb(4),
        "checksum": summary.get("1", {}).get("checksum"),
        "text_kb": round((summary.get("1", {}).get("text_bytes") or 0)
                         / 1024.0, 1),
    }


def fmt(value, spec=".3f", suffix=""):
    if value is None:
        return "-"
    return format(value, spec) + suffix


def main():
    order = ["A", "B", "Brc", "C", "D", "Drc", "F"]
    rows = []
    entries = []
    for design in order:
        path = RESULTS / ("%s.json" % design)
        if not path.exists():
            continue
        entry = json.loads(path.read_text())
        entries.append(entry)
        rows.append(design_row(design, entry))
    peak_rss_kb = max((e.get("peak_rss_kb") or 0) for e in entries)
    min_avail = min((e.get("min_avail_gb") or 99.0) for e in entries)

    lines = [
        "# P19 matrix",
        "",
        "Synthetic design suite.  Speedup is median wall vs T=1, 100k cycles, "
        "3 interleaved rounds on cores 14/20/21/22 (T=8 adds 16,19,3,4), with "
        "idle checks and retries on the shared host.  `cross act` is the "
        "fraction of cycles a cross-partition observer changed; `act` is mean "
        "active ops / static ops; `busy4` is mean `max slice work / total "
        "work` at T=4.",
        "",
        "| design | T=1 wall s | T=2 | T=4 | T=8 | cross fields T=4 | "
        "cross act | act | busy4 | busy4 p90 | busy8 | RSS MB |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            "| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |"
            % (row["design"], fmt(row["wall_t1"], ".4f"),
               fmt(row["speedup_t2"], ".2f", "x"),
               fmt(row["speedup_t4"], ".2f", "x"),
               fmt(row["speedup_t8"], ".2f", "x"),
               fmt(row["cross_fields_t4"], "d"),
               fmt(100.0 * row["cross_activity"], ".2f", "%")
               if row["cross_activity"] is not None else "-",
               fmt(100.0 * row["activity_rate"], ".1f", "%")
               if row["activity_rate"] is not None else "-",
               fmt(row["busiest_t4"], ".3f"),
               fmt(row["busiest_t4_p90"], ".3f"),
               fmt(row["busiest_t8"], ".3f"),
               fmt(row["rss_mb"], ".1f")))
    lines += [
        "",
        "Peak RSS across the suite: %s MB.  Minimum available memory: %s GB."
        % (fmt(peak_rss_kb / 1024.0, ".1f"), fmt(min_avail, ".1f")),
        "",
    ]
    Path("P19-MATRIX.md").write_text("\n".join(lines))
    (RESULTS / "matrix.json").write_text(
        json.dumps(rows, indent=1, sort_keys=True) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
