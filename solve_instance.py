"""Solve one bounded APSP instance. Run with --help for options.

RESULT iterations is the zero-based index of the last started Benders
iteration. JSON iteration_count is the number started, including an
interrupted iteration. Monolithic models have neither field populated.
"""
import argparse
import json
import math
import os
from pathlib import Path
import time

ROOT = Path(__file__).resolve().parent
IDENTIFIERS = {
    "BM": "Bounded_Monolithic",
    "BB": "Bounded_Benders",
    "BQM": "Bounded_Quinton_Monolithic",
    "BQB": "Bounded_Quinton_Benders",
}


def build_model(key, instance, paper_faithful):
    # Lazy imports let the runner report missing solver dependencies in JSON.
    from models.utilities import APSPModelData
    from models.bounded.bounded_monolithic import BoundedMonolithic
    from models.bounded.bounded_Benders import BoundedMagnantiWongBenders
    from models.bounded.bounded_Quinton_monolithic import BoundedQuintonMonolithic
    from models.bounded.bounded_Quinton_Benders import BoundedQuintonMagnantiWongBenders

    factory = {"BM": BoundedMonolithic, "BB": BoundedMagnantiWongBenders,
               "BQM": BoundedQuintonMonolithic, "BQB": BoundedQuintonMagnantiWongBenders}
    data = APSPModelData(str(instance.parent) + os.sep, instance.name)
    options = {"paper_faithful": paper_faithful} if key in ("BB", "BQB") else {}
    return factory[key](IDENTIFIERS[key].replace("_", " "), data, **options)


def finite(value):
    return float(value) if value is not None and math.isfinite(value) else None


def run_model(key, args):
    instance = args.instance.resolve()
    directory = args.output_dir.resolve() / instance.stem
    identifier = IDENTIFIERS[key]
    benders = key in ("BB", "BQB")
    row = dict(model=key, instance=str(instance), mode="legacy" if args.legacy else "paper_faithful",
               status="error", solver_status=None, stage="setup", error=None,
               objective=None, mu=None, lower_bound=None, upper_bound=None,
               iterations=None, iteration_count=None, time_s=None, optimal=False,
               has_incumbent=False, verification="not attempted")
    start = time.monotonic()
    try:
        directory.mkdir(parents=True, exist_ok=True)
        destination = str(directory) + os.sep
        filename = f"{instance.stem}_{identifier}"
        model = build_model(key, instance, not args.legacy)
        if benders:
            model.set_iterations(args.iteration_limit)
            row["stage"] = "solve"
            model.solve(False, time_out=args.time_limit, log_destination=destination,
                        log_file_name=filename)
            row.update(status=model.get_status(), solver_status=model.solver_status,
                       stage=model.stage, error=model.error, iterations=model.iteration,
                       iteration_count=model.get_iteration_count(),
                       lower_bound=finite(model.lower_bound), upper_bound=finite(model.upper_bound))
        else:
            from combinatorial_optimization_tools.optimization_model import hit_time_limit
            model.setup_model("")
            row["stage"] = "monolithic"
            model.solve(False, time_limit=args.time_limit)
            raw = model.get_status()
            if hit_time_limit(raw):
                status = "time limit exceeded"
            elif model.is_optimal():
                status = "optimal solution"
            else:
                status = raw or "no solution"
            row.update(status=status, solver_status=raw)
        row["time_s"] = finite(model.get_solve_time())
        value = finite(model.get_objective())
        if value is None:
            if row["status"] == "optimal solution":
                raise ValueError("Optimal status without a finite objective")
            return row
        row["objective"] = value
        if key in ("BQM", "BQB"):
            if value <= 0 or finite(1 / value) is None:
                raise ValueError("Quinton tau must have a positive, finite reciprocal")
            row["mu"] = 1 / value
        else:
            row["mu"] = value
        row.update(has_incumbent=True, optimal=row["status"] == "optimal solution")
        # Preserve an incumbent on interrupted runs without launching an
        # unbudgeted primal reconstruction or reading a previous run's files.
        if row["optimal"]:
            from verify_instance import verify_solution
            model.write_solution(destination, filename)
            check = verify_solution(identifier, str(instance.parent) + os.sep,
                                    instance.stem, str(directory.parent) + os.sep,
                                    reference_objective=row["mu"])
            row["verification"] = check.removesuffix(" | matching objectives")
    except Exception as exc:
        row["error"] = f"{type(exc).__name__}: {exc}"
        if row["optimal"]:
            row["verification"] = "verification error"
        elif row["status"] == "optimal solution":
            row["status"] = "error"
    finally:
        if row["time_s"] is None:
            row["time_s"] = time.monotonic() - start
    return row


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=[*IDENTIFIERS, "all"], default="all")
    parser.add_argument("--instance", type=Path, default=ROOT / "example/graph__10-1000-0.10-02_0.xml")
    parser.add_argument("--time-limit", type=float, default=3600, help="seconds per model")
    parser.add_argument("--iteration-limit", type=int, default=1_000_000, help="Benders attempts")
    parser.add_argument("--legacy", action="store_true", help="original core point and BB epsilon")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "results")
    parser.add_argument("--json-out", type=Path, help="write an array of model results")
    args = parser.parse_args(argv)
    if not math.isfinite(args.time_limit) or args.time_limit <= 0 or args.iteration_limit <= 0:
        parser.error("time and iteration limits must be finite and positive")
    if os.environ.get("PYTHONHASHSEED") != "0":
        print("Note: set PYTHONHASHSEED=0 before launch for repeatable Benders indices.")
    rows = []
    for key in IDENTIFIERS if args.model == "all" else [args.model]:
        row = run_model(key, args)
        rows.append(row)
        index = row["iterations"] if row["iterations"] is not None else "NA"
        print(f"RESULT model={key} mu={row['mu']} iterations={index} status={row['status']} "
              f"time={row['time_s']:.2f} verification={row['verification']}")
        if row["error"]:
            print(row["error"])
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(rows, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    print(f"Instance: {args.instance.name} | mode: {rows[0]['mode']} | time limit: {args.time_limit}")
    print("Model  Objective (mu)   Status                        Time (s)  Iterations  Verification")
    for row in rows:
        print(f"{row['model']:<6} {str(row['mu']):<16} {row['status']:<28} "
              f"{row['time_s']:>9.2f}  {str(row['iterations']):>10}  {row['verification']}")
    return int(any(not r["optimal"] or r["error"] or
                   r["verification"] != "verification successful" for r in rows))


if __name__ == "__main__":
    raise SystemExit(main())
