#!/usr/bin/env python3
"""P18: round-robin prefix timing of many binaries in one locked session."""

import argparse
import fcntl
import hashlib
import json
import resource
import statistics
import subprocess
import time
from pathlib import Path

PREFIX = "1d40202d1791457795e3ffd1ff5e82b6b098ff2a4866deb779746780a0d6f274"
IMAGE = ("/home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/"
         "build/microbench-riscv64gc-npc.bin")
LOCK = "/home/abc/gsim-probe/bench.lock"


def run(binary, cpu, cycles):
    uart = "/tmp/p18rr.uart"
    cmd = ["taskset", "-c", cpu, binary, IMAGE, str(cycles),
           "--uart-out", uart]
    b = resource.getrusage(resource.RUSAGE_CHILDREN)
    t0 = time.monotonic()
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       text=True, timeout=900)
    wall = time.monotonic() - t0
    a = resource.getrusage(resource.RUSAGE_CHILDREN)
    user = (a.ru_utime - b.ru_utime) + (a.ru_stime - b.ru_stime)
    sha = hashlib.sha256(open(uart, "rb").read()).hexdigest()
    ok = sha == PREFIX
    return {"wall": wall, "user": user, "ratio": wall / user if user else 99,
            "ok": ok, "sha": sha, "err": p.stderr[-300:]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--binary", action="append", required=True,
                    help="name=path")
    ap.add_argument("--rounds", type=int, default=5)
    ap.add_argument("--cpu", default="12")
    ap.add_argument("--cycles", type=int, default=200000)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    bins = []
    for spec in args.binary:
        name, _, path = spec.partition("=")
        bins.append((name, path))
    res = {name: [] for name, _ in bins}
    with open(LOCK, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            for r in range(args.rounds):
                for name, path in bins:
                    x = run(path, args.cpu, args.cycles)
                    if x["ok"] and x["ratio"] < 1.15:
                        res[name].append(x["wall"])
                    print("r%d %-8s %.4f (%.3f) %s"
                          % (r, name, x["wall"], x["ratio"],
                             "OK" if x["ok"] else "BADUART"))
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)
    med = {n: statistics.median(v) if v else None for n, v in res.items()}
    base = med.get("base")
    out = {"median": med,
           "speedup_vs_base": {n: (base / v if v and base else None)
                               for n, v in med.items()},
           "rounds": res}
    json.dump(out, open(args.out / "rr.json", "w"), indent=1)
    for n, v in sorted(med.items(), key=lambda kv: kv[1] or 9):
        print("%-10s %.4f  %s" % (n, v, ("%.4fx" % out["speedup_vs_base"][n])
                                   if v else ""))


if __name__ == "__main__":
    main()
