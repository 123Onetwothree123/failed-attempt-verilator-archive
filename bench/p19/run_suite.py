#!/usr/bin/env python3
"""Generate, build, verify and time the P19 synthetic design suite."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import resource
import shutil
import statistics
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
import gen_design  # noqa: E402

BUILD_LOCK = Path("/home/abc/gsim-probe/build.lock")
BENCH_LOCK = Path("/home/abc/gsim-probe/bench.lock")
MEMGUARD = "/home/abc/gsim-probe/memguard.sh"
BUILD_CORES = "3,4"
CORES = {1: "14", 2: "14,20", 4: "14,20,21,22",
         8: "14,20,21,22,16,19,3,4"}
MIN_AVAIL_BUILD = 8
MIN_AVAIL_RUN = 6


def _cpu_times():
    out = {}
    with open("/proc/stat") as handle:
        for line in handle:
            if line.startswith("cpu") and line[3].isdigit():
                fields = line.split()
                cpu = int(fields[0][3:])
                vals = [int(x) for x in fields[1:]]
                out[cpu] = (sum(vals), vals[3] + vals[4])
    return out


def core_busy_pct(cores, interval=0.2):
    wanted = [int(x) for x in cores.split(",")]
    before = _cpu_times()
    time.sleep(interval)
    after = _cpu_times()
    busy = []
    for cpu in wanted:
        dt = after[cpu][0] - before[cpu][0]
        idle = after[cpu][1] - before[cpu][1]
        busy.append(100.0 * (1.0 - idle / dt) if dt else 0.0)
    return busy


def wait_idle(cores, timeout=15):
    start = time.time()
    while time.time() - start < timeout:
        if max(core_busy_pct(cores)) < 15.0:
            return True
        time.sleep(2.0)
    return False

CODEGEN_FLAGS = (
    "--activation", "maskor",
    "--dirty-regs",
    "--lazy-pre",
    "--commit-changed",
    "--mt-absorb", "poll",
)


@contextmanager
def lock(path: Path):
    fd = os.open(str(path), os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def avail_gb():
    with open("/proc/meminfo") as handle:
        for line in handle:
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) / 1048576.0
    return 0.0


def run_cmd(cmd, cores=None, env=None, timeout=None):
    full = ([MEMGUARD, str(MIN_AVAIL_RUN), "--"] +
            (["taskset", "-c", cores] if cores else []) +
            [str(c) for c in cmd])
    start = time.perf_counter()
    proc = subprocess.Popen(full, cwd=str(ROOT), text=True, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    pid, status, ru = os.wait4(proc.pid, 0)
    proc.returncode = os.waitstatus_to_exitcode(status)
    out, err = proc.communicate(timeout=timeout)
    wall = time.perf_counter() - start
    return {
        "wall_s": wall,
        "user_s": ru.ru_utime,
        "sys_s": ru.ru_stime,
        "rss_kb": ru.ru_maxrss,
        "exit": proc.returncode,
        "stdout": out.strip(),
        "stderr": err.strip(),
        "avail_gb": avail_gb(),
    }


def run_build(cmd, cores=BUILD_CORES):
    full = ([MEMGUARD, str(MIN_AVAIL_BUILD), "--", "taskset", "-c", cores] +
            [str(c) for c in cmd])
    start = time.perf_counter()
    proc = subprocess.run(full, cwd=str(ROOT), text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    wall = time.perf_counter() - start
    if proc.returncode != 0:
        sys.stderr.write(proc.stdout or "")
        sys.stderr.write(proc.stderr or "")
        raise SystemExit("build failed (%d): %s"
                         % (proc.returncode, " ".join(full)))
    return wall


def parse_fields(stdout):
    fields = dict(item.split("=", 1) for item in stdout.split()
                  if "=" in item)
    return fields


def generate(design, out_dir):
    eir, groups, owners, cross, meta = gen_design.build(design)
    from gen.eir import schema
    errors = schema.validate(eir)
    if errors:
        raise SystemExit("%s EIR schema errors: %s" % (design, errors[:5]))
    out_dir.mkdir(parents=True, exist_ok=True)
    eir_path = out_dir / "design.eir.json"
    groups_path = out_dir / "design.groups.json"
    eir_path.write_text(json.dumps(eir, separators=(",", ":")) + "\n")
    groups_path.write_text(json.dumps(groups, separators=(",", ":")) + "\n")
    for threads, owner in owners.items():
        (out_dir / ("owner_t%d.json" % threads)).write_text(
            json.dumps({"owner": owner}) + "\n")
    meta = dict(meta)
    meta.update({
        "design": design,
        "eir": str(eir_path),
        "groups": str(groups_path),
        "stats": eir["stats"],
        "group_stats": groups["stats"],
        "groups_n": len(groups["groups"]),
        "cross": {str(k): v for k, v in cross.items()},
        "slice_static_ops": {
            str(t): gen_design.group_eir_ops(eir, groups, owners[t], t)
            for t in owners},
    })
    return eir, groups, owners, meta, eir_path, groups_path


def build_one(design, out_dir, eir_path, groups_path, threads, compiler, opt):
    model_dir = out_dir / ("model_t%d" % threads)
    model_dir.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, "-m", "gen.eir.codegen",
           "--eir", str(eir_path), "--groups", str(groups_path),
           "--out", str(model_dir), "--threads", str(threads),
           "--partition", str(out_dir / ("owner_t%d.json" % threads))]
    cmd += list(CODEGEN_FLAGS)
    codegen_wall = run_build(cmd)
    stats = json.loads((model_dir / "stats.json").read_text())
    binary = out_dir / "bin" / ("%s_t%d" % (design.lower(), threads))
    binary.parent.mkdir(parents=True, exist_ok=True)
    cmd = [compiler, opt, "-std=c++17", "-pthread", "-latomic",
           "-I", str(model_dir), str(model_dir / "model.cpp"),
           str(HERE / "p19_main.cpp"), "-o", str(binary)]
    compile_wall = run_build(cmd)
    return {
        "model_dir": str(model_dir),
        "binary": str(binary),
        "codegen_wall_s": codegen_wall,
        "compile_wall_s": compile_wall,
        "model_cpp_bytes": (model_dir / "model.cpp").stat().st_size,
        "text_bytes": int(subprocess.check_output(
            ["size", str(binary)], text=True).splitlines()[1].split()[0]),
        "stats": stats,
    }


def verify_one(binary, threads, cycles):
    env = dict(os.environ)
    if "," in CORES[threads]:
        env["GSIM_MT_PIN"] = CORES[threads]
    return run_cmd([binary, str(cycles), "--stream", "--changes"],
                   cores=CORES[threads], env=env)


def timed_one(binary, threads, cycles):
    cores = CORES[threads]
    idle = wait_idle(cores)
    busy_before = core_busy_pct(cores)
    env = dict(os.environ)
    if "," in cores:
        env["GSIM_MT_PIN"] = cores
    run = run_cmd([binary, str(cycles)], cores=cores, env=env)
    busy_after = core_busy_pct(cores)
    run["busy_max"] = max(busy_before + busy_after)
    run["idle_wait"] = idle
    return run


def build_masks(design, out_dir, eir_path, groups_path, compiler, opt,
                cycles):
    model_dir = out_dir / "model_cmask"
    mask_path = out_dir / "cmask.bin"
    model_dir.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, "-m", "gen.eir.codegen",
           "--eir", str(eir_path), "--groups", str(groups_path),
           "--out", str(model_dir), "--threads", "1",
           "--pass-profile", "--cycle-masks", str(mask_path)]
    cmd += list(CODEGEN_FLAGS)
    codegen_wall = run_build(cmd)
    binary = out_dir / "bin" / ("%s_cmask" % design.lower())
    binary.parent.mkdir(parents=True, exist_ok=True)
    cmd = [compiler, opt, "-std=c++17", "-I", str(model_dir),
           str(model_dir / "model.cpp"), str(HERE / "p19_main.cpp"),
           "-o", str(binary)]
    compile_wall = run_build(cmd)
    run = run_cmd([binary, str(cycles)], cores=CORES[1])
    if run["exit"] != 0:
        raise SystemExit("cycle-mask run failed: %s" % run["stderr"][-500:])
    return {
        "mask_path": str(mask_path),
        "binary": str(binary),
        "codegen_wall_s": codegen_wall,
        "compile_wall_s": compile_wall,
        "run": run,
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--designs", nargs="+", default=["A", "B", "C", "D", "F"])
    ap.add_argument("--threads", nargs="+", type=int, default=[1, 2, 4, 8])
    ap.add_argument("--cycles", type=int, default=100000)
    ap.add_argument("--mask-cycles", type=int, default=100000)
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--compiler", default="clang++")
    ap.add_argument("--opt", default="-O3")
    ap.add_argument("--skip-build", action="store_true")
    ap.add_argument("--skip-bench", action="store_true")
    ap.add_argument("--skip-masks", action="store_true")
    ap.add_argument("--out-root", default="out/p19")
    ap.add_argument("--results-root", default="bench/results/p19")
    args = ap.parse_args(argv)

    compiler = shutil.which(args.compiler)
    if compiler is None:
        raise SystemExit("compiler not found: %s" % args.compiler)
    results_root = ROOT / args.results_root
    results_root.mkdir(parents=True, exist_ok=True)
    min_avail = avail_gb()
    peak_rss = 0
    report = {"config": vars(args), "designs": {}}

    for design in args.designs:
        out_dir = ROOT / args.out_root / design
        print("== %s ==" % design, flush=True)
        eir, groups, owners, meta, eir_path, groups_path = generate(
            design, out_dir)
        min_avail = min(min_avail, avail_gb())
        models = {}
        if not args.skip_build:
            for threads in args.threads:
                with lock(BUILD_LOCK):
                    model = build_one(design, out_dir, eir_path, groups_path,
                                      threads, compiler, args.opt)
                models[threads] = model
                peak_rss = max(peak_rss, model["stats"].get("rss_kb", 0))
                mt = model["stats"].get("mt", {})
                print("  build T=%d codegen %.1fs compile %.1fs text=%s "
                      "cross_fields=%s slice_ops=%s"
                      % (threads, model["codegen_wall_s"],
                         model["compile_wall_s"], model["text_bytes"],
                         mt.get("cross_fields", 0),
                         mt.get("slice_static_ops", [])), flush=True)
                shutil.rmtree(model["model_dir"], ignore_errors=True)
        else:
            for threads in args.threads:
                binary = out_dir / "bin" / ("%s_t%d" % (design.lower(),
                                                        threads))
                stats_path = out_dir / ("model_t%d" % threads) / "stats.json"
                models[threads] = {
                    "binary": str(binary),
                    "stats": json.loads(stats_path.read_text())
                    if stats_path.exists() else {},
                    "text_bytes": int(subprocess.check_output(
                        ["size", str(binary)], text=True
                    ).splitlines()[1].split()[0]) if binary.exists() else None,
                }

        entry = {"meta": meta, "models": {}, "verify": {}, "runs": {},
                 "summary": {}}
        if not args.skip_bench:
            with lock(BENCH_LOCK):
                for threads in args.threads:
                    run = verify_one(models[threads]["binary"], threads,
                                     min(args.cycles, 20000))
                    fields = parse_fields(run["stdout"])
                    entry["verify"][str(threads)] = {
                        "cycles": min(args.cycles, 20000),
                        "checksum": fields.get("checksum"),
                        "stream": fields.get("stream"),
                        "final": fields.get("final"),
                        "changes": fields.get("changes"),
                        "names": fields.get("names"),
                        "pchanges": fields.get("pchanges"),
                        "wall_s": run["wall_s"],
                        "user_s": run["user_s"],
                        "rss_kb": run["rss_kb"],
                    }
                    peak_rss = max(peak_rss, run["rss_kb"])
                streams = {v["stream"] for v in entry["verify"].values()}
                finals = {v["final"] for v in entry["verify"].values()}
                if len(streams) != 1 or len(finals) != 1:
                    raise SystemExit("%s not bit-identical across T: %s %s"
                                     % (design, sorted(streams),
                                        sorted(finals)))
                for _round in range(args.rounds):
                    for threads in args.threads:
                        for attempt in range(4):
                            run = timed_one(models[threads]["binary"], threads,
                                            args.cycles)
                            ratio = (run["wall_s"] / run["user_s"]
                                     if run["user_s"] > 0 else 9.0)
                            if ratio < 1.15 and run["busy_max"] < 25.0:
                                break
                        fields = parse_fields(run["stdout"])
                        run["checksum"] = fields.get("checksum")
                        run["final"] = fields.get("final")
                        run["ratio"] = ratio
                        entry["runs"].setdefault(str(threads), []).append(run)
                        peak_rss = max(peak_rss, run["rss_kb"])
                        min_avail = min(min_avail, run["avail_gb"])
                timed_checksums = {r["checksum"]
                                   for rs in entry["runs"].values()
                                   for r in rs}
                timed_finals = {r["final"] for rs in entry["runs"].values()
                                for r in rs}
                if len(timed_checksums) != 1 or len(timed_finals) != 1:
                    raise SystemExit("%s timed output differs across T: %s/%s"
                                     % (design, sorted(timed_checksums),
                                        sorted(timed_finals)))
            base = None
            for threads in args.threads:
                runs = entry["runs"][str(threads)]
                wall = statistics.median(r["wall_s"] for r in runs)
                if threads == min(args.threads):
                    base = wall
                entry["summary"][str(threads)] = {
                    "wall_s": wall,
                    "wall_runs_s": [r["wall_s"] for r in runs],
                    "user_s": statistics.median(r["user_s"] for r in runs),
                    "rss_kb": statistics.median(r["rss_kb"] for r in runs),
                    "checksum": runs[0]["checksum"],
                    "final": runs[0]["final"],
                    "ratio": statistics.median(r["ratio"] for r in runs),
                    "text_bytes": models[threads].get("text_bytes"),
                }
            for threads in args.threads:
                entry["summary"][str(threads)]["speedup"] = (
                    base / entry["summary"][str(threads)]["wall_s"])

        mask_info = None
        if not args.skip_masks and not args.skip_build:
            with lock(BUILD_LOCK):
                m = build_masks(design, out_dir, eir_path, groups_path,
                                compiler, args.opt, args.mask_cycles)
            mask_info = analyze_mask_file(m["mask_path"], eir, groups, owners,
                                          args.mask_cycles)
            entry["masks"] = mask_info
            shutil.rmtree(out_dir / "model_cmask", ignore_errors=True)
            Path(m["mask_path"]).unlink(missing_ok=True)

        entry["models"] = {
            str(t): {k: v for k, v in model.items() if k != "stats"}
            for t, model in models.items()}
        entry["min_avail_gb"] = min_avail
        entry["peak_rss_kb"] = peak_rss
        report["designs"][design] = entry
        (results_root / ("%s.json" % design)).write_text(
            json.dumps(entry, indent=1, sort_keys=True) + "\n")
        print("  summary: " + json.dumps({
            t: {"wall": round(v["wall_s"], 4),
                "speedup": round(v["speedup"], 3),
                "rss_mb": round(v["rss_kb"] / 1024, 1)}
            for t, v in entry["summary"].items()}), flush=True)

    report["min_avail_gb"] = min_avail
    report["peak_rss_kb"] = peak_rss
    (results_root / "suite.json").write_text(
        json.dumps(report, indent=1, sort_keys=True) + "\n")
    return 0


def analyze_mask_file(mask_path, eir, groups, owners, cycles):
    import numpy as np
    raw = Path(mask_path).read_bytes()
    if raw[:4] != b"P19M":
        raise SystemExit("bad mask header %r" % raw[:4])
    ng, nw, ver = (int(x) for x in np.frombuffer(raw, dtype="<u4",
                                                 count=3, offset=4))
    nrec = (len(raw) - 16) // nw
    masks = np.frombuffer(raw, dtype=np.uint8, count=nrec * nw,
                          offset=16).reshape(nrec, nw)
    ncycles = nrec // 2
    if ncycles < cycles:
        cycles = ncycles
    nodes = eir["nodes"]
    ops = np.zeros(ng, dtype=np.float64)
    for gid, grp in enumerate(groups["groups"]):
        ops[gid] = sum(gen_design.tree_ops(nodes[n]["expr"])
                       for n in grp["nodes"])
    bits = np.unpackbits(masks[:2 * cycles], axis=1)[:, :ng]
    active = np.maximum(bits[0::2], bits[1::2]).astype(np.float32)
    work_all = active * ops.astype(np.float32)
    total = work_all.sum(axis=1)
    nonzero = total > 0
    result = {
        "cycles": int(cycles),
        "static_ops": float(ops.sum()),
        "active_ops_per_cycle": float(total.mean()),
        "activity_rate": float(total.mean() / ops.sum()),
        "groups_active_mean": float(active.sum(axis=1).mean()),
        "slice": {},
    }
    for threads in (2, 4, 8):
        owner = owners[threads]
        W = np.zeros((threads, ng), dtype=np.float32)
        for gid in range(ng):
            W[owner[gid], gid] = ops[gid]
        work = active @ W.T
        per_cycle_total = work.sum(axis=1)
        mx = work.max(axis=1)
        ratio = mx[nonzero] / per_cycle_total[nonzero]
        static = [float(sum(ops[g] for g in range(ng)
                            if owner[g] == q)) for q in range(threads)]
        result["slice"][str(threads)] = {
            "static_share": max(static) / sum(static),
            "busiest_share_mean": float(ratio.mean()),
            "busiest_share_p90": float(np.percentile(ratio, 90)),
            "max_ops_per_cycle_mean": float(mx.mean()),
            "total_ops_per_cycle_mean": float(per_cycle_total.mean()),
            "slice_active_ops_per_cycle": [float(x / cycles)
                                           for x in work.sum(axis=0)],
        }
    return result


if __name__ == "__main__":
    raise SystemExit(main())
