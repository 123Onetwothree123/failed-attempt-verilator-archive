#!/usr/bin/env python3
"""Build G2 NPC prototype variants and run them against the baseline."""

from __future__ import annotations

import argparse
import json
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import proto_build  # noqa: E402
import run_ab  # noqa: E402
import run_one  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--elf", default=None)
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--gsim", default=None)
    parser.add_argument("--gen-dir", required=True, type=Path)
    parser.add_argument("--ir", required=True, type=Path)
    parser.add_argument(
        "--harness",
        type=Path,
        default=Path(__file__).resolve().with_name("npc_main.cpp"),
    )
    parser.add_argument("--caps", default="1,35", help="comma-separated supernode caps")
    parser.add_argument("--cc", default="g++")
    parser.add_argument("--cxx-std", default="c++17")
    parser.add_argument("--opt", default="-O3")
    parser.add_argument("--profile", action="store_true")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--cpus", default="2")
    parser.add_argument("--timeout", type=float, default=None)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--build-config", action="append", default=[], metavar="PATH")
    parser.add_argument("--no-check", action="store_true")
    parser.add_argument("--skip-build", action="store_true")
    parser.add_argument("--build-only", action="store_true")
    parser.add_argument("--notes", default="")
    args = parser.parse_args(argv)

    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    caps = [int(item) for item in args.caps.split(",") if item.strip()]

    builds = []
    prototype_args = []
    for cap in caps:
        label = f"proto-{cap}" + ("-profile" if args.profile else "")
        build_dir = out_dir / "builds" / label
        build_argv = [
            "--gen-dir",
            str(args.gen_dir),
            "--ir",
            str(args.ir),
            "--harness",
            str(args.harness),
            "--out-dir",
            str(build_dir),
            "--name",
            f"npc_{label.replace('-', '_')}",
            "--cc",
            args.cc,
            "--cxx-std",
            args.cxx_std,
            f"--opt={args.opt}",
            "--max-supernode",
            str(cap),
        ]
        if args.profile:
            build_argv.append("--profile")
        if args.skip_build:
            build_argv.append("--skip-build")
        proto_build.main(build_argv)
        build_json = build_dir / "build.json"
        build = json.loads(build_json.read_text())
        build["label"] = label
        builds.append(build)
        command = f"{shlex.quote(build['binary'])} {{image}}"
        prototype_args += ["--prototype", f"{label}={command}"]
        prototype_args += ["--sim-exe", f"{label}={build['binary']}"]
        prototype_args += ["--model-dir", f"{label}={build_dir / 'model'}"]
        prototype_args += ["--build-config", str(build_dir / "build-signature.txt")]
        prototype_args += ["--build-metadata", str(build_json)]

    (out_dir / "builds.json").write_text(json.dumps(builds, indent=2) + "\n")
    build_lines = [
        "| Variant | Cap | Build signature | Model src B | Sim .text B | Binary |",
        "|---|---:|---|---:|---:|---|",
    ]
    for build in builds:
        build_lines.append(
            "| {label} | {cap} | `{sig}` | {model} | {text} | `{binary}` |".format(
                label=build["label"],
                cap=build["max_supernode"],
                sig=build["build_signature"][:16],
                model=build["model_cpp_bytes"],
                text=build["sim_exe"]["text_bytes"],
                binary=build["binary"],
            )
        )
    (out_dir / "builds.md").write_text("\n".join(build_lines) + "\n")
    print("\n".join(build_lines))
    if args.build_only:
        return 0

    ab_argv = [
        "--image",
        str(args.image.resolve()),
        "--baseline",
        args.baseline,
        "--runs",
        str(args.runs),
        "--cpus",
        args.cpus,
        "--out-dir",
        str(out_dir),
        *prototype_args,
    ]
    if args.elf:
        ab_argv += ["--elf", args.elf]
    if args.gsim:
        ab_argv += ["--gsim", args.gsim]
    if args.timeout is not None:
        ab_argv += ["--timeout", str(args.timeout)]
    if args.no_check:
        ab_argv.append("--no-check")
    if args.notes:
        ab_argv += ["--notes", args.notes]
    for path in args.build_config:
        ab_argv += ["--build-config", path]
    return run_ab.main(ab_argv)


if __name__ == "__main__":
    sys.exit(main())
