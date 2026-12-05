#!/usr/bin/env python3
"""Fair interleaved A/B of the MT prototype against Verilator MT.

Every point is run once per round in a fixed order, one simulator at a time,
inside ``flock /home/abc/gsim-probe/bench.lock`` and ``taskset`` on the core
set of its thread count.  Wall/user/sys come from timestamps taken after the
bench lock is acquired; RSS is ``wait4 ru_maxrss``.  A golden mismatch stops
the run and records the first differing field.

Examples::

    python3 bench/mt/ab_mt.py --rounds 2 --cycles 200000
    python3 bench/mt/ab_mt.py --rounds 3
    python3 bench/mt/ab_mt.py --rounds 3 \
        --proto 1=out/mt/npc_t1 --proto 2=/path/npc_t2 \
        --proto-model 1=out/mt/model_t1 --proto-model 2=/path/model_t2
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

import common as mt


class RunStopped(Exception):
    def __init__(self, status: str, reason: str, detail: dict | None = None):
        super().__init__(reason)
        self.status = status
        self.reason = reason
        self.detail = detail or {}


def fmt(value, digits: int = 3) -> str:
    if value is None:
        return "-"
    return f"{value:.{digits}f}"


def wall_stats(values: list[float]) -> dict:
    vals = [value for value in values if value is not None]
    if not vals:
        return {"median": None, "min": None, "max": None}
    return {
        "median": statistics.median(vals),
        "min": min(vals),
        "max": max(vals),
    }


def spread_pct(values: list[float]) -> float | None:
    vals = [value for value in values if value is not None]
    if len(vals) < 2:
        return None
    median = statistics.median(vals)
    if median == 0:
        return None
    return (max(vals) - min(vals)) / median * 100.0


def build_points(args, cores: dict[int, str]) -> list[dict]:
    proto = mt.parse_mapping(args.proto, "--proto") or {1: str(mt.DEFAULT_PROTO_T1)}
    verilator = mt.parse_mapping(args.verilator, "--verilator")
    if not verilator and args.cycles is None:
        verilator = {
            1: str(mt.DEFAULT_VERILATOR_T1),
            2: str(mt.DEFAULT_VERILATOR_ROOT / "t2" / "npc_t2"),
            4: str(mt.DEFAULT_VERILATOR_ROOT / "t4" / "npc_t4"),
            8: str(mt.DEFAULT_VERILATOR_ROOT / "t8" / "npc_t8"),
        }
    if args.cycles is not None and verilator:
        raise SystemExit(
            "the Verilator NPC has no cycle limit, so --cycles is prototype-only; "
            "add --verilator 1=... only for full-image runs"
        )
    proto_models = mt.parse_mapping(args.proto_model, "--proto-model")
    verilator_models = mt.parse_mapping(args.verilator_model, "--verilator-model")
    if (
        1 not in proto_models
        and Path(proto[1]).resolve() == mt.DEFAULT_PROTO_T1.resolve()
    ):
        proto_models[1] = str(mt.DEFAULT_PROTO_MODEL_T1)
    env_all = dict(item.split("=", 1) for item in args.env)
    proto_env: dict[int, dict[str, str]] = {}
    for item in args.proto_env:
        thread, _, assignment = item.partition("=")
        key, _, value = assignment.partition("=")
        proto_env.setdefault(int(thread), {})[key] = value

    points: list[dict] = []
    for thread, path in proto.items():
        binary = Path(path).resolve()
        model = Path(proto_models[thread]).resolve() if thread in proto_models else None
        points.append(
            {
                "kind": "prototype",
                "thread": thread,
                "label": f"prototype-t{thread}",
                "binary": str(binary),
                "binary_sha256": mt.sha256_file(binary) if binary.is_file() else None,
                "text": mt.text_bytes(binary) if binary.is_file() else {},
                "model_source": mt.model_source_size(model),
                "env": {**env_all, **proto_env.get(thread, {})},
                "cores": cores[thread],
            }
        )
    for thread, path in verilator.items():
        binary = Path(path).resolve()
        model = Path(verilator_models[thread]).resolve() if thread in verilator_models else None
        points.append(
            {
                "kind": "verilator",
                "thread": thread,
                "label": f"verilator-t{thread}",
                "binary": str(binary),
                "binary_sha256": mt.sha256_file(binary) if binary.is_file() else None,
                "text": mt.text_bytes(binary) if binary.is_file() else {},
                "model_source": mt.model_source_size(model),
                "env": {},
                "cores": cores[thread],
            }
        )
    for point in points:
        if point["binary_sha256"] is None:
            raise SystemExit(f"missing simulator binary {point['binary']}")
    return sorted(points, key=lambda p: (p["thread"], p["kind"] != "prototype"))


def check_golden(record: dict, ctx: dict) -> dict | None:
    fields = record["fields"]
    if ctx["cycles"] is None:
        return mt.compare_fields(fields, mt.GOLDEN)
    checks = (
        ("uart_bytes", mt.PREFIX_BYTES, fields["uart_bytes"]),
        ("uart_sha256", ctx["prefix_sha"], fields["uart_sha256"]),
        ("cycles", ctx["cycles"], fields["cycles"]),
        ("trap", None, fields["trap"]),
    )
    for field, expected, observed in checks:
        if expected != observed:
            return {"field": field, "expected": expected, "observed": observed}
    if fields["exit_code"] not in (0, 1):
        return {
            "field": "exit_code",
            "expected": [0, 1],
            "observed": fields["exit_code"],
        }
    return None


def execute(ctx: dict, point: dict, batch: int, index: int) -> dict:
    run_dir = (
        Path(ctx["out_dir"]) / f"batch-{batch}" / point["label"] / f"run{index}"
    )
    cores = [int(item) for item in point["cores"].split(",")]
    attempts: list[dict] = []
    for attempt in range(1, 4):
        busy = mt.wait_quiet(cores, ctx["idle_timeout"])
        if busy:
            raise RunStopped(
                "blocked",
                f"{point['label']}: cores {point['cores']} busy",
                {"busy": busy},
            )
        record = mt.run_once(
            ctx["lock"],
            point["cores"],
            Path(point["binary"]),
            Path(ctx["image"]),
            ctx["cycles"],
            run_dir,
            ctx["timeout"],
            point["env"],
            uart_from_stderr=point["kind"] == "verilator",
        )
        record.pop("uart", None)
        record["batch"] = batch
        record["index"] = index
        record["attempt"] = attempt
        wall = record["wall_s"]
        user = record["user_s"] or 0.0
        wall_over_user = wall / user if user > 0 else None
        user_over_wall = user / wall if wall > 0 else None
        threads = point["thread"]
        record["sanity"] = {
            "wall_over_user": wall_over_user,
            "user_over_wall": user_over_wall,
            "wall_user_ok": wall_over_user is not None and wall_over_user <= 1.15,
            "cpu_width_ok": user_over_wall is not None
            and user_over_wall <= threads + 0.15,
            "parallel_used": None if threads == 1 else (user_over_wall or 0) >= 1.0,
        }
        attempts.append(record)
        mismatch = check_golden(record, ctx)
        record["golden_ok"] = mismatch is None
        record["golden_mismatch"] = mismatch
        if mismatch is not None:
            raise RunStopped(
                "golden-mismatch",
                f"{point['label']}: first differing field {mismatch['field']}",
                {"point": point["label"], "run": record, "mismatch": mismatch,
                 "attempts": attempts},
            )
        if record["sanity"]["wall_user_ok"] and record["sanity"]["cpu_width_ok"]:
            break
        if attempt == 3:
            record["invalid"] = True
    record["attempts"] = len(attempts)
    return record


def run_rounds(
    ctx: dict,
    points: list[dict],
    round_count: int,
    batch: int,
    batches: dict[str, list[list[dict]]],
) -> None:
    for _ in range(round_count):
        for point in points:
            label = point["label"]
            while len(batches[label]) < batch:
                batches[label].append([])
            runs = batches[label][batch - 1]
            runs.append(execute(ctx, point, batch, len(runs) + 1))


def point_summary(ctx: dict, point: dict, batches: list[list[dict]]) -> dict:
    def valid(run: dict) -> bool:
        return not run.get("invalid") and not run.get("timed_out")

    if not any(batches):
        return {
            "batches": 0,
            "runs": [],
            "wall_s": wall_stats([]),
            "variance_pct": None,
            "variance_ok": False,
            "valid": False,
            "discarded_batches": [],
        }
    chosen = batches[-1]
    chosen_spread = spread_pct([run["wall_s"] for run in chosen])
    for candidate in batches:
        candidate_spread = spread_pct([run["wall_s"] for run in candidate])
        if all(valid(run) for run in candidate) and (
            chosen_spread is None or (candidate_spread or 0) <= chosen_spread
        ):
            chosen = candidate
            chosen_spread = candidate_spread
    walls = [run["wall_s"] for run in chosen if valid(run)]
    return {
        "batches": len(batches),
        "runs": chosen,
        "wall_s": wall_stats(walls),
        "variance_pct": chosen_spread,
        "variance_ok": chosen_spread is not None
        and chosen_spread <= ctx["variance"] * 100.0,
        "valid": bool(walls) and all(valid(run) for run in chosen),
        "discarded_batches": batches[:-1] if len(batches) > 1 else [],
    }


def markdown(payload: dict) -> str:
    ctx = payload["context"]
    points = payload["points"]
    by_label = {point["label"]: point for point in points}
    summaries = payload["summary"]
    base_proto = None
    base_verilator_t1 = None
    verilator_wall = {}
    for label, summary in summaries.items():
        point = by_label[label]
        median = summary["wall_s"]["median"]
        if median is None:
            continue
        if point["kind"] == "prototype" and point["thread"] == 1:
            base_proto = median
        if point["kind"] == "verilator" and point["thread"] == 1:
            base_verilator_t1 = median
        if point["kind"] == "verilator":
            verilator_wall[point["thread"]] = median

    lines = [
        "# MT fair A/B",
        "",
        f"- status: **{payload['status']}**",
        f"- created: {payload['created']}",
        f"- image: `{ctx['image']}` sha256 `{payload['image_sha256']}`",
        f"- lock: `{ctx['lock']}`; one simulator at a time",
        f"- rounds: {ctx['rounds']}"
        + (f"; cycles: {ctx['cycles']}" if ctx["cycles"] else "; full image"),
        f"- published Stage 4b T=1 reference: {ctx['published_t1']} s",
        "",
        "## Verilator build verification",
        "",
        "| T | binary sha256 | declared --threads | meta sha256 | ok |",
        "|---:|---|---|---|---|",
    ]
    for check in payload["verilator_checks"]:
        lines.append(
            f"| {check['thread']} | `{(check['binary_sha256'] or '-')[:16]}` | "
            f"{check['declared']} | `{(check['meta_sha256'] or '-')[:16]}` | "
            f"{'yes' if check['ok'] else 'NO'} |"
        )
    lines += [
        "",
        "## Timing",
        "",
        "| point | T | cores | wall min | wall median | wall max | var % | "
        "user s | sys s | RSS KiB | vs proto T1 | vs V T1 | vs V same T | "
        "scaling | user/wall | wall/user | lock wait | golden |",
        "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for label in [point["label"] for point in points]:
        if label not in summaries:
            continue
        point = by_label[label]
        summary = summaries[label]
        wall = summary["wall_s"]
        runs = summary["runs"]
        user = wall_stats([run["user_s"] for run in runs])["median"]
        sys_ = wall_stats([run["sys_s"] for run in runs])["median"]
        rss = wall_stats([run["rss_kb"] for run in runs])["median"]
        user_wall = wall_stats([run["sanity"]["user_over_wall"] for run in runs])["median"]
        wall_user = wall_stats([run["sanity"]["wall_over_user"] for run in runs])["median"]
        lock_wait = wall_stats([run["lock_wait_s"] for run in runs])["median"]
        median = wall["median"]

        def ratio(value, base):
            if value is None or base in (None, 0):
                return "-"
            return f"{base / value:.3f}x"

        same = verilator_wall.get(point["thread"])
        own = summaries.get(f"{point['kind']}-t1", {}).get("wall_s", {}).get("median")
        golden = "ok" if all(run["golden_ok"] for run in runs) else "MISMATCH"
        lines.append(
            f"| {label} | {point['thread']} | {point['cores']} | "
            f"{fmt(wall['min'])} | {fmt(median)} | {fmt(wall['max'])} | "
            f"{fmt(summary['variance_pct'], 2)} | "
            f"{fmt(user)} | {fmt(sys_)} | {fmt(rss, 0)} | "
            f"{ratio(median, base_proto)} | {ratio(median, base_verilator_t1)} | "
            f"{ratio(median, same)} | {ratio(median, own)} | "
            f"{fmt(user_wall, 2)} | {fmt(wall_user)} | {fmt(lock_wait, 2)} | {golden} |"
        )

    lines += ["", "## Gate view", ""]
    proto = {p["thread"]: summaries.get(p["label"], {}) for p in points if p["kind"] == "prototype"}
    proto_t1 = proto.get(1, {}).get("wall_s", {}).get("median")
    for thread in sorted(proto):
        median = proto[thread]["wall_s"]["median"]
        if median is None:
            continue
        parts = [f"prototype T={thread}: {fmt(median)} s"]
        if proto_t1:
            parts.append(f"{proto_t1 / median:.3f}x vs proto T=1")
        if thread in verilator_wall:
            parts.append(f"{verilator_wall[thread] / median:.3f}x vs Verilator T={thread}")
        if thread == 1 and ctx["cycles"] is None:
            parts.append(
                f"{ctx['published_t1'] / median:.3f}x vs published "
                f"{ctx['published_t1']} s"
            )
        lines.append("- " + "; ".join(parts))
    for thread in sorted(verilator_wall):
        median = verilator_wall[thread]
        proto_median = proto.get(thread, {}).get("wall_s", {}).get("median")
        if proto_median:
            lines.append(
                f"- Verilator T={thread}: {fmt(median)} s; prototype T={thread} is "
                f"{median / proto_median:.3f}x faster"
            )
        else:
            lines.append(f"- Verilator T={thread}: {fmt(median)} s")

    lines += [
        "",
        "## Sanity and retries",
        "",
        f"- variance threshold: {ctx['variance'] * 100:.1f}%; "
        f"retries per point: {ctx['retries']}",
        "- accepted only when wall/user <= 1.15 and user/wall <= T + 0.15",
    ]
    for label in [point["label"] for point in points]:
        if label not in summaries:
            lines.append(f"- {label}: not run (stopped early)")
            continue
        summary = summaries[label]
        notes = []
        if summary["batches"] > 1:
            notes.append(f"{summary['batches']} batches")
        if not summary["variance_ok"]:
            notes.append("variance above threshold")
        if not summary["valid"]:
            notes.append("invalid runs")
        if notes:
            lines.append(f"- {label}: {', '.join(notes)}")
    if payload.get("stop"):
        lines += ["", "## Stopped", "", json.dumps(payload["stop"], indent=2)]
    lines += ["", "## Order", ""]
    lines.append(", ".join(point["label"] for point in points))
    lines += ["", "## Reproduce", "", "```sh"]
    for label in [point["label"] for point in points]:
        if label not in summaries:
            continue
        point = by_label[label]
        sample = summaries[label]["runs"]
        if sample:
            lines.append(shlex.join(sample[0]["command"]))
    lines += ["```", ""]
    return "\n".join(lines)


def write_outputs(payload: dict) -> None:
    out_dir = Path(payload["context"]["out_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(json.dumps(payload, indent=2) + "\n")
    (out_dir / "report.md").write_text(markdown(payload))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path, default=mt.DEFAULT_IMAGE)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--cycles", type=int, default=None)
    parser.add_argument("--proto", action="append", default=[], metavar="T=PATH")
    parser.add_argument("--verilator", action="append", default=[], metavar="T=PATH")
    parser.add_argument("--proto-model", action="append", default=[], metavar="T=DIR")
    parser.add_argument("--verilator-model", action="append", default=[], metavar="T=DIR")
    parser.add_argument("--cores", action="append", default=[], metavar="T=LIST")
    parser.add_argument("--lock", type=Path, default=mt.BENCH_LOCK)
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--timeout", type=float, default=900.0)
    parser.add_argument("--idle-timeout", type=float, default=600.0)
    parser.add_argument("--variance", type=float, default=0.03)
    parser.add_argument("--retries", type=int, default=1)
    parser.add_argument("--env", action="append", default=[], metavar="K=V")
    parser.add_argument("--proto-env", action="append", default=[], metavar="T=K=V")
    parser.add_argument("--published-t1", type=float, default=mt.PUBLISHED_T1_WALL)
    parser.add_argument(
        "--verilator-results",
        type=Path,
        default=mt.ROOT / "bench" / "results" / "mt" / "verilator",
    )
    parser.add_argument(
        "--verilator-objdir-root",
        type=Path,
        default=Path("/home/abc/gsim-sv-proto-m1/out/mt/verilator"),
    )
    parser.add_argument("--notes", default="")
    args = parser.parse_args(argv)

    image = args.image.resolve()
    if not image.is_file():
        parser.error(f"image {image} does not exist")
    if args.cycles is not None and args.cycles != mt.PREFIX_CYCLES:
        parser.error(f"--cycles must be {mt.PREFIX_CYCLES}: only that golden exists")
    if args.rounds < 1:
        parser.error("--rounds must be >= 1")

    golden = mt.DEFAULT_GOLDEN.read_bytes()
    prefix_golden = golden[: mt.PREFIX_BYTES]
    prefix_sha = mt.sha256_bytes(prefix_golden)
    if prefix_sha != mt.PREFIX_SHA256:
        parser.error(f"prefix golden sha {prefix_sha} != {mt.PREFIX_SHA256}")

    cores = mt.parse_cores(args.cores)
    points = build_points(args, cores)
    for point in points:
        if point["kind"] == "verilator" and point["model_source"] is None:
            obj_root = args.verilator_objdir_root / f"t{point['thread']}"
            candidates = sorted(obj_root.glob("obj_dir*"))
            if candidates:
                point["model_source"] = mt.model_source_size(candidates[0])

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = (
        args.out_dir
        or mt.ROOT / "bench" / "results" / "mt" / f"ab-{stamp}"
    ).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    ctx = {
        "image": str(image),
        "rounds": args.rounds,
        "cycles": args.cycles,
        "lock": str(args.lock),
        "out_dir": str(out_dir),
        "variance": args.variance,
        "retries": args.retries,
        "idle_timeout": args.idle_timeout,
        "timeout": args.timeout,
        "published_t1": args.published_t1,
        "prefix_sha": prefix_sha,
        "notes": args.notes,
    }
    payload = {
        "schema": mt.SCHEMA,
        "created": datetime.now(timezone.utc).isoformat(),
        "status": "running",
        "context": ctx,
        "host": {
            "nproc": os.cpu_count(),
            "loadavg": list(os.getloadavg()),
        },
        "image": str(image),
        "image_sha256": mt.sha256_file(image),
        "golden": dict(mt.GOLDEN),
        "prefix": {"bytes": mt.PREFIX_BYTES, "sha256": mt.PREFIX_SHA256},
        "cores": cores,
        "order": [point["label"] for point in points],
        "points": points,
        "verilator_checks": [],
        "summary": {},
        "stop": None,
    }

    for point in points:
        if point["kind"] != "verilator":
            continue
        detail = mt.verilator_threads_check(
            point["thread"], Path(point["binary"]), args.verilator_results
        )
        payload["verilator_checks"].append(detail)
    refused = [item for item in payload["verilator_checks"] if not item["ok"]]
    if refused:
        payload["status"] = "refused"
        payload["stop"] = {
            "reason": "Verilator build meta/log does not match the requested --threads",
            "checks": refused,
        }
        write_outputs(payload)
        print(f"REFUSED: {payload['stop']['reason']}")
        for item in refused:
            print(f"  T={item['thread']}: declared {item['declared']} "
                  f"meta_sha={item['meta_sha256']} binary_sha={item['binary_sha256']}")
        print(f"report: {out_dir / 'report.md'}")
        return 3

    batches: dict[str, list[list[dict]]] = {point["label"]: [] for point in points}
    try:
        run_rounds(ctx, points, args.rounds, 1, batches)
        for point in points:
            payload["summary"][point["label"]] = point_summary(
                ctx, point, batches[point["label"]]
            )
        for attempt in range(1, args.retries + 1):
            pending = [
                point
                for point in points
                if not payload["summary"][point["label"]]["variance_ok"]
                or not payload["summary"][point["label"]]["valid"]
            ]
            if not pending:
                break
            run_rounds(ctx, pending, args.rounds, attempt + 1, batches)
            for point in pending:
                payload["summary"][point["label"]] = point_summary(
                    ctx, point, batches[point["label"]]
                )
    except RunStopped as stop:
        payload["status"] = stop.status
        payload["stop"] = {
            "reason": stop.reason,
            **stop.detail,
        }
        for label, point_batches in batches.items():
            if point_batches:
                payload["summary"][label] = point_summary(
                    ctx, next(p for p in points if p["label"] == label), point_batches
                )
        write_outputs(payload)
        print(f"STOPPED ({stop.status}): {stop.reason}")
        if stop.detail.get("mismatch"):
            print(json.dumps(stop.detail["mismatch"], indent=2))
        print(f"report: {out_dir / 'report.md'}")
        return 2 if stop.status == "golden-mismatch" else 4

    all_ok = True
    for label, summary in payload["summary"].items():
        if not summary["valid"]:
            all_ok = False
        if not summary["variance_ok"]:
            all_ok = False
    payload["status"] = "ok" if all_ok else "variance"
    write_outputs(payload)
    print((out_dir / "report.md").read_text())
    print(f"json:   {out_dir / 'results.json'}")
    print(f"report: {out_dir / 'report.md'}")
    return 0 if all_ok else 5


if __name__ == "__main__":
    sys.exit(main())
