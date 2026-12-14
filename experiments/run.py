"""Run a benchmark suite, one model and graph per isolated solver process."""

import argparse
import csv
import hashlib
import json
import math
import os
import subprocess
import sys
import time
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from experiments.preflight import (
    CONFIG_PATH, ROOT, atomic_write, environment_snapshot, utc_now, write_json,
)


INSTANCE_PATH = ROOT / "experiments" / "instances.json"
MODELS = ("BM", "BB", "BQM", "BQB")
SUITES = ("example", "pilot", "shortened", "full")
MODE_CHOICES = {
    "default": ("paper_faithful",),
    "legacy": ("legacy",),
    "both": ("paper_faithful", "legacy"),
}
CSV_FIELDS = (
    "panel", "attempted_panel", "instance", "group", "instance_index", "config", "model", "mode",
    "legacy_switch_changes_model", "attempt", "status", "model_status", "solver_status",
    "stage", "objective", "mu", "optimal", "has_incumbent", "verification", "verified",
    "lower_bound", "upper_bound", "gap", "iterations", "iteration_count", "runtime_seconds",
    "wall_seconds", "exit_code", "error", "started_at_utc", "finished_at_utc", "environment",
    "attempt_directory", "instance_sha256", "time_limit_seconds", "iteration_limit",
)
RUNNER_FAILURES = {"process_error", "error", "interrupted"}
VERIFIED_OPTIMA = {"optimal", "tolerance_qualified"}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


@contextmanager
def output_lock(output):
    """Allow one runner to update an output directory, releasing on process exit."""
    output.mkdir(parents=True, exist_ok=True)
    with (output / ".runner.lock").open("a+b") as stream:
        if stream.tell() == 0:
            stream.write(b"\x00")
            stream.flush()
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError(f"Another benchmark runner is using {output}") from exc
        yield


def select_entries(manifest, settings, panel, configs):
    rows = [row for row in manifest["instances"] if panel in row["panels"]]
    if len(rows) != manifest["panels"][panel] or len({r["instance"] for r in rows}) != len(rows):
        raise ValueError(f"Instance manifest has incorrect coverage for {panel}")
    return [
        {
            "panel": panel,
            "instance": row["instance"],
            "group": row["group"],
            "instance_index": row["instance_index"],
            "instance_path": row["path"],
            "instance_sha256": row["sha256"],
            "time_limit_seconds": settings["time_limit_seconds"],
            "iteration_limit": settings["iteration_limit"],
            **config,
        }
        for row in rows for config in configs
    ]


def validate_instances(entries):
    for name, expected in {r["instance_path"]: r["instance_sha256"] for r in entries}.items():
        actual = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError(f"Instance checksum mismatch for {name}")


def entry_key(entry):
    return entry["instance"], entry["config"]


def register_plan(output, entries):
    path = output / "plan.json"
    saved = read_json(path) if path.exists() else []
    plan = {(row["panel"], *entry_key(row)): row for row in saved}
    underlying = {entry_key(row): row for row in saved}
    for entry in entries:
        key = entry_key(entry)
        if key in underlying and underlying[key] != {**entry, "panel": underlying[key]["panel"]}:
            raise ValueError(f"The saved plan for {key} differs. Use a new output directory.")
        plan[(entry["panel"], *key)] = entry
    write_json(path, list(plan.values()))
    return plan


def job_directory(output, entry):
    return output / "attempts" / entry["config"] / entry["instance"]


def rows_from_disk(output, plan):
    history = {}
    for key, entry in {entry_key(row): row for row in plan.values()}.items():
        history[key] = []
        for path in sorted(job_directory(output, entry).glob("attempt-*")):
            metadata_path = path / "attempt.json"
            if not metadata_path.exists():
                continue
            record_path = path / "record.json"
            if record_path.exists():
                history[key].append(read_json(record_path))
                continue
            attempt = read_json(metadata_path)
            process_path = path / "process.json"
            if process_path.exists():
                process = read_json(process_path)
            else:
                process = {"runner_status": "interrupted", "error": "Runner stopped before recording child exit"}
            history[key].append(record_attempt(path, attempt, process))
    return history


