# Optimal resource allocation and periodic scheduling
## Phase 3 • Published results and a six-graph CPLEX pilot

**Sameer Amjad Abboud (20220778) • Rakan Al Kawasmy (20210161) • 15 December 2026**

The four bounded models in van Os et al. [1] produced 114, 101, 99 and 65 qualifying solutions out of 120 each, in the order BM, BB, BQM and BQB. I recovered these counts from the authors’ archived solver and verification records [2]. On the 15-task graphs BM qualified on 55 of 60, compared with 41 for BB. On the 10-task graphs BB qualified on all 60 and BM on 59. In a fresh partial reproduction, 45 of 48 cases passed verification. All 45 agreed with the archived BM period after rounding. Three BQB cases timed out.

### Scope and evidence

Bounded Monolithic (BM) solves a single mixed-integer program for the minimum period µ. Bounded Benders (BB) decomposes the problem and adds cuts to refine the master problem. These are the two methods proposed in Sections VI and VII. The hybrids Bounded Quinton Monolithic (BQM) and Bounded Quinton Benders (BQB) apply the bound B = |T| + |R| to Quinton’s relative repetition variables. They maximize throughput τ. For positive τ, the comparable period is µ = 1/τ. The archived objectives already use periods.

The joint Phase 2 project tested one benchmark graph, graph__10-1000-0.10-02_0.xml. Its stored log reports µ = 6494 for all four models, with BQM optimal within tolerance. One graph cannot establish success rates or scaling. This report builds on that implementation by Rakan Al Kawasmy and Sameer Amjad Abboud. The two unbounded methods appear only in the archived data used to reconstruct the paper’s comparison rules.

### Experimental design

Section VIII-B describes six sets of 20 SDF3 graphs. Each has 10 or 15 tasks and two, three or four resources. The authors used CPLEX 22.1.1 on an Intel i7-13700H with 16 GB RAM and allowed 3,600 seconds per case. They report an optimality tolerance of 10⁻⁶ and a subproblem tolerance of 10⁻⁹. These are the authors’ conditions. The present analysis reads the CSV files and requires no solver.

I joined results.csv and verification_results.csv on the complete Experiment identifier. This preserves the distinction between suffixes such as _1 and _10. The 120 matched graphs yield 480 bounded model outcomes. Figures 7–9 show the bounded columns of the published experiments.

---

## Which methods reached the reported optimum?

![Figure 7. Published optimality counts for the four bounded models.](figures/figure7.png)

### How to read the counts

The authors’ success category includes CPLEX’s tolerance-qualified optimal status. The classification also uses constraint checks and agreement of rounded periods. When more than two eligible verified solutions exist, the script flags values above the minimum rounded period as deviations. The raw statuses and verification strings remain available in the outcome table. Agreement under this rule cannot independently certify a mathematical optimum.

BM achieved 95.0% and BB achieved 84.2%. The difference was 13 graphs, or 10.8 percentage points. Both techniques lost cases to the time limit. Among the hybrids, BQM reached 82.5% and BQB reached 54.2%. Figure 8 explains how the accuracy checks contribute to these differences.

### What the aggregate hides

BM and BQM each recorded six time limits. BQM also had five constraint violations and ten deviating objectives. Those 15 outcomes account for the entire difference between their aggregate counts. A comparison based on timeouts alone would miss that difference.

---

## Where did the methods fail?

![Figure 8. Archived outcomes by task count and resource count.](figures/figure8.png)

### Numerical accuracy and time limits

Across all six groups, the archived records contain no accuracy issues for BM or BB. Their six and nineteen unsuccessful cases respectively reached the time limit. BQB had 40 timeouts, one constraint violation, twelve deviating objectives and two solving errors. These account for its 55 unsuccessful cases.

The distinction matters for diagnosis. A time limit stops the search and may leave a feasible incumbent. A constraint violation means the recorded schedule failed a feasibility check. A deviating objective means that a feasible solution disagreed with the comparison rule. A solving error indicates that the solution process itself broke down.

Section VIII-C links the hybrid outcomes to possible numerical instability in normalized variables. Small throughput values make inversion sensitive to perturbations. The archived records support the distribution of outcomes, while identifying a cause would require additional solver diagnostics.

---

## How long did matched solutions take?

![Figure 9. Published solve times on the original 24 graphs, in seconds.](figures/figure9.png)

### Selection and interpretation

All six published techniques had to qualify with agreeing rounded objectives. This leaves 24 of 120 graphs. Applying that filter to only the four bounded models would admit 61 graphs and change the timing distribution. The plot uses the paper’s 24 graphs, with a logarithmic time axis, boxes from the 20th to 80th percentiles and whisker cutoffs at the 10th and 90th percentiles.

The median times were 0.234 seconds for BM, 0.188 for BQM, 9.214 for BB and 6.685 for BQB. Both monolithic methods had lower medians than the decompositions. Selection excludes most graphs, including difficult cases that timed out. These medians describe the common successful subset and cannot predict total runtime on another computer.

---

## Fresh CPLEX results on six graphs

The pilot used graph index 0 in each task and resource group, including the Phase 2 example. I ran four models in each of two modes per graph. The table gives verified results out of four per mode and the common rounded period for those results. The archived column counts qualifying bounded models under the Figure 7 rule.

