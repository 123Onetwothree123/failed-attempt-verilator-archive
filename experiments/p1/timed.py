#!/usr/bin/env python3
"""Timed run harness for P1: flock + taskset -c 3 + isolation checks.

Usage:
  python3 experiments/p1/timed.py --rounds 3 --json out/x.json -- \
      out/stage3/npc_base IMAGE 200000 --uart-out out/x.bin

Every child runs as:
  flock /home/abc/gsim-probe/build.lock taskset -c 3 <command...>
The tool refuses to start while another NPC/Verilator/GSIM/microbench process
is visible, and discards rounds whose wall/(user+sys) is above --max-ratio.
"""

import argparse
import json
import os
import resource
import subprocess
import sys
import time

LOCK = "/home/abc/gsim-probe/build.lock"
PATTERNS = ("npc", "verilator", "gsim", "microbench")
MAX_RATIO = 1.15


def busy_process():
    text = subprocess.run(["ps", "-eo", "pid=,comm=,args="],
                          capture_output=True, text=True).stdout
    me = os.getpid()
    for line in text.splitlines():
        fields = line.strip().split(None, 2)
        if len(fields) < 2:
            continue
        pid, comm = fields[0], fields[1]
        args = fields[2] if len(fields) > 2 else ""
        if not pid.isdigit() or int(pid) == me:
            continue
        low = comm.lower()
        if "ps" == low or "grep" == low or "timed.py" in args.lower():
            continue
        if any(p in low for p in PATTERNS):
            return int(pid), "%s %s" % (comm, args)
    return None


def wait_idle(timeout=120.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        hit = busy_process()
        if hit is None:
            return
        time.sleep(1.0)
    raise SystemExit("busy process did not clear: %r" % (hit,))


def one_round(cmd, timeout):
    wait_idle()
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    t0 = time.perf_counter()
    proc = subprocess.run(["flock", LOCK, "taskset", "-c", "3"] + cmd,
                          capture_output=True, text=True, timeout=timeout)
    wall = time.perf_counter() - t0
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    user = after.ru_utime - before.ru_utime
    sys_t = after.ru_stime - before.ru_stime
    cpu = user + sys_t
    ratio = wall / cpu if cpu > 0 else 0.0
    return {
        "returncode": proc.returncode,
        "wall": wall,
        "user": user,
        "sys": sys_t,
        "cpu_ratio": ratio,
        "stderr": proc.stderr,
        "stdout": proc.stdout,
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=1)
    ap.add_argument("--timeout", type=float, default=600.0)
    ap.add_argument("--max-ratio", type=float, default=MAX_RATIO)
    ap.add_argument("--json", default=None)
    ap.add_argument("--label", default=None)
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    args = ap.parse_args(argv)
    cmd = args.cmd
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        raise SystemExit("no command")
    rounds = []
    for i in range(args.rounds):
        rec = one_round(cmd, args.timeout)
        rec["round"] = i
        rounds.append(rec)
        print("%s round %d rc=%d wall=%.6f user=%.6f sys=%.6f wall/cpu=%.3f"
              % (args.label or "run", i, rec["returncode"], rec["wall"],
                 rec["user"], rec["sys"], rec["cpu_ratio"]))
        if rec["cpu_ratio"] > args.max_ratio:
            print("  WARNING: wall/cpu %.3f > %.3f; discard this round"
                  % (rec["cpu_ratio"], args.max_ratio))
    valid = [r for r in rounds if r["cpu_ratio"] <= args.max_ratio]
    walls = sorted(r["wall"] for r in valid)
    summary = {
        "label": args.label,
        "cmd": cmd,
        "rounds": rounds,
        "valid_rounds": len(valid),
        "wall_median": walls[len(walls) // 2] if walls else None,
        "wall_min": walls[0] if walls else None,
        "wall_max": walls[-1] if walls else None,
    }
    if args.json:
        with open(args.json, "w") as f:
            json.dump(summary, f, indent=2)
    if not valid:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