def write_tables(output, plan, history):
    coverage = []
    for entry in plan.values():
        records = history[entry_key(entry)]
        coverage.append({**records[-1], "panel": entry["panel"]} if records else {**entry, "status": "missing"})

    def save(path, rows):
        def write(stream):
            writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS, lineterminator="\n")
            writer.writeheader()
            for row in rows:
                writer.writerow({
                    field: str(row[field]).lower() if isinstance(row.get(field), bool) else row.get(field)
                    for field in CSV_FIELDS
                })

        atomic_write(path, write)

    save(output / "results.csv", [row for records in history.values() for row in records])
    save(output / "coverage.csv", coverage)


def solver_command(entry, directory):
    command = [
        sys.executable, "-u", str(ROOT / "solve_instance.py"),
        "--instance", str(ROOT / entry["instance_path"]), "--model", entry["model"],
        "--time-limit", str(entry["time_limit_seconds"]),
        "--iteration-limit", str(entry["iteration_limit"]),
        "--output-dir", str(directory / "solutions"), "--json-out", str(directory / "solver.json"),
    ]
    if entry["mode"] == "legacy":
        command.append("--legacy")
    return command


def run_attempt(output, entry, invocation, settings):
    root = job_directory(output, entry)
    previous = [int(path.name.removeprefix("attempt-")) for path in root.glob("attempt-*")]
    number = max(previous, default=0) + 1
    directory = root / f"attempt-{number:06d}"
    directory.mkdir(parents=True)
    command = solver_command(entry, directory)
    attempt = {
        **entry,
        "attempt": number,
        "started_at_utc": utc_now(),
        "environment": invocation.relative_to(output).as_posix(),
        "attempt_directory": directory.relative_to(output).as_posix(),
        "command": command,
    }
    write_json(directory / "attempt.json", attempt)
    process = {"exit_code": None}
    before = time.monotonic()
    env = {**os.environ, "PYTHONHASHSEED": settings["python_hash_seed"]}
    wall_limit = entry["time_limit_seconds"] + settings["wall_clock_grace_seconds"]
    try:
        with (directory / "stdout.log").open("wb") as stdout, (directory / "stderr.log").open("wb") as stderr:
            result = subprocess.run(
                command, cwd=directory, env=env, stdin=subprocess.DEVNULL,
                stdout=stdout, stderr=stderr, timeout=wall_limit, check=False,
            )
            process["exit_code"] = result.returncode
    except subprocess.TimeoutExpired:
        process.update(runner_status="timeout", error=f"Process reached the {wall_limit}s wall-clock limit")
    except OSError as exc:
        process.update(runner_status="process_error", error=f"{type(exc).__name__}: {exc}")
    except KeyboardInterrupt:
        process.update(runner_status="interrupted", error="Keyboard interrupt")
        raise
    finally:
        process.update(wall_seconds=time.monotonic() - before, finished_at_utc=utc_now())
        write_json(directory / "process.json", process)
        record = record_attempt(directory, attempt, process)
    return record


def read_solver_result(directory, attempt):
    rows = read_json(directory / "solver.json")
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise ValueError("Expected exactly one solver result object")
    row = rows[0]
    if (row.get("model"), row.get("mode"), Path(row.get("instance", "")).stem) != (
        attempt["model"], attempt["mode"], attempt["instance"],
    ):
        raise ValueError("Solver result does not match the graph, model, or mode of the attempt")
    if not isinstance(row.get("status"), str):
        raise ValueError("Solver result is missing status")
    for field in ("objective", "mu", "lower_bound", "upper_bound", "iterations", "iteration_count", "time_s"):
        value = row.get(field)
        if value is not None and (type(value) not in (int, float) or not math.isfinite(value)):
            raise ValueError(f"Invalid numeric value for {field}")
    if (row.get("optimal") or row["status"] == "optimal solution") and (
        row.get("objective") is None or row.get("mu") is None
    ):
        raise ValueError("Optimal result is missing objective or period")
    return row


def classify_status(result, process, verified):
    if process.get("runner_status"):
        return process["runner_status"]
    if not result:
        return "process_error"
    status = result["status"].lower()
    if "time limit" in status:
        return "timeout"
    if "iteration limit" in status:
        return "iteration_limit"
    if result.get("optimal") or status == "optimal solution":
        if verified is not True:
            return "verification_failed"
        if process.get("exit_code") != 0:
            return "process_error"
        if result.get("solver_status") == "integer optimal, tolerance":
            return "tolerance_qualified"
        return "optimal"
    if status == "error":
        return "error"
    return "solver_error"


