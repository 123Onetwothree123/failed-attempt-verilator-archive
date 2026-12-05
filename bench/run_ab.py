#!/usr/bin/env python3
"""Interleaved A/B benchmark for NPC simulator backends."""

from __future__ import annotations

import argparse
import json
import re
import shlex
import socket
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_one  # noqa: E402

SCHEMA = "gsim-sv-bench-ab-v1"
CHECK_FIELDS = ("uart_sha256", "halt_pc", "halt_code", "cycles", "trap", "exit_code")


def parse_command(text: str) -> list[str]:
    return shlex.split(text)


def parse_mapping(items: list[str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for item in items:
        key, _, value = item.partition("=")
        mapping[key] = value
    return mapping


def parse_prototypes(items: list[str]) -> dict[str, str]:
    prototypes: dict[str, str] = {}
    pattern = re.compile(r"^([A-Za-z][A-Za-z0-9_.-]*)=(.*)$", re.S)
    for item in items:
        match = pattern.match(item)
        name, command = (match.group(1), match.group(2)) if match else ("prototype", item)
        if name in prototypes:
            raise SystemExit(f"duplicate prototype name: {name}")
        prototypes[name] = command
    return prototypes


def compute_deltas(candidates: dict, reference_name: str) -> dict:
    if reference_name not in candidates:
        return {}
    ref = candidates[reference_name]
    ref_cycles = next(
        (run["cycles"] for run in ref["runs"] if run.get("cycles") is not None), None
    )
    ref_wall = ref["summary"]["wall_s"]["median"]
    deltas = {}
    for name, candidate in candidates.items():
        cycles = next(
            (run["cycles"] for run in candidate["runs"] if run.get("cycles") is not None),
            None,
        )
        wall = candidate["summary"]["wall_s"]["median"]
        deltas[name] = {
            "cycles_delta": (
                cycles - ref_cycles
                if cycles is not None and ref_cycles is not None
                else None
            ),
            "cycles_ratio": (
                cycles / ref_cycles
                if cycles is not None and ref_cycles not in (None, 0)
                else None
            ),
            "wall_speedup": (
                ref_wall / wall if ref_wall and wall not in (None, 0) else None
            ),
            "sim_text_bytes": candidate["sim_exe"]["text_bytes"],
            "model_source_bytes": candidate["model_source"]["bytes"],
        }
    return deltas


def summarize(runs: list[dict]) -> dict:
    def stat(key: str) -> dict:
        values = [run[key] for run in runs if run.get(key) is not None]
        if not values:
            return {"median": None, "min": None, "max": None}
        return {
            "median": statistics.median(values),
            "min": min(values),
            "max": max(values),
        }

    return {
        "wall_s": stat("wall_s"),
        "user_s": stat("user_s"),
        "sys_s": stat("sys_s"),
        "cycles": stat("cycles"),
    }


def compare(reference: dict, candidates: dict, enabled: bool) -> dict:
    mismatches: list[dict] = []
    if not enabled:
        return {"enabled": False, "passed": True, "mismatches": []}

    ref_runs = reference["runs"]
    if not ref_runs:
        return {
            "enabled": True,
            "passed": False,
            "mismatches": [{"kind": "missing-reference"}],
        }
    base = ref_runs[0]

    for run in ref_runs[1:]:
        for field in CHECK_FIELDS:
            if run.get(field) != base.get(field):
                mismatches.append(
                    {
                        "kind": "reference-nondeterministic",
                        "simulator": reference["name"],
                        "run": run["index"],
                        "field": field,
                        "reference": base.get(field),
                        "observed": run.get(field),
                    }
                )

    for name, candidate in candidates.items():
        runs = candidate["runs"]
        if not runs:
            mismatches.append({"kind": "missing-candidate", "simulator": name})
            continue
        first = runs[0]
        for run in runs[1:]:
            for field in CHECK_FIELDS:
                if run.get(field) != first.get(field):
                    mismatches.append(
                        {
                            "kind": "candidate-nondeterministic",
                            "simulator": name,
                            "run": run["index"],
                            "field": field,
                            "reference": first.get(field),
                            "observed": run.get(field),
                        }
                    )
        for run in runs:
            for field in CHECK_FIELDS:
                if run.get(field) != base.get(field):
                    mismatches.append(
                        {
                            "kind": "mismatch",
                            "simulator": name,
                            "run": run["index"],
                            "field": field,
                            "reference": base.get(field),
                            "observed": run.get(field),
                        }
                    )
    return {
        "enabled": True,
        "reference": reference["name"],
        "passed": not mismatches,
        "mismatches": mismatches,
    }


def fmt(value, digits: int = 3) -> str:
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def markdown_table(candidates: dict, reference_name: str, checks: dict) -> str:
    lines = [
        "| Simulator | Runs | Wall median s | Wall min/max s | User median s | Cycles | Halt PC | UART sha256 | Sim .text B | Model src B | Check |",
        "|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|",
    ]
    ref_wall = candidates[reference_name]["summary"]["wall_s"]["median"] if reference_name in candidates else None
    for name, candidate in candidates.items():
        runs = candidate["runs"]
        summary = candidate["summary"]
        cycles = runs[0]["cycles"] if runs else None
        pc = runs[0]["halt_pc_hex"] if runs else None
        uart = runs[0]["uart_sha256"][:16] if runs else None
        text = candidate["sim_exe"]["text_bytes"]
        model = candidate["model_source"]["bytes"]
        wall = summary["wall_s"]
        speed = "-"
        if ref_wall and wall["median"]:
            speed = f"{ref_wall / wall['median']:.2f}x"
        status = "ok"
        if not runs:
            status = "missing"
        elif runs[0]["trap"] != "good" or runs[0]["exit_code"] != 0:
            status = "bad-run"
        elif checks.get("enabled") and not checks.get("passed"):
            status = "MISMATCH"
        lines.append(
            "| {name} | {runs} | {median} | {lo}/{hi} | {user} | {cycles} | {pc} | {uart} | {text} | {model} | {status} ({speed}) |".format(
                name=name,
                runs=len(runs),
                median=fmt(wall["median"]),
                lo=fmt(wall["min"]),
                hi=fmt(wall["max"]),
                user=fmt(summary["user_s"]["median"]),
                cycles=fmt(cycles),
                pc=pc or "-",
                uart=uart or "-",
                text=fmt(text),
                model=fmt(model),
                status=status,
                speed=speed,
            )
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--elf", default=None)
    parser.add_argument("--baseline", required=True, help="baseline command; {image} placeholder or image appended")
    parser.add_argument("--gsim", default=None, help="GSIM command")
    parser.add_argument(
        "--prototype",
        action="append",
        default=[],
        metavar="[NAME=]COMMAND",
        help="optional prototype command; repeat for multiple variants",
    )
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--cpus", default="2")
    parser.add_argument("--timeout", type=float, default=None)
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--uart-stream", choices=("auto", "stdout", "stderr"), default="auto")
    parser.add_argument("--sim-exe", action="append", default=[], metavar="NAME=PATH")
    parser.add_argument("--model-dir", action="append", default=[], metavar="NAME=PATH")
    parser.add_argument("--no-check", action="store_true")
    parser.add_argument("--notes", default="")
    parser.add_argument("--build-config", action="append", default=[], metavar="PATH")
    parser.add_argument("--build-metadata", action="append", default=[], metavar="PATH")
    parser.add_argument("--env", action="append", default=[], metavar="KEY=VALUE")
    args = parser.parse_args(argv)

    image = args.image.resolve()
    elf = run_one.resolve_elf(image, args.elf)
    commands = {"baseline": args.baseline}
    if args.gsim:
        commands["gsim"] = args.gsim
    for name, command in parse_prototypes(args.prototype).items():
        if name in commands:
            raise SystemExit(f"prototype name collides with another candidate: {name}")
        commands[name] = command

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = (args.out_dir or Path("bench") / "results" / f"ab-{stamp}").resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    env_extra: dict[str, str] = {}
    for item in args.env:
        key, _, value = item.partition("=")
        env_extra[key] = value
    sim_exes = parse_mapping(args.sim_exe)
    model_dirs = parse_mapping(args.model_dir)

    candidates: dict[str, dict] = {}
    for index in range(args.runs):
        for name, command_text in commands.items():
            round_dir = out_dir / f"round-{index + 1:02d}" / name
            result = run_one.run_sim(
                name,
                image,
                parse_command(command_text),
                runs=1,
                cpus=args.cpus,
                timeout=args.timeout,
                out_dir=round_dir,
                elf=elf,
                uart_stream=args.uart_stream,
                env_extra=env_extra,
                sim_exe=Path(sim_exes[name]) if name in sim_exes else None,
                model_dir=Path(model_dirs[name]) if name in model_dirs else None,
            )
            candidates.setdefault(
                name,
                {
                    "name": name,
                    "command": result["command"],
                    "sim_exe": result["sim_exe"],
                    "image_text": result["image_text"],
                    "model_source": result["model_source"],
                    "runs": [],
                },
            )
            candidates[name]["runs"].append(result["runs"][0])

    for candidate in candidates.values():
        candidate["summary"] = summarize(candidate["runs"])

    checks = compare(candidates["baseline"], candidates, not args.no_check)
    build_files = {}
    for path_text in args.build_config:
        path = Path(path_text)
        if path.is_file():
            build_files[str(path)] = run_one.sha256_file(path)

    build_metadata = {}
    for path_text in args.build_metadata:
        path = Path(path_text)
        if path.is_file():
            try:
                build_metadata[str(path)] = json.loads(path.read_text())
            except json.JSONDecodeError as error:
                build_metadata[str(path)] = {"error": str(error)}

    deltas = compute_deltas(candidates, "baseline")
    payload = {
        "schema": SCHEMA,
        "created": datetime.now(timezone.utc).isoformat(),
        "host": {
            "hostname": socket.gethostname(),
            "platform": sys.platform,
        },
        "image": {
            "path": str(image),
            "sha256": run_one.sha256_file(image),
            "bytes": image.stat().st_size,
            "elf": str(elf) if elf else None,
        },
        "options": {
            "runs": args.runs,
            "cpus": args.cpus,
            "uart_stream": args.uart_stream,
            "no_check": args.no_check,
        },
        "build_config": build_files,
        "build_metadata": build_metadata,
        "notes": args.notes,
        "candidates": candidates,
        "deltas": deltas,
        "checks": checks,
    }

    json_path = out_dir / "results.json"
    json_path.write_text(json.dumps(payload, indent=2) + "\n")
    table = markdown_table(candidates, "baseline", checks)
    (out_dir / "report.md").write_text(table)
    print(table)
    print(f"json:   {json_path}")
    print(f"report: {out_dir / 'report.md'}")
    if checks["enabled"] and not checks["passed"]:
        print(f"check failed: {len(checks['mismatches'])} mismatch(es)")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
