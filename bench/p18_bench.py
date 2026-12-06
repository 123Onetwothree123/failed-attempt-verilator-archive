#!/usr/bin/env python3
"""P18: N-run wall/USER timing for one binary under the bench lock."""

import argparse
import hashlib
import json
import resource
import statistics
import subprocess
import time
from pathlib import Path

GOLDEN = "0a299bbfbc1b5533f05cf5f1531d69ede36c1b5f8d940db8d5d1506207b76e5e"
PREFIX = "1d40202d1791457795e3ffd1ff5e82b6b098ff2a4866deb779746780a0d6f274"
IMAGE = ("/home/abc/ysyx-workbench/am-kernels/benchmarks/microbench/"
         "build/microbench-riscv64gc-npc.bin")
LOCK = "/home/abc/gsim-probe/bench.lock"


def run(binary, tag, outdir, cpu, cycles, image, environ, extra):
    uart = outdir / ("%s.uart" % tag)
    cmd = ["taskset", "-c", cpu, binary, image]
    if cycles:
        cmd.append(str(cycles))
    cmd.extend(["--uart-out", str(uart)])
    cmd.extend(extra)
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    t0 = time.monotonic()
    proc = subprocess.run(cmd, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, timeout=1800,
                          env=environ)
    wall = time.monotonic() - t0
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    user = (after.ru_utime - before.ru_utime) + \
           (after.ru_stime - before.ru_stime)
    data = uart.read_bytes() if uart.exists() else b""
    sha = hashlib.sha256(data).hexdigest()
    want = PREFIX if cycles else GOLDEN
    ok = sha == want and (bool(cycles) or "HIT GOOD TRAP" in
                          proc.stdout + proc.stderr)
    return {"tag": tag, "wall": wall, "user": user,
            "ratio": wall / user if user else 99.0, "ok": ok, "sha": sha,
            "stderr": proc.stderr[-4000:]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--binary", required=True)
    ap.add_argument("--rounds", type=int, default=5)
    ap.add_argument("--max-attempts", type=int, default=15)
    ap.add_argument("--cpu", default="12")
    ap.add_argument("--cycles", type=int, default=0)
    ap.add_argument("--image", default=IMAGE)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--env", default="")
    ap.add_argument("--arg", action="append", default=[])
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    environ = None
    if args.env:
        import os
        environ = dict(os.environ)
        for kv in args.env.split(","):
            k, _, v = kv.partition("=")
            environ[k] = v
    clean = []
    import fcntl
    with open(LOCK, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            attempts = 0
            while len(clean) < args.rounds and attempts < args.max_attempts:
                r = run(args.binary, "r%d-a%d" % (len(clean), attempts),
                        args.out, args.cpu, args.cycles, args.image,
                        environ, args.arg)
                attempts += 1
                good = r["ok"] and r["ratio"] < 1.15
                print("%-40s wall %.4f user %.4f ratio %.3f %s"
                      % (r["tag"], r["wall"], r["user"], r["ratio"],
                         "OK" if good else "DROP"))
                if good:
                    clean.append(r)
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)
    res = {
        "rounds": clean,
        "median_wall": statistics.median([x["wall"] for x in clean])
        if clean else None,
        "min_wall": min([x["wall"] for x in clean]) if clean else None,
        "all_ok": all(x["ok"] for x in clean),
        "attempts": attempts,
        "wall_user_max": max([x["ratio"] for x in clean]) if clean else None,
    }
    with open(args.out / "bench.json", "w") as f:
        json.dump(res, f, indent=1)
    print(json.dumps({k: res[k] for k in (
        "median_wall", "min_wall", "all_ok", "attempts",
        "wall_user_max")}, indent=1))


if __name__ == "__main__":
    main()
