"""Record the benchmark environment and optionally probe the CPLEX license."""

import argparse
import ctypes
import importlib.metadata
import json
import os
import platform
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "experiments" / "configurations.json"


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def atomic_write(path, write):
    """Publish a file only after its temporary contents have been flushed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="", dir=path.parent, delete=False,
    ) as stream:
        temp_path = Path(stream.name)
        try:
            write(stream)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            temp_path.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)


def write_json(path, value):
    def write(stream):
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write("\n")

    atomic_write(path, write)


def _memory_bytes():
    if os.name == "nt":
        class MemoryStatus(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("memory_load", ctypes.c_ulong)] + [
                (name, ctypes.c_ulonglong) for name in (
                    "total_physical", "available_physical", "total_page_file",
                    "available_page_file", "total_virtual", "available_virtual",
                    "available_extended_virtual",
                )
            ]

        status = MemoryStatus()
        status.length = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return status.total_physical
        return None
    try:
        return os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
    except (AttributeError, OSError, ValueError):
        return None


def _git(*args):
    try:
        return subprocess.check_output(
            ["git", *args], cwd=ROOT, stderr=subprocess.DEVNULL, text=True,
            encoding="utf-8", errors="replace", timeout=10,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return None


def environment_snapshot(settings):
    versions = {}
    for package in ("cplex", "docplex"):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = None
    working_tree = _git("status", "--porcelain")
    return {
        "recorded_at_utc": utc_now(),
        "git_commit": _git("rev-parse", "HEAD"),
        "git_dirty": None if working_tree is None else bool(working_tree),
        "python_version": platform.python_version(),
        "python_executable": sys.executable,
        "packages": versions,
        "platform": platform.platform(),
        "architecture": platform.machine(),
        "processor": platform.processor() or platform.machine(),
        "logical_cpu_count": os.cpu_count(),
        "physical_memory_bytes": _memory_bytes(),
        "time_limit_seconds": settings["time_limit_seconds"],
        "iteration_limit": settings["iteration_limit"],
        "wall_clock_grace_seconds": settings["wall_clock_grace_seconds"],
        "parent_python_hash_seed": os.environ.get("PYTHONHASHSEED"),
        "python_hash_seed": settings["python_hash_seed"],
        "cplex_threads": "solver default (automatic)",
        "cplex_parallel_mode": "solver default (automatic)",
        "cplex_random_seed": "solver default",
    }


def check_cplex_license():
    """Solve a trivial 1,001-column MILP beyond the Community Edition limit."""
    result = {"status": "failed", "probe_variables": 1001}
    try:
        import cplex
        import docplex.mp.model  # noqa: F401 - confirm the solver wrapper imports

        with cplex.Cplex() as model:
            model.set_log_stream(None)
            model.set_error_stream(None)
            model.set_warning_stream(None)
            model.set_results_stream(None)
            result["cplex_runtime_version"] = model.get_version()
            result["cplex_threads"] = model.parameters.threads.get()
            result["cplex_parallel_mode"] = model.parameters.parallel.get()
            result["cplex_random_seed"] = model.parameters.randomseed.get()
            model.parameters.timelimit.set(30)
            model.variables.add(
                obj=[1.0] * result["probe_variables"],
                types="B" * result["probe_variables"],
            )
            model.linear_constraints.add(
                lin_expr=[cplex.SparsePair(ind=[0], val=[1.0])], senses="G", rhs=[1.0],
            )
            model.solve()
            result["solver_status"] = model.solution.get_status_string()
            if not model.solution.is_primal_feasible() or model.solution.get_objective_value() != 1.0:
                raise RuntimeError("The CPLEX license probe did not return the expected feasible result")
            result["status"] = "passed"
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-license", action="store_true", help="Run the 1,001-variable CPLEX probe.")
    parser.add_argument("--output", type=Path, help="Save the environment and probe result as JSON.")
    args = parser.parse_args(argv)
    settings = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    report = environment_snapshot(settings)
    report["license_check"] = check_cplex_license() if args.check_license else {"status": "not_run"}
    for key in ("cplex_threads", "cplex_parallel_mode", "cplex_random_seed"):
        if key in report["license_check"]:
            report[key] = report["license_check"][key]
    if args.output:
        write_json(args.output, report)
    print(json.dumps(report, indent=2))
    return int(report["license_check"]["status"] == "failed")


if __name__ == "__main__":
    raise SystemExit(main())
