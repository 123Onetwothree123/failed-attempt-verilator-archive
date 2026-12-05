#!/usr/bin/env python3
"""Fixture tests for gen.eir.codegen: compile and compare against eir_ref."""

import argparse
import glob
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from eir_ref import EirRef, run_trace  # noqa: E402

LOCK = "/home/abc/gsim-probe/build.lock"


def make_rows(obj, cycles, seed):
    by_name = {v["name"]: v for v in obj["vars"]}
    names = [v["name"] for v in obj["vars"] if v["kind"] == "input"]
    rng = random.Random(seed)
    rows = []
    for c in range(cycles):
        row = {}
        for name in names:
            width = by_name[name]["width"]
            if name == "clock":
                row[name] = c & 1
            elif name == "reset":
                row[name] = 1 if c in (0, cycles // 2) else 0
            elif name in ("addr", "raddr"):
                row[name] = rng.randrange(0, min(16, 1 << width))
            elif name in ("we", "uart_rx_valid"):
                row[name] = 1 if (c % 3 == 0) else 0
            else:
                row[name] = rng.randrange(0, 1 << min(width, 8))
        rows.append(row)
    return names, rows


def write_trace(path, names, rows):
    with open(path, "w") as f:
        f.write("cycle " + " ".join(names) + "\n")
        for row in rows:
            f.write(" ".join(str(row[n]) for n in names) + "\n")


def compile_run(model_dir, trace_path, compare, work_dir):
    exe = os.path.join(work_dir, "trace")
    cmd = ["flock", "-w", "300", LOCK, "g++", "-O3", "-std=c++17",
           "-I", model_dir, os.path.join(model_dir, "model.cpp"),
           os.path.join(HERE, "trace_main.cpp"), "-o", exe]
    subprocess.run(cmd, check=True)
    run = subprocess.run([exe, trace_path] + compare, check=False,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         timeout=300)
    return run


def test_fixture(path, cycles=40, seed=1, cap=4, inline=True, groups="auto",
                 dirty_regs=False, cse_max_ops=8):
    with open(path) as f:
        obj = json.load(f)
    work = tempfile.mkdtemp(prefix="eir_codegen_", dir="/tmp/opencode")
    try:
        model_dir = os.path.join(work, "model")
        cmd = [sys.executable, "-m", "gen.eir.codegen", "--eir", path,
               "--groups", groups, "--cap", str(cap), "--out", model_dir,
               "--profile"]
        if not inline:
            cmd.append("--no-inline")
        if dirty_regs:
            cmd.append("--dirty-regs")
        cmd.extend(["--cse-max-ops", str(cse_max_ops)])
        gen = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True)
        if gen.returncode != 0:
            return False, "codegen failed:\n" + gen.stderr + gen.stdout

        names, rows = make_rows(obj, cycles, seed)
        trace_path = os.path.join(work, "trace.txt")
        write_trace(trace_path, names, rows)
        compare = [v["name"] for v in obj["vars"]
                   if v["kind"] in ("output", "reg")]
        expected_lines, expected_text, _m = run_trace(obj, rows, compare)
        run = compile_run(model_dir, trace_path, compare, work)
        if run.returncode != 0:
            return False, "run failed rc=%d\n%s" % (
                run.returncode, run.stderr.decode("utf-8", "replace")[-4000:])
        got_lines = run.stdout.decode().splitlines()
        if got_lines != expected_lines:
            for i, (a, b) in enumerate(zip(got_lines, expected_lines)):
                if a != b:
                    return False, ("trace mismatch line %d\n got: %s\n exp: %s"
                                   % (i, a, b))
            return False, ("trace length mismatch got=%d exp=%d"
                           % (len(got_lines), len(expected_lines)))
        got_text = run.stderr.decode("utf-8", "replace")
        if got_text != expected_text:
            return False, "side-effect mismatch\n got: %r\n exp: %r" % (
                got_text, expected_text)
        return True, "cycles=%d" % cycles
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--eir", action="append")
    p.add_argument("--cycles", type=int, default=40)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--cap", type=int, default=4)
    p.add_argument("--no-inline", action="store_true")
    p.add_argument("--groups", default="auto")
    p.add_argument("--dirty-regs", action="store_true")
    p.add_argument("--cse-max-ops", type=int, default=8)
    a = p.parse_args(argv)
    paths = a.eir or sorted(glob.glob(os.path.join(
        HERE, "fixtures", "*.eir.json")))
    failures = 0
    for path in paths:
        ok, detail = test_fixture(path, cycles=a.cycles, seed=a.seed,
                                  cap=a.cap, inline=not a.no_inline,
                                  groups=a.groups, dirty_regs=a.dirty_regs,
                                  cse_max_ops=a.cse_max_ops)
        print("%s %s: %s" % ("PASS" if ok else "FAIL",
                             os.path.basename(path), detail))
        if not ok:
            failures += 1
    print("RESULT %s failures=%d fixtures=%d"
          % ("PASS" if failures == 0 else "FAIL", failures, len(paths)))
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
