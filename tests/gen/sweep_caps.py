#!/usr/bin/env python3
"""Cap sweep for the N3 grouping/codegen work.

For each cap: generate the model, compile it (normal and --profile), run the
full NPC image, and record wall time, cycles, activity counters, UART hash and
.text size. Every codegen/compile/run step is serialized on the build lock.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LOCK = os.environ.get("BUILD_LOCK", "/home/abc/gsim-probe/build.lock")
TRAP_RE = re.compile(r"HIT (GOOD|BAD) TRAP at pc = (0x[0-9a-f]+), cycles = (\d+)")
PROFILE_RE = re.compile(
    r"GSIM_PROFILE groups_checked=(\d+) groups_active=(\d+) ops_evaluated=(\d+)")


def locked(cmd, **kw):
    return subprocess.run(["flock", LOCK] + cmd, **kw)


def check_memory():
    out = subprocess.run(["free", "-g"], capture_output=True, text=True,
                         check=True).stdout
    for line in out.splitlines():
        if line.startswith("Mem:"):
            avail = int(line.split()[6])
            if avail < 6:
                raise SystemExit("available memory %dG < 6G" % avail)
            return


def generate(ir, out_dir, cap, profile):
    cmd = [sys.executable, "-m", "gen.codegen", "--ir", ir, "--out", out_dir,
           "--max-supernode", str(cap)]
    if profile:
        cmd.append("--profile")
    locked(cmd, cwd=ROOT, check=True, stdout=subprocess.DEVNULL)


def compile_model(out_dir, binary, profile):
    cmd = ["g++", "-O3", "-std=c++17"]
    if profile:
        cmd.append("-DGSIM_PROFILE")
    cmd += ["-I", out_dir, os.path.join(out_dir, "model.cpp"),
            os.path.join(ROOT, "bench", "npc_main.cpp"), "-o", binary]
    wrap = (
        "import resource,subprocess,sys,time\n"
        "t=time.monotonic()\n"
        "r=subprocess.run(sys.argv[1:])\n"
        "e=time.monotonic()-t\n"
        "print('BUILD %.3f %d' % (e, resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss), file=sys.stderr)\n"
        "sys.exit(r.returncode)\n")
    proc = locked([sys.executable, "-c", wrap] + cmd, cwd=ROOT, check=True,
                  stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    elapsed = 0.0
    rss = None
    for line in proc.stderr.splitlines():
        if line.startswith("BUILD "):
            parts = line.split()
            elapsed = float(parts[1])
            rss = int(parts[2])
    return elapsed, rss


def run_npc(binary, image, uart_path):
    wrap = (
        "import subprocess,sys,time\n"
        "t=time.monotonic()\n"
        "r=subprocess.run(sys.argv[1:])\n"
        "print('RUN %.3f' % (time.monotonic()-t), file=sys.stderr)\n"
        "sys.exit(r.returncode)\n")
    proc = locked([sys.executable, "-c", wrap, binary, image,
                   "--uart-out", uart_path], cwd=ROOT,
                  stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    elapsed = 0.0
    keep = []
    for line in proc.stderr.splitlines():
        if line.startswith("RUN "):
            elapsed = float(line.split()[1])
        else:
            keep.append(line)
    return elapsed, proc.returncode, "\n".join(keep)


def text_size(binary):
    out = subprocess.run(["size", binary], capture_output=True, text=True,
                         check=True).stdout
    for line in out.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 4:
            return int(parts[0])
    return 0


def one_cap(args, cap):
    work = os.path.join(args.workdir, "cap%d" % cap)
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    model = os.path.join(work, "model")
    generate(args.ir, model, cap, profile=False)
    binary = os.path.join(work, "npc")
    build_s, build_rss = compile_model(model, binary, profile=False)
    uart = os.path.join(work, "uart.bin")
    wall_s, rc, stderr = run_npc(binary, args.image, uart)
    trap = TRAP_RE.search(stderr)
    if rc != 0 or not os.path.exists(uart):
        raise SystemExit("cap %d run failed rc=%d: %s"
                         % (cap, rc, stderr[-2000:]))
    uart_sha = hashlib.sha256(open(uart, "rb").read()).hexdigest()
    rec = {
        "cap": cap,
        "wall_s": round(wall_s, 3),
        "cycles": int(trap.group(3)) if trap else None,
        "trap": trap.group(1) if trap else None,
        "pc": trap.group(2) if trap else None,
        "rc": rc,
        "uart_sha256": uart_sha,
        "text": text_size(binary),
        "model_cpp_bytes": os.path.getsize(os.path.join(model, "model.cpp")),
        "build_s": round(build_s, 2),
        "build_rss_kb": build_rss,
    }
    with open(os.path.join(model, "stats.json")) as f:
        stats = json.load(f)
    rec.update({k: stats.get(k) for k in ("n_groups", "avg_ops", "max_ops",
                                         "cut_edges", "boundary_values")})

    pmodel = os.path.join(work, "model_profile")
    generate(args.ir, pmodel, cap, profile=True)
    pbin = os.path.join(work, "npc_profile")
    compile_model(pmodel, pbin, profile=True)
    puart = os.path.join(work, "uart_profile.bin")
    _pwall, _prc, pstderr = run_npc(pbin, args.image, puart)
    prof = PROFILE_RE.search(pstderr)
    if prof:
        cycles = rec["cycles"] or 1
        rec.update({
            "groups_checked": int(prof.group(1)),
            "groups_active": int(prof.group(2)),
            "ops_evaluated": int(prof.group(3)),
            "G_checked": round(int(prof.group(1)) / cycles, 1),
            "G_active": round(int(prof.group(2)) / cycles, 1),
            "A": round(int(prof.group(3)) / cycles, 1),
        })
    print(json.dumps(rec, sort_keys=True), flush=True)
    return rec


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("--ir", default=os.path.join(ROOT, "out", "stage0.ir.json"))
    p.add_argument("--image", required=True)
    p.add_argument("--caps", default="35,24,16,12,8")
    p.add_argument("--workdir", default=os.path.join(ROOT, "out", "sweep"))
    p.add_argument("--json", default=None)
    args = p.parse_args(argv)
    check_memory()
    caps = [int(x) for x in args.caps.split(",") if x]
    recs = []
    for cap in caps:
        recs.append(one_cap(args, cap))
    if args.json:
        with open(args.json, "w") as f:
            json.dump(recs, f, indent=2, sort_keys=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