| Group | Archived | Default | Legacy | Period µ |
|---|---|---|---|---|
| 10-02 | 4/4 | 4/4 | 4/4 | 6494 |
| 10-03 | 4/4 | 4/4 | 4/4 | 4465 |
| 10-04 | 4/4 | 4/4 | 4/4 | 5042 |
| 15-02 | 2/4 | 4/4 | 4/4 | 8766 |
| 15-03 | 3/4 | 3/4 | 3/4 | 7002 |
| 15-04 | 3/4 | 3/4 | 4/4 | 6240 |

### Verification and period agreement

The corrected default returned 20 verified optimal statuses, two verified tolerance-qualified results and two timeouts. Legacy returned 21, two and one respectively. All four tolerance-qualified results came from BQM on 10-02 and 10-04. All 45 completed solutions passed feasibility and reconstructed objective checks. The three timeout incumbents were unchecked.

In each mode, 20 verified periods matched the same model’s published row after rounding. All five differences occurred on rows the authors’ rule labels as deviating. On 15-02 the archived BQM and BQB periods were 8809 and 8814. Both local modes returned 8766, matching BM and BB. On 15-04 legacy BQB returned 6240 versus 6264 in the archive.

### Time limits and recovery

On 15-03, BQB timed out in the archive and both local modes. Incumbent periods were 7369 in the archive, 7106 locally by default and 7200 in legacy mode. On 15-04 the first default BQB attempt was interrupted. Its retry timed out with an incumbent of 6255. The raw log includes 49 attempts for 48 cases. Only the latest attempt for each case contributes to the table.

---

## Execution conditions and interpretation

### Local environment

The pilot ran on Windows x64 (build 26200), Intel Core i5-8250U, eight logical processors and approximately 8 GB RAM. Python 3.10.11 used DOcplex 2.32.264, CPLEX Python package 22.2.0.1 and runtime 22.2.0.0. The 1,001-variable academic license probe reached an integer optimum.

Each process used SDF3 naming, Python hash seed 0, automatic CPLEX threads and parallel mode, and the default solver seed (202009243 at preflight). The models set MIP emphasis 2 and numerical emphasis 1. The 3,600-second limit applied per case with a 120-second process grace period. Benders allowed one million attempts.

### Runtime and iteration differences

The 24 latest default cases consumed 7,558 reported solve seconds in total, versus 5,692 in legacy mode. These totals include timeouts. Monolithic times come from solver details and Benders times cover the decomposition loop. The extra default timeout strongly affects the totals. A single run per configuration on different hardware from the paper cannot establish a general speed ranking.

For the example, BB and BQB ended at zero-based indices 25 and 91 in default mode and 70 and 79 in legacy mode. The historical regression expectations are 29 and 55, then 55 and 92. All eight example solutions verified at 6494. The machine-specific iteration assertions would fail on these observations. The cause of the different search paths remains unresolved.

### Evidence and scope

The solver code ran at commit 68dbba5. The resumed environment recorded a dirty working tree while the pilot analysis script was untracked. Tracked solver sources matched the original checkout. The comparison pairs each recorded period with the archived row for that graph and model. Positive hybrid throughput is inverted once. Rounding follows the published analysis and can hide smaller differences.

Run python -m experiments.pilot to regenerate the comparison, summary and periods tables from the supplied attempt records. Figures 7–9 retain the full archived population and original timing filter. This pilot provides fresh evidence on 6 of 120 graphs.

---

## Software corrections and reproducibility

### Phase 2 feedback

The shared Benders engine now preserves convergence on the last allowed iteration. Exhaustion, timeout and solver failure have distinct outcomes. The historical iteration field is a zero-based index. The new count includes any interrupted attempt. A final index of 29 corresponds to 30 completed iterations for a normally converged run. Regression cases exercise convergence and exhaustion with the same budget.

The unused JSON helper decoded a path string as JSON. Removing it leaves solution reading to the verifier. Cleanup also removes unused code and references to unavailable logs. The README documents the original single graph and the distinction between the two proposed techniques and the two hybrids.

### Rebuilding the evidence

From the repository root, install requirements-analysis.txt in a clean Python environment. Run python -m experiments.analyze followed by python -m experiments.plot. The output in results/reference includes the per-graph classifications, counts by group, matched timing rows and percentile statistics. The figures directory contains the three regenerated plots. All 28 solver-free tests passed on Python 3.12.14. The plan-only test validated the 120 XML checksums and enumerated 960 unrun jobs across two configurations. Simulated child processes exercised resume, retry and crash recovery. The README gives the test and licensed execution commands.

### Configuration and limitations

The runner supports the example, a six-graph pilot, a 36-graph subset and all 120 graphs. Local legacy mode restores the upstream core-point calculation and BB stopping tolerance while retaining project fixes. The corrected default averages core points and uses a BB tolerance of 10⁻⁶. BQB retains 10⁻⁹ in throughput units. Only the Benders models change with the switch. BM and BQM provide repeated controls.

The comparison uses one graph per group, selected by index before execution. Generalizing the pilot’s success rates to all 120 graphs would require broader sampling. The local solver and hardware differ from the publication.

### References

[1] R. W. M. van Os, M. Geilen, M. Hendriks and T. Basten. Optimal Resource Allocation and Periodic Scheduling. IEEE RTAS, 2026, Sections VI–VIII. [Paper DOI](https://doi.org/10.1109/RTAS68450.2026.00015)

[2] Electronic Systems Group. APSP-toolset, release 1.0.2, benchmark directory. [Pinned artifact](https://github.com/TUE-EE-ES/APSP-toolset/tree/9ca72948db1526b48f63e0b614164e73d7c769f9/benchmark)