def record_attempt(directory, attempt, process):
    try:
        result = read_solver_result(directory, attempt)
        result_error = None
    except (OSError, TypeError, ValueError) as exc:
        result = {}
        result_error = f"No usable solver result ({exc})"
    verification = result.get("verification")
    verified = None if verification in (None, "", "not attempted", "verification error") else (
        verification == "verification successful"
    )
    status = classify_status(result, process, verified)
    record = {field: attempt[field] for field in CSV_FIELDS if field in attempt}
    record.update({field: result.get(field) for field in (
        "solver_status", "stage", "objective", "mu", "has_incumbent", "optimal",
        "lower_bound", "upper_bound", "iterations", "iteration_count",
    )})
    bounds = record["lower_bound"], record["upper_bound"]
    gap = bounds[1] - bounds[0] if None not in bounds else None
    record.update(
        attempted_panel=attempt["panel"], status=status, model_status=result.get("status"),
        verification=verification, verified=verified,
        gap=gap if gap is not None and math.isfinite(gap) else None,
        runtime_seconds=result.get("time_s"), wall_seconds=process.get("wall_seconds"),
        exit_code=process.get("exit_code"), finished_at_utc=process.get("finished_at_utc"),
        error=process.get("error") or result.get("error") or result_error,
    )
    if status == "process_error" and not record["error"]:
        record["error"] = f"Unexpected child process exit code {record['exit_code']}"
    write_json(directory / "record.json", record)
    return record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", "--panel", choices=SUITES, required=True)
    parser.add_argument("--mode", choices=list(MODE_CHOICES), default="default")
    parser.add_argument("--model", choices=MODELS, action="append", help="Select a model (repeatable).")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "results" / "benchmark")
    parser.add_argument("--plan-only", action="store_true", help="Validate inputs and write coverage without solving.")
    parser.add_argument("--resume", action="store_true", help="Reuse completed attempts (also the default).")
    parser.add_argument("--retry-failed", action="store_true", help="Rerun prior attempts that did not verify as optimal.")
    args = parser.parse_args(argv)
    output = args.output_dir.resolve()
    try:
        settings = read_json(CONFIG_PATH)
        manifest = read_json(INSTANCE_PATH)
        configs = [r for r in settings["configurations"] if r["mode"] in MODE_CHOICES[args.mode]
                   and (args.model is None or r["model"] in args.model)]
        entries = select_entries(manifest, settings, args.suite, configs)
        validate_instances(entries)
        with output_lock(output):
            plan = register_plan(output, entries)
            history = rows_from_disk(output, plan)
            write_tables(output, plan, history)
            print(f"{args.suite}: {len(entries)} model/instance pairs ({args.mode})", flush=True)
            if args.plan_only:
                return 0
            pending = []
            for entry in entries:
                records = history[entry_key(entry)]
                if not records or records[-1]["status"] == "interrupted" or (
                    args.retry_failed and records[-1]["status"] not in VERIFIED_OPTIMA
                ):
                    pending.append(entry)
            if pending:
                invocation = output / "environment" / f"{uuid4().hex}.json"
                snapshot = environment_snapshot(settings)
                snapshot.update(suite=args.suite, mode=args.mode, configurations=[r["config"] for r in configs])
                write_json(invocation, snapshot)
                try:
                    for index, entry in enumerate(pending, 1):
                        name = f"{entry['config']}/{entry['instance']}"
                        print(f"[{index}/{len(pending)}] {name}", flush=True)
                        record = run_attempt(output, entry, invocation, settings)
                        history[entry_key(entry)].append(record)
                        write_tables(output, plan, history)
                        print(f"  {record['status']}", flush=True)
                except KeyboardInterrupt:
                    write_tables(output, plan, rows_from_disk(output, plan))
                    raise
            counts = Counter(history[entry_key(entry)][-1]["status"] for entry in entries)
            print(", ".join(f"{count} {name}" for name, count in sorted(counts.items())), flush=True)
            return int(any(status in counts for status in RUNNER_FAILURES))
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"Benchmark runner: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Benchmark interrupted. Run again to resume.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
