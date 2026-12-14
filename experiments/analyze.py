"""Regenerate the bounded projection of APSP-toolset 1.0.2, figures 7–9.

The archived inputs are under benchmark/reference, copied byte-for-byte from
benchmark/ at TUE-EE-ES/APSP-toolset@9ca72948db1526b48f63e0b614164e73d7c769f9.
Apply the authors' filters across all six archived techniques before
projecting the results onto the four bounded models.
"""
import argparse
import csv
import math
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "benchmark" / "reference"
OUTPUT = ROOT / "results" / "reference"
MODELS = {"BM": "Bounded Monolithic", "BB": "Bounded Benders",
          "BQM": "Bounded Quinton Monolithic", "BQB": "Bounded Quinton Benders"}
ARCHIVED = {**MODELS, "QM": "Quinton Monolithic", "QB": "Quinton Benders"}
SETS = [f"{n}-{r:02d}" for n in (10, 15) for r in (4, 3, 2)]
CATEGORIES = ("optimal", "timeout", "violation", "deviation", "solving_error")
OPTIMAL = {"integer optimal solution", "integer optimal, tolerance", "optimal solution"}
MATCH = "verification successful | matching objectives"


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def indexed(path):
    rows = read(path)
    result = {row["Experiment"]: row for row in rows}
    if len(rows) != len(result):
        raise ValueError(f"Duplicate Experiment in {path}")
    return result


def classify(rows):
    """Apply results_accurary_issues.py's minimum rule to one graph."""
    for row in rows:
        status = row["solver_status"]
        if "constraint violation" in row["verification"].lower():
            outcome = "violation"
        elif status in OPTIMAL and row["verification"] == MATCH:
            outcome = "optimal"
        elif "time limit" in status:
            outcome = "timeout"
        else:
            outcome = "solving_error"
        row["outcome"] = outcome
    eligible = [r for r in rows if r["outcome"] == "optimal"]
    if len(eligible) > 2:
        minimum = min(r["rounded_objective"] for r in eligible)
        for row in eligible:
            if row["rounded_objective"] != minimum:
                row["outcome"] = "deviation"


def reference(source=SOURCE):
    results = indexed(source / "results.csv")
    checks = indexed(source / "verification_results.csv")
    if results.keys() != checks.keys():
        raise ValueError("Unmatched graph IDs across reference files")
    outcomes, times = [], []
    for instance, result in results.items():
        match = re.fullmatch(r"graph__(10|15)-1000-0\.10-(0[234])_(\d+)", instance)
        if not match:
            raise ValueError(f"Unknown graph ID {instance}")
        group = "-".join(match.groups()[:2])
        rows = []
        for model, name in ARCHIVED.items():
            obj = result[name + " Objective"]
            seconds = float(result[name + " Time"])
            if not math.isfinite(seconds) or seconds <= 0:
                raise ValueError(f"Invalid time for {instance} {model}")
            rows.append(dict(instance=instance, group=group, model=model,
                             solver_status=result[name + " Status"],
                             verification=checks[instance][name], objective=obj,
                             rounded_objective=round(float(obj)), seconds=seconds))
        classify(rows)
        bounded = [r for r in rows if r["model"] in MODELS]
        outcomes.extend(bounded)
        if all(r["outcome"] == "optimal" for r in rows):
            times.append(dict(instance=instance, **{r["model"]: r["seconds"] for r in bounded}))
    return outcomes, times


def timing_stats(model, times):
    """Linear percentiles and observed whisker endpoints from results_solve_time.py."""
    values = sorted(t[model] for t in times)

    def percentile(p):
        index = (len(values) - 1) * p / 100
        lo = int(index)
        return values[lo] + (index - lo) * (values[math.ceil(index)] - values[lo])

    low, q1, med, q3, high = map(percentile, (10, 20, 50, 80, 90))
    return dict(model=model, n=len(values), p10=low, p20=q1, median=med, p80=q3, p90=high,
                whisker_low=min(q1, next(v for v in values if v >= low)),
                whisker_high=max(q3, next(v for v in reversed(values) if v <= high)))


def summarize(outcomes, times, output=OUTPUT):
    def counts(model, group=None):
        counter = Counter(r["outcome"] for r in outcomes if r["model"] == model
                          and (group is None or r["group"] == group))
        return dict(model=model, total=sum(counter.values()),
                    **{category: counter[category] for category in CATEGORIES})

    write(output / "outcomes.csv", outcomes)
    write(output / "times.csv", times)
    write(output / "figure7.csv", [counts(m) for m in MODELS])
    write(output / "figure8.csv", [dict(group=g, **counts(m, g)) for g in SETS for m in MODELS])
    write(output / "figure9.csv", [timing_stats(m, times) for m in ("BM", "BQM", "BB", "BQB")])


def compare(fresh, outcomes):
    """Pair attempts by exact instance and model. Keep failed and unmatched rows visible."""
    lookup = {(r["instance"], r["model"]): r for r in outcomes}
    pairs = []
    for row in fresh:
        ref = lookup.get((row["instance"], row["model"]), {})
        delta = ""
        # The raw Quinton objective is throughput. The runner normalizes it once.
        if ref and row["mu"] and row["verified"].lower() == "true":
            value = float(row["mu"])
            if math.isfinite(value):
                delta = round(value) - ref["rounded_objective"]
        pairs.append(dict(**row, reference_outcome=ref.get("outcome", "unmatched"),
                          reference_objective=ref.get("rounded_objective", ""),
                          reference_seconds=ref.get("seconds", ""), rounded_delta=delta))
    return pairs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fresh", type=Path, help="Runner results.csv for an optional row-level comparison")
    args = parser.parse_args()
    outcomes, times = reference()
    summarize(outcomes, times)
    print(f"Reference: {len(outcomes)} bounded outcomes, {len(times)} shared timing graphs")
    if args.fresh:
        pairs = compare(read(args.fresh), outcomes)
        if not pairs:
            parser.error("No fresh records")
        write(args.fresh.with_name("comparison.csv"), pairs)


if __name__ == "__main__":
    main()
