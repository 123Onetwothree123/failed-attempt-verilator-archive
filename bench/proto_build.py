#!/usr/bin/env python3
"""Generate a G2 model, compile an NPC harness, and record a build signature."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_one  # noqa: E402

SCHEMA = "gsim-sv-proto-build-v1"


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def find_gen_root(path: Path) -> Path:
    candidates = [path]
    if path.is_file():
        candidates = [path.parent, path.parent.parent]
    candidates += [path / "gen", path.parent / "gen"]
    for candidate in candidates:
        if (candidate / "__init__.py").is_file() and (
            candidate / "codegen.py"
        ).is_file() and candidate.name == "gen":
            return candidate.parent
    raise SystemExit(f"cannot find gen/ package under {path}")


def describe_gen(gen_root: Path) -> dict:
    files = {}
    gen_dir = gen_root / "gen"
    for name in ("__init__.py", "codegen.py", "group.py", "interp.py", "ir.py"):
        path = gen_dir / name
        if path.is_file():
            files[name] = {"sha256": run_one.sha256_file(path), "bytes": path.stat().st_size}
    info = {"root": str(gen_root), "files": files, "revision": None, "dirty": None}
    try:
        revision = subprocess.run(
            ["git", "-C", str(gen_root), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        status = subprocess.run(
            ["git", "-C", str(gen_root), "status", "--porcelain", "--", "gen"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        info["revision"] = revision
        info["dirty"] = bool(status.strip())
    except (OSError, subprocess.CalledProcessError):
        pass
    return info


def compiler_info(cc: str) -> dict:
    path = shutil.which(cc)
    info = {"command": cc, "path": str(Path(path).resolve()) if path else None, "version": None}
    try:
        proc = subprocess.run([cc, "--version"], capture_output=True, text=True)
        lines = proc.stdout.splitlines()
        info["version"] = lines[0].strip() if lines else None
        info["exit_code"] = proc.returncode
    except OSError as error:
        info["error"] = str(error)
    return info


def run_logged(command: list[str], log, *, cwd: Path | None = None, env=None) -> None:
    log.write("$ " + " ".join(command) + "\n")
    log.flush()
    proc = subprocess.run(
        command,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    log.write(proc.stdout)
    log.flush()
    if proc.returncode != 0:
        tail = "\n".join(proc.stdout.splitlines()[-40:])
        raise SystemExit(
            f"command failed ({proc.returncode}): {' '.join(command)}\n{tail}"
        )


def build_signature(payload: dict) -> str:
    keys = (
        "ir_sha256",
        "model_h_sha256",
        "model_cpp_sha256",
        "harness_sha256",
        "generator_sha256",
        "cc_version",
        "flags",
        "max_supernode",
        "profile",
    )
    canonical = {key: payload.get(key) for key in keys}
    return sha256_text(json.dumps(canonical, sort_keys=True, separators=(",", ":")))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gen-dir", required=True, type=Path, help="G2 worktree or gen package")
    parser.add_argument("--ir", required=True, type=Path)
    parser.add_argument("--harness", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--name", default=None)
    parser.add_argument("--cc", default="g++")
    parser.add_argument("--cxx-std", default="c++17")
    parser.add_argument("--opt", default="-O3")
    parser.add_argument("--max-supernode", type=int, default=35)
    parser.add_argument("--profile", action="store_true")
    parser.add_argument("--skip-build", action="store_true")
    parser.add_argument("--json", type=Path, default=None)
    args = parser.parse_args(argv)

    ir = args.ir.resolve()
    harness = args.harness.resolve()
    out_dir = args.out_dir.resolve()
    model_dir = out_dir / "model"
    if not ir.is_file():
        raise SystemExit(f"missing IR: {ir}")
    if not harness.is_file():
        raise SystemExit(f"missing harness: {harness}")
    gen_root = find_gen_root(args.gen_dir.resolve())
    name = args.name or (
        f"npc_proto_cap{args.max_supernode}{'_profile' if args.profile else ''}"
    )
    binary = out_dir / name
    out_dir.mkdir(parents=True, exist_ok=True)
    model_dir.mkdir(parents=True, exist_ok=True)

    log_path = out_dir / "build.log"
    with log_path.open("w") as log:
        env = os.environ.copy()
        env["PYTHONPATH"] = str(gen_root) + (
            os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
        )
        if not args.skip_build:
            generate = [
                sys.executable,
                "-m",
                "gen.codegen",
                "--ir",
                str(ir),
                "--out",
                str(model_dir),
                "--max-supernode",
                str(args.max_supernode),
            ]
            if args.profile:
                generate.append("--profile")
            run_logged(generate, log, cwd=gen_root, env=env)
        model_cpp = model_dir / "model.cpp"
        model_h = model_dir / "model.h"
        if not model_cpp.is_file() or model_cpp.stat().st_size == 0:
            raise SystemExit(f"generator did not produce model.cpp in {model_dir}")
        flags = [args.opt, f"-std={args.cxx_std}"]
        compile_command = [
            args.cc,
            *flags,
            "-I",
            str(model_dir),
            str(model_cpp),
            str(harness),
            "-o",
            str(binary),
        ]
        if args.profile:
            compile_command.insert(1, "-DGSIM_PROFILE")
        run_logged(compile_command, log)
        log.write(f"binary: {binary}\n")

    stats = {}
    stats_path = model_dir / "stats.json"
    if stats_path.is_file():
        stats = json.loads(stats_path.read_text())
    generator = describe_gen(gen_root)
    generator_sha = sha256_text(
        "\n".join(
            f"{name}:{info['sha256']}"
            for name, info in sorted(generator["files"].items())
        )
    )
    cc_info = compiler_info(args.cc)
    payload = {
        "schema": SCHEMA,
        "created": datetime.now(timezone.utc).isoformat(),
        "name": name,
        "binary": str(binary),
        "ir": str(ir),
        "ir_sha256": run_one.sha256_file(ir),
        "ir_bytes": ir.stat().st_size,
        "harness": str(harness),
        "harness_sha256": run_one.sha256_file(harness),
        "generator": generator,
        "generator_sha256": generator_sha,
        "model_h_sha256": run_one.sha256_file(model_h),
        "model_cpp_sha256": run_one.sha256_file(model_cpp),
        "model_cpp_bytes": model_cpp.stat().st_size,
        "cc": cc_info,
        "cc_version": cc_info.get("version"),
        "flags": " ".join(flags),
        "max_supernode": args.max_supernode,
        "profile": args.profile,
        "compile_command": compile_command,
        "model_stats": stats,
        "sim_exe": run_one.text_size(binary),
    }
    payload["sim_exe"]["sha256"] = run_one.sha256_file(binary)
    signature = build_signature(payload)
    payload["build_signature"] = signature

    json_path = (args.json or out_dir / "build.json").resolve()
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")

    text_lines = [
        f"schema: {SCHEMA}",
        f"name: {name}",
        f"build_signature: {signature}",
        f"ir: {ir}",
        f"ir_sha256: {payload['ir_sha256']}",
        f"harness_sha256: {payload['harness_sha256']}",
        f"generator_revision: {payload['generator']['revision']}",
        f"generator_dirty: {payload['generator']['dirty']}",
        f"cc: {cc_info.get('path')}",
        f"cc_version: {cc_info.get('version')}",
        f"flags: {payload['flags']}",
        f"max_supernode: {args.max_supernode}",
        f"profile: {args.profile}",
        f"model_cpp_bytes: {payload['model_cpp_bytes']}",
        f"model_cpp_sha256: {payload['model_cpp_sha256']}",
        f"binary: {binary}",
        f"binary_sha256: {payload['sim_exe']['sha256']}",
        f"binary_text_bytes: {payload['sim_exe']['text_bytes']}",
    ]
    (out_dir / "build-signature.txt").write_text("\n".join(text_lines) + "\n")
    print("\n".join(text_lines))
    print(f"json: {json_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
