"""Benchmark runner tests that never import or start CPLEX."""

import csv
import subprocess
from pathlib import Path

import pytest

from experiments import preflight, run


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def solver_stub(command, *, cwd, env, stdout, stderr, timeout, **kwargs):
    assert env["PYTHONHASHSEED"] == "0"
    assert command[command.index("--time-limit") + 1] == "3600"
    assert command[command.index("--iteration-limit") + 1] == "1000000"
    assert timeout == 3720
    path = Path(command[command.index("--json-out") + 1])
    assert cwd == path.parent
    model = command[command.index("--model") + 1]
    row = dict(
        model=model, instance=command[command.index("--instance") + 1],
        mode="legacy" if "--legacy" in command else "paper_faithful", status="optimal solution",
        solver_status="integer optimal, tolerance" if model == "BQM" else "optimal solution",
        verification="verification successful", objective=0.25, mu=4.0, time_s=0.30,
        lower_bound=0.25, upper_bound=0.25, iterations=0, iteration_count=1, optimal=True,
    )
    run.write_json(path, [row])
    stdout.write(b"mock stdout\n")
    stderr.write(b"mock stderr\n")
    return subprocess.CompletedProcess(command, 0)


@pytest.fixture
def benchmark(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "environment_snapshot", lambda settings: {"test_environment": True})
    return tmp_path / "out"


def test_full_plan_validates_xml_and_describes_missing_coverage(benchmark):
    assert run.main(["--suite", "full", "--mode", "both", "--plan-only", "--output-dir", str(benchmark)]) == 0
    coverage = read_csv(benchmark / "coverage.csv")
    assert len(coverage) == 120 * 8
    assert {r["status"] for r in coverage} == {"missing"}
    assert len({(r["instance"], r["config"]) for r in coverage}) == 120 * 8
    assert not read_csv(benchmark / "results.csv")
    assert not (benchmark / "attempts").exists()


def test_resume_reuses_example_in_pilot_without_mixing_modes(benchmark, monkeypatch):
    calls = []

    def mocked(command, **kwargs):
        calls.append(command)
        return solver_stub(command, **kwargs)

    monkeypatch.setattr(run.subprocess, "run", mocked)
    args = ["--output-dir", str(benchmark), "--model", "BQM"]
    assert run.main(["--suite", "example", *args]) == 0
    assert run.main(["--suite", "example", "--resume", "--retry-failed", *args]) == 0
    assert run.main(["--suite", "pilot", "--resume", *args]) == 0
    assert run.main(["--suite", "example", "--mode", "legacy", *args]) == 0
    assert len(calls) == 7
    rows = read_csv(benchmark / "results.csv")
    assert len(rows) == 7
    assert {row["status"] for row in rows} == {"tolerance_qualified"}
    assert {row["config"] for row in rows} == {"BQM", "BQM_legacy"}
    assert all(row["verified"] == "true" and row["mu"] == "4.0" and row["gap"] == "0.0" for row in rows)
    coverage = read_csv(benchmark / "coverage.csv")
    assert any(row["panel"] == "pilot" and row["attempted_panel"] == "example" for row in coverage)
    record = rows[0]
    assert (benchmark / record["attempt_directory"] / "stdout.log").read_bytes() == b"mock stdout\n"
    assert (benchmark / record["attempt_directory"] / "stderr.log").read_bytes() == b"mock stderr\n"
    assert run.read_json(benchmark / record["environment"])["test_environment"]


def test_timeout_is_preserved_and_explicit_retry_appends_attempt(benchmark, monkeypatch):
    def time_out(command, **kwargs):
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setattr(run.subprocess, "run", time_out)
    args = ["--suite", "example", "--output-dir", str(benchmark), "--model", "BB"]
    assert run.main(args) == 0
    assert run.main([*args, "--resume"]) == 0
    rows = read_csv(benchmark / "results.csv")
    assert len(rows) == 1 and rows[0]["status"] == "timeout" and not rows[0]["verified"]

    monkeypatch.setattr(run.subprocess, "run", solver_stub)
    assert run.main([*args, "--retry-failed"]) == 0
    assert [(r["attempt"], r["status"]) for r in read_csv(benchmark / "results.csv")] == [
        ("1", "timeout"), ("2", "optimal"),
    ]
    assert read_csv(benchmark / "coverage.csv")[0]["attempt"] == "2"


def test_recovers_child_exit_before_publishing_result(benchmark, monkeypatch):
    def crash(*args):
        raise RuntimeError("simulated runner crash")

    args = ["--suite", "example", "--output-dir", str(benchmark), "--model", "BB"]
    monkeypatch.setattr(run.subprocess, "run", solver_stub)
    with monkeypatch.context() as child:
        child.setattr(run, "record_attempt", crash)
        assert run.main(args) == 1
    assert not read_csv(benchmark / "results.csv")

    monkeypatch.setattr(run.subprocess, "run", crash)
    assert run.main([*args, "--resume"]) == 0
    rows = read_csv(benchmark / "results.csv")
    assert len(rows) == 1 and rows[0]["status"] == "optimal" and rows[0]["attempt"] == "1"


def test_records_and_retries_interrupted_attempt(benchmark, monkeypatch):
    def keyboard_interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    args = ["--suite", "example", "--output-dir", str(benchmark), "--model", "BB"]
    monkeypatch.setattr(run.subprocess, "run", keyboard_interrupt)
    assert run.main(args) == 130
    assert read_csv(benchmark / "results.csv")[0]["status"] == "interrupted"

    monkeypatch.setattr(run.subprocess, "run", solver_stub)
    assert run.main([*args, "--resume"]) == 0
    assert [(r["attempt"], r["status"]) for r in read_csv(benchmark / "results.csv")] == [
        ("1", "interrupted"), ("2", "optimal"),
    ]


def test_preflight_probe_requires_explicit_flag(tmp_path, monkeypatch):
    report = tmp_path / "preflight.json"
    checked = []

    def fake_probe():
        checked.append(True)
        return {"status": "failed", "error": "mock limited edition"}

    monkeypatch.setattr(preflight, "check_cplex_license", fake_probe)
    assert preflight.main(["--output", str(report)]) == 0
    assert run.read_json(report)["license_check"]["status"] == "not_run"
    assert not checked
    assert preflight.main(["--check-license", "--output", str(report)]) == 1
    assert run.read_json(report)["license_check"]["error"] == "mock limited edition"
    assert checked == [True]
