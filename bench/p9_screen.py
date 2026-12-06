#!/usr/bin/env python3
"""Interleaved isolated wall screen for P9 EIR models."""

import argparse
import fcntl
import hashlib
import json
import resource
import statistics
import subprocess
import time
from pathlib import Path

PREFIX_SHA = ("1d40202d1791457795e3ffd1ff5e82b6b098ff2a4866deb779746780"
              "a0d6f274")
FULL_SHA = ("0a299bbfbc1b5533f05cf5f1531d69ede36c1b5f8d940db8d5d1506207"
            "b76e5e")
IMAGE = ("/home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/"
         "build/microbench-riscv64gc-npc.bin")
LOCK = "/home/abc/gsim-probe/bench.lock"


def run(binary, cycles, cpu, outdir, tag):
    uart = outdir / ("%s.uart" % tag)
    cmd = ["taskset", "-c", str(cpu), str(binary), IMAGE]
    if cycles:
        cmd.append(str(cycles))
    cmd.extend(["--uart-out", str(uart)])
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    t0 = time.monotonic()
    proc = subprocess.run(cmd, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, timeout=900)
    wall = time.monotonic() - t0
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    user = (after.ru_utime - before.ru_utime) + \
           (after.ru_stime - before.ru_stime)
    data = uart.read_bytes() if uart.exists() else b""
    sha = hashlib.sha256(data).hexdigest()
    want = PREFIX_SHA if cycles else FULL_SHA
    ok = sha == want and (bool(cycles or "HIT GOOD TRAP" in
                               proc.stdout + proc.stderr))
    return {"tag": tag, "wall": wall, "user": user,
            "ratio": wall / user if user else 99.0, "ok": ok, "sha": sha}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", required=True,
                    help="comma list name=path_prefix")
    ap.add_argument("--baseline", default=None)
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--cycles", type=int, default=0)
    ap.add_argument("--cpu", default="15")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--contention-ratio", type=float, default=1.15)
    args = ap.parse_args()
    models = []
    for item in args.models.split(","):
        name, path = item.split("=", 1)
        models.append((name, Path(path) / "npc"))
    args.out.mkdir(parents=True, exist_ok=True)
    with open(LOCK, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            rows = {name: [] for name, _ in models}
            for r in range(args.rounds):
                for name, binary in models:
                    rec = run(binary, args.cycles, args.cpu, args.out,
                              "r%d-%s" % (r, name))
                    rows[name].append(rec)
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)
    summary = {}
    for name, recs in rows.items():
        walls = [x["wall"] for x in recs]
        summary[name] = {
            "median": statistics.median(walls), "min": min(walls),
            "max": max(walls),
            "user_median": statistics.median([x["user"] for x in recs]),
            "ratio_max": max(x["ratio"] for x in recs),
            "ok": all(x["ok"] for x in recs), "rounds": recs,
        }
    base = summary.get(args.baseline)
    for name in summary:
        if base:
            summary[name]["vs_base"] = (base["median"] /
                                        summary[name]["median"])
    result = {"summary": summary,
              "isolated": all(v["ratio_max"] < args.contention_ratio
                              for v in summary.values()),
              "all_ok": all(v["ok"] for v in summary.values())}
    with open(args.out / "screen.json", "w") as f:
        json.dump(result, f, indent=1)
    print("name median min max user ratio_max ok vs_base")
    for name, v in sorted(summary.items()):
        print("%-10s %.4f %.4f %.4f %.4f %.3f %s %.4f"
              % (name, v["median"], v["min"], v["max"], v["user_median"],
                 v["ratio_max"], v["ok"], v.get("vs_base", 0)))
    print("isolated", result["isolated"], "all_ok", result["all_ok"])
    return 0 if result["isolated"] and result["all_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
