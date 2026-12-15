# APSP bounded models • Phase 3

[Report (PDF)](report.pdf) · [Report source](REPORT.md) · [Equation map](EQUATIONS.md) · [Archived outcome rows](results/reference/outcomes.csv)

This individual first pass regenerates the bounded portions of Figures 7–9 in van Os et al., [Optimal Resource Allocation and Periodic Scheduling](https://doi.org/10.1109/RTAS68450.2026.00015), RTAS 2026, Section VIII. The fresh CPLEX pilot covers six graphs and both modes. Of 48 completed cases, 41 were verified optimal, four verified within tolerance and three timed out. The joint implementation by Rakan Al Qawasmi and Sameer Amjad Abboud builds on the Electronic Systems Group’s [APSP-toolset 1.0.2](https://github.com/TUE-EE-ES/APSP-toolset/releases/tag/1.0.2) under the [MIT license](LICENSE).

**Phase 2 benchmark evidence came from one instance.** The [saved example](evidence/final_example_log.txt) records µ = 6494 on [graph__10-1000-0.10-02_0.xml](example/graph__10-1000-0.10-02_0.xml) for all four methods. The [historical test log](evidence/final_pytest_log.txt) covers the earlier implementation. Neither establishes performance on other benchmark graphs.

| Model | Origin | Objective | Archived qualifying results |
|---|---|---|---:|
| BM · Bounded Monolithic | Proposed in §VI | Minimize period µ | 114/120 |
| BB · Bounded Benders | Proposed in §VII | Minimize period µ | 101/120 |
| BQM · Bounded Quinton Monolithic | Hybrid in §VIII-A | Maximize throughput τ | 99/120 |
| BQB · Bounded Quinton Benders | Hybrid in §VIII-A | Maximize throughput τ | 65/120 |

## Rebuild the published figures

Run from the repository root. Use a dedicated Python 3.12 environment for analysis. The following PowerShell commands install only the plotting and test dependencies into that environment.

```powershell
py -3.12 -m venv .venv-analysis
.\.venv-analysis\Scripts\python.exe -m pip install -r requirements-analysis.txt
.\.venv-analysis\Scripts\python.exe -m experiments.analyze
.\.venv-analysis\Scripts\python.exe -m experiments.plot
.\.venv-analysis\Scripts\python.exe -m pytest -q tests/test_reference.py tests/test_termination.py tests/test_runner.py tests/test_correction4_lowest_depth.py
```

The source [results](benchmark/reference/results.csv) and [verification outcomes](benchmark/reference/verification_results.csv) come from the [pinned benchmark directory](https://github.com/TUE-EE-ES/APSP-toolset/tree/9ca72948db1526b48f63e0b614164e73d7c769f9/benchmark). The reference tests check both SHA-256 digests. The analysis joins exact Experiment identifiers, applies the original filters across the six archived model columns and displays the four bounded models. The unbounded models are available only as published context.

| Plot | CSV evidence | Upstream script and interpretation |
|---|---|---|
| [Figure 7](figures/figure7.png) | [Counts](results/reference/figure7.csv) | `results_optimality_count.py` includes tolerance-qualified solver statuses and adjusts for violations and objective disagreements. |
| [Figure 8](figures/figure8.png) | [Outcomes by group](results/reference/figure8.csv) | `results_accurary_issues.py` groups 20 graphs per task/resource pair. The spelling follows the artifact. |
| [Figure 9](figures/figure9.png) | [Timing rows](results/reference/times.csv) and [percentiles](results/reference/figure9.csv) | `results_solve_time.py` uses 24 graphs with six qualifying results and matching rounded periods. A four-way filter alone yields 61. |

## Phase 2 corrections

- The [Benders engine](combinatorial_optimization_tools/magnanti_wong_papadakos_benders_decomposition.py) returns on convergence, including the last allowed iteration. Loop exhaustion, a deadline and a failed solve have distinct statuses. The strict gap test remains UB − LB < ε.
- The CLI reports `iterations` as the last zero-based index. `iteration_count` counts attempts started, including a partially executed iteration. Index 29 corresponds to 30 attempts. Before the first attempt the index is null and the count is zero.
- The unused path-decoding helper and its exports were removed. The [verifier](verify_instance.py) reads the actual solution exports and checks the reconstructed period against the reported period after rounding. The CLI preserves raw solver status and keeps failed verification visible.
- Unused plotting settings, parser demo, obsolete dependencies and missing log references were removed. The [termination tests](tests/test_termination.py) use simulated solver responses. The licensed suite includes historical seed-specific regression expectations that may vary with solver versions.

## Setup for a later licensed run

Use a separate IBM CPLEX environment. Phase 2 used Python 3.10.11, CPLEX 22.2.0.1 and DOcplex 2.32.264. [Solver dependencies](requirements.txt) document those versions. Preserve any licensed installation when preparing the environment. A package reinstall can replace the licensed runtime with the size-limited edition. Section VIII-B reports CPLEX 22.1.1.

The [instance manifest](experiments/instances.json) records exact IDs and SHA-256 values for 120 XML files copied from [benchmark_full/graphs](https://github.com/TUE-EE-ES/APSP-toolset/tree/9ca72948db1526b48f63e0b614164e73d7c769f9/benchmark_full/graphs). SDF3 naming is active. The pilot uses index 0 in all six groups. The shortened suite uses indices 0–5, matching the 36 files in the authors’ shortened set. The full suite uses indices 0–19. See [configuration settings](experiments/configurations.json) for the 3,600-second per-case solver budget, 1,000,000 Benders attempts and Python hash seed 0.

Preview the job list without starting CPLEX.

```powershell
python -m experiments.run --suite full --mode legacy --plan-only
```

The following commands are for a future licensed run. Check the 1,001-variable probe first. Inspect the example and pilot results before advancing to the larger suites.

```powershell
python -m experiments.preflight --check-license --output results/license.json
python -m experiments.run --suite example --mode both --resume
python -m experiments.run --suite pilot --mode both --resume
python -m experiments.run --suite shortened --mode legacy --resume
python -m experiments.run --suite full --mode legacy --resume
python -m experiments.analyze --fresh results/benchmark/results.csv
```

The runner starts a separate Python process per graph, model and mode. Reuse the same output directory to resume. The default output directory is `results/benchmark/`. The attempt folders retain logs and JSON evidence. `results.csv` records attempted cases, `coverage.csv` includes missing jobs for each requested panel (filter by panel before totaling) and `comparison.csv` pairs attempted rows with published outcomes. Check raw solver status, timeout, verification and objective agreement before counting a row. A time-limited incumbent alone cannot establish optimality. Benders bounds and gaps use the raw objective units. Quinton comparisons use µ = 1/τ only for positive throughput. Archived objectives already use µ.

To run one example directly in a licensed environment, set the hash seed before launching Python.

```powershell
$env:PYTHONHASHSEED='0'
python solve_instance.py --model all --instance example/graph__10-1000-0.10-02_0.xml --time-limit 3600
python -m pytest tests
```

## Configuration differences

The upstream reference is release 1.0.2 at `9ca72948db1526b48f63e0b614164e73d7c769f9`. The local Phase 2 base is `08b193174ae3f9efb6e7d13037e778f1ffc81668`.

- Local `--mode legacy` passes `--legacy` to the CLI. It restores the upstream Benders core point and BB ε = 10⁻⁹. BM and BQM use the same formulation in both modes.
- Local `--mode default` uses `paper_faithful=True`, averaging Benders core points and setting BB ε = 10⁻⁶. BQB keeps ε = 10⁻⁹ in throughput units in both modes. Both local modes enforce duration constraints for every task, keep the lowest duplicate dependency depth and include the verification corrections.
- The models set MIP emphasis 2 and numerical emphasis 1. The monolithic 10⁻⁶ simplex optimality tolerance is distinct from the relative MIP gap. Capture the effective environment, thread setting and CPLEX seed with the preflight. Automatic threads can use different CPU resources across machines.
- Tiny synthetic cases in [the ground-truth tests](tests/test_ground_truth.py) illustrate limitations of the original big-M choice and missing feasibility cuts. The formulations retain those choices. The [equation map](EQUATIONS.md) documents the sign convention in the dual.

The solver-free pass covers the archived data, runner mechanics and simulated termination paths. The live example verified in both modes. Its Benders indices differ from the historical assertions in tests/test_stage3_switch.py. Full licensed regression testing remains pending.


## Fresh pilot evidence

Run `python -m experiments.pilot` from the root to rebuild the [comparison](results/pilot/comparison.csv), [mode totals](results/pilot/summary.csv) and [graph periods](results/pilot/periods.csv) from the [49 recorded attempts](evidence/pilot/results.csv). For another run, supply `--input results/benchmark/results.csv`. The latest attempt per key counts once. The [coverage file](evidence/pilot/coverage.csv) includes overlapping suites, so filter panel to pilot.

[License check](evidence/pilot/license.json) and [environment snapshots](evidence/pilot/environment) record the settings. The interpreter path is project-relative. The attempt_directory field records local provenance. Large solver exports stay on the execution machine. See the [initial log](evidence/pilot/pilot.log) and [resume log](evidence/pilot/resume.log).
