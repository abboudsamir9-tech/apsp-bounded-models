"""Reference analysis checks. These need neither CPLEX nor a solver run."""
from collections import Counter
from hashlib import sha256

import pytest

from experiments.analyze import (
    CATEGORIES, MATCH, MODELS, SETS, SOURCE, classify, compare, reference, timing_stats,
)


def test_pinned_inputs():
    for filename, digest in (
        ("results.csv", "79bebfe3ba920972cf833ede8881a5dd12326246063d62c00157a2eaf6b0710e"),
        ("verification_results.csv", "554e98de04a4c31332e7606a97e2f2d408e3cf4fa3473b0b28f6ff14cb3ddc38"),
    ):
        raw = (SOURCE / filename).read_bytes().replace(b"\r\n", b"\n")
        assert sha256(raw).hexdigest() == digest


def test_reference_masks():
    rows, times = reference()
    assert len({(r["instance"], r["model"]) for r in rows}) == len(rows) == 480
    assert Counter((r["group"], r["model"]) for r in rows) == {
        (g, m): 20 for g in SETS for m in MODELS
    }
    expected = {"BM": [114, 6, 0, 0, 0], "BB": [101, 19, 0, 0, 0],
                "BQM": [99, 6, 5, 10, 0], "BQB": [65, 40, 1, 12, 2]}
    for model in MODELS:
        counts = Counter(r["outcome"] for r in rows if r["model"] == model)
        assert [counts[c] for c in CATEGORIES] == expected[model]
    # Four-model agreement alone admits 61 graphs. The original six-way mask is stricter.
    agreed = Counter(r["instance"] for r in rows if r["outcome"] == "optimal")
    assert sum(n == 4 for n in agreed.values()) == 61
    assert len(times) == 24
    assert all(agreed[t["instance"]] == 4 for t in times)
    assert [timing_stats(m, times)["median"] for m in MODELS] == pytest.approx(
        [0.234, 9.2136803865, 0.188, 6.6846175194]
    )


def test_minimum_requires_three_eligible_models():
    rows = [dict(solver_status="integer optimal, tolerance", verification=MATCH,
                 rounded_objective=n) for n in [10, 12, 12, 9]]
    rows[-1]["verification"] = "constraint violation"
    classify(rows)
    assert [r["outcome"] for r in rows] == ["optimal", "deviation", "deviation", "violation"]
    rows[2]["solver_status"] = "time limit exceeded"
    classify(rows)
    assert [r["outcome"] for r in rows] == ["optimal", "optimal", "timeout", "violation"]


def test_exact_reference_pairing():
    rows, _ = reference()
    attempt = dict(instance="graph__10-1000-0.10-02_1", model="BM", verified="true", mu="4317")
    pairs = compare([attempt, dict(attempt, instance="example"), dict(attempt, verified="false")], rows)
    assert [p["rounded_delta"] for p in pairs] == [0, "", ""]
    assert pairs[1]["reference_outcome"] == "unmatched"


def test_compare_normalized_period_for_hybrids():
    rows, _ = reference()
    attempts = [dict(instance="graph__10-1000-0.10-02_0", model=m, verified="true",
                     objective=str(1 / 6494), mu="6494") for m in ("BQM", "BQB")]
    assert [r["rounded_delta"] for r in compare(attempts, rows)] == [0, 0]
