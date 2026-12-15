"""Compare pilot attempts to the archive by graph ID and bounded model.

Run python -m experiments.pilot after the runner writes results/benchmark/results.csv.
All pilot attempts remain in comparison.csv. The other tables use only the
highest attempt number for each graph/configuration, even if that attempt failed.
"""
from pathlib import Path
import json
import math
from collections import Counter
from statistics import median

from .analyze import ROOT, SETS, compare, read, reference, write

INPUT = ROOT / "evidence" / "pilot" / "results.csv"
OUTPUT = ROOT / "results" / "pilot"
SOLVED = {"optimal", "tolerance_qualified"}


def manifest(filename, key):
    return json.loads((ROOT / "experiments" / filename).read_text(encoding="utf-8"))[key]


def pilot(raw):
    graphs = {g["instance"]: g for g in manifest("instances.json", "instances")
              if "pilot" in g["panels"]}
    configs = {c["config"]: c for c in manifest("configurations.json", "configurations")}
    if len(graphs) != len(SETS) or {g["group"] for g in graphs.values()} != set(SETS):
        raise ValueError("Pilot requires one graph per benchmark group")
    rows = []
    seen = set()
    for r in raw:
        instance = r["instance"]
        if instance not in graphs:
            if "pilot" in (r["panel"], r["attempted_panel"]):
                raise ValueError(f"Unexpected pilot graph {instance}")
            continue
        graph, config = graphs[instance], configs[r["config"]]
        if graph["sha256"] != r["instance_sha256"] or graph["group"] != r["group"]:
            raise ValueError(f"Graph metadata mismatch for {instance}")
        if any(config[k] != r[k] for k in ("mode", "model")):
            raise ValueError(f"Configuration mismatch for {r['config']}")
        attempt = (instance, r["config"], int(r["attempt"]))
        if attempt in seen:
            raise ValueError(f"Duplicate attempt {attempt}")
        seen.add(attempt)
        rows.append(r)
    if not rows:
        raise ValueError("No pilot records")
    outcomes, _ = reference()
    paired = compare(rows, outcomes)
    latest = {}
    for r in paired:
        if r["reference_outcome"] == "unmatched":
            raise ValueError(f"Unmatched pilot row {r['instance']} {r['model']}")
        # Quinton's raw objective is throughput. mu always holds the period.
        value = float(r["mu"]) if r["mu"] else None
        r["rounded_mu"] = round(value) if value is not None and math.isfinite(value) else ""
        r["raw_rounded_delta"] = (r["rounded_mu"] - r["reference_objective"]
                                  if r["rounded_mu"] != "" else "")
        key = r["instance"], r["config"]
        if key not in latest or int(r["attempt"]) > int(latest[key]["attempt"]):
            latest[key] = r
    for r in paired:
        r["latest"] = str(r is latest[r["instance"], r["config"]]).lower()

    summary = []
    for mode in dict.fromkeys(c["mode"] for c in configs.values()):
        expected = len(graphs) * sum(c["mode"] == mode for c in configs.values())
        selected = [r for r in latest.values() if r["mode"] == mode]
        statuses = Counter(r["status"] for r in selected)
        verdicts = Counter(r["verified"].lower() for r in selected)
        deltas = [r["rounded_delta"] for r in selected if r["rounded_delta"] != ""]
        times = [float(r["runtime_seconds"]) for r in selected if r["runtime_seconds"]]
        summary.append(dict(
            mode=mode, expected=expected, attempts=sum(r["mode"] == mode for r in paired),
            attempted=len(selected), missing=expected - len(selected),
            optimal=statuses["optimal"], tolerance_qualified=statuses["tolerance_qualified"],
            timeout=statuses["timeout"],
            other=sum(n for status, n in statuses.items() if status not in SOLVED | {"timeout"}),
            verified=verdicts["true"], failed_verification=verdicts["false"], unchecked=verdicts[""],
            rounded_matches=deltas.count(0), rounded_differences=len(deltas) - deltas.count(0),
            timed=len(times), runtime_seconds=math.fsum(times) if times else "",
            median_seconds=median(times) if times else "",
            wall_seconds=math.fsum(float(r["wall_seconds"]) for r in selected if r["wall_seconds"]),
        ))

    periods = []
    for instance, graph in graphs.items():
        group = dict(group=graph["group"], instance=instance)
        verified = []
        for config in configs:
            r = latest.get((instance, config), {})
            group[config + "_mu"] = r.get("rounded_mu", "")
            group[config + "_status"] = r.get("status", "missing")
            if r.get("status") in SOLVED and r["verified"].lower() == "true" and r["rounded_mu"] != "":
                verified.append(r["rounded_mu"])
        group["verified_solutions"] = len(verified)
        group["distinct_periods"] = len(set(verified))
        group["common_verified_mu"] = verified[0] if len(set(verified)) == 1 else ""
        periods.append(group)
    return paired, summary, periods


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=INPUT)
    comparisons, summaries, groups = pilot(read(parser.parse_args().input))
    write(OUTPUT / "comparison.csv", comparisons)
    write(OUTPUT / "summary.csv", summaries)
    write(OUTPUT / "periods.csv", groups)
    for summary in summaries:
        print(summary)
