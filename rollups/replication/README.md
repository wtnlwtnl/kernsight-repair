# Does one additional comparison per positive rollup survive remeasurement?

[Task selection](PLAN.md) · [Unflagged comparator](COMPARATOR.md) · [Two version controls](DETERMINISM.md) ·
[Same-binary check](PLACEBO.md) · [Same member across counters](ALIGNMENT.md) · [Selected keys and revisions](cases.csv) · [Benchmark digests](inputs.json)

These are four official compiler binaries per event. P is the parent,
W is the whole merge, A is a best member, and B is the first member
that matches the chosen key outside A. A and B denote compilers built
with just that PR on top of P. The task selection favors inexpensive
keys. The archived margins are selected on the outcome.

An additional pass uses a [member C](comparators.csv) whose change on the
chosen input did not pass the service threshold in either direction. It
is matched to B by path tier where possible and then by churn. There is
no eligible C for #164285. Of the other 30, 29 share the path tier (all
except #164931). All B and 29 C diffstats agree with their reconstructed
versions. The exception is C in #162117. This comparison can show why
the directional test alone is weak even when a genuine effect is present.

## Repeating the original four-way comparison

All 31 selected comparisons have a complete set of twelve traces per
condition (P, W, A and B, three processes each). The question requires
three increases on the same configuration. B must exceed A, B must
exceed P and W must exceed P. The [summary](results/summary.csv) gives
the number satisfying all three. Zero requires a strict increase.
At a positive margin the lower limit is inclusive.

| Counts | Any strict increases | All three at least 0.2% |
|---|---:|---:|
| Original archive | 31 | 17 |
| New processes, medians | 23 | 13 |
| New processes, observed ranges | 20 | 11 |
| Version controls, medians | 22 | 14 |
| Version controls, observed ranges | 21 | 10 |

The range comparison uses the smallest numerator and largest denominator
from separate runs for each inequality. In the controlled setting at a
0.2% margin the first inequality held for 15 of 31 rollups on medians.
Adding the second left 14. Adding the third retained those 14. Because
we selected on a positive result in the archive, a count of 31 there
at zero is expected. We cannot use these counts to estimate a detection
rate or a proportion of causal PRs.

## Adding the unflagged member

For the 30 common tasks the controlled medians give the following
[paired counts](results/paired_summary.csv). `B only` means that B
passed all three comparisons while C failed at least one of them.
The last column counts the subset of B successes for which B also
exceeds C by the required margin.

| Required increase | B only | C only | Both | Neither | B passes and clears C |
|---|---:|---:|---:|---:|---:|
| Strict | 16 | 1 | 5 | 8 | 21 |
| ≥0.1% | 17 | 0 | 0 | 13 | 17 |
| ≥0.2% | 13 | 0 | 0 | 17 | 12 |
| ≥0.5% | 5 | 0 | 0 | 25 | 5 |

At 0.2% the last count drops to ten under the range rule. Those ten
survive excluding both the unmatched tier and the diffstat exception.
We chose C after observing early measurements of the original four
builds and ran it separately. It need not be inert. We do not treat
its success rate as a false positive rate.

In the [same-binary diagnostic](results/placebo_summary.csv), 124 of
124 controlled P, W, A and B triples admitted a strict joint increase
for some ordering of the *same three counts*. Only one admitted this
at 0.2%. In actual acquisition order these counts were 43 and one.
Sharing the parent run between B and W increased the mean fraction
of [single-run combinations](results/sampling_summary.csv) reaching
0.2% on both parent comparisons by less than 0.1 percentage points
over independent choices of parent run. A sustained bias in the
parent binary would affect both calculations.

## Verify the released experiment

From `rollups/` run

```sh
temp=$(mktemp -d)
PYTHONPATH=src python replication/select_cases.py --output "$temp/cases.csv"
cmp "$temp/cases.csv" replication/cases.csv
PYTHONPATH=src python replication/select_comparators.py --output "$temp/comparators.csv"
cmp "$temp/comparators.csv" replication/comparators.csv
python src/transport.py
python src/comparator.py
python src/placebo.py
python src/alignment.py
```

The scorer checks the revisions, archive and input hashes, option lists,
tools, condition, execution order and repetitions. Its outputs include
per-process ranges in `results/tasks.csv`, event contrasts at each margin
in `results/comparisons.csv`, denominators in `results/summary.csv` and
paired decisions in `results/agreement.csv`. In the latter, `p10` counts
events passing in the original setting only, `p01` in the controlled
setting only. At zero margin a strict increase is required. Positive
margins are inclusive, always relative to the right operand. One basis
point is one hundredth of a percentage point.

The comparator pass has three corresponding files. `comparator_tasks.csv`
contains C only. `paired.csv` contains all five counts. `paired_summary.csv`
cross-tabulates the same three inequalities with B or C. The `bc` column
compares B directly to C. The `b_strict` column additionally requires all
three original comparisons using B. The local range rule uses the lowest
of the three left-hand values and the highest of the three right-hand
values. It does not estimate a population quantile.

The same-binary check uses every measured triple from a role. The
`placebo` tables report single and paired increases from six assignments
of one triple to three roles. The `sampling` tables use every choice of
one count per actual version, with a common parent (27 combinations)
or separate choices of parent counts (81). Both sets keep the first
observed assignment separate. None of these recombinations is an
additional experiment. See [the calculation](PLACEBO.md) for the
reason a common reference can elevate the number of paired increases.

## New measurements

See [host requirements](../REPRODUCE.md). The example uses one allowed
logical CPU and an existing native compiler for Cargo dependency discovery
only. Supply the path of a real Linux rustc binary if the ordinary `rustc`
is a rustup shim that needs a separate environment. Use a fresh path on
an executable volume. The checked-in manifests are used as locks.

```sh
export PYTHONPATH=src:case
temp=$(mktemp -d)
cpu=$(python -c 'import os; print(min(os.sched_getaffinity(0)))')
python replication/prefetch.py "$temp/lab" "$(rustup which rustc)"
taskset -c "$cpu" python replication/runner.py "$temp/lab" "$temp/base" \
  --controlled "$temp/fixed" --strict
taskset -c "$cpu" python replication/comparator_runner.py "$temp/lab" "$temp/base" --controlled "$temp/fixed"
python src/placebo.py --observed "$temp/base" --controlled "$temp/fixed" --output "$temp/tables"
python src/comparator.py --observed "$temp/base" --controlled "$temp/fixed" --output "$temp/tables"
python src/transport.py --observed "$temp/base" --controlled "$temp/fixed" \
  --output "$temp/tables"
```

To test a single full, dependency-free workload, add `--only 165760`
to both runners and `--partial` to all three scorers. Inputs are acquired once
and checked against the benchmark digests. The prefetch stage uses
`cargo fetch --locked`. We added this step after dependency retrieval
failed for #162631 and #162859. The runner resumes completed roles while
retaining already successful measurements. `--record` was used only to
collect initial hashes. Do not use it for replication.

The two measurements for a given binary use fresh target and measurement
directories at the same paths. The first condition uses the ordinary
version strings. The second sets both version variables in
[DETERMINISM.md](DETERMINISM.md). The first comparison on a few early
binaries preceded the addition of this control. The runner archives the
hashes of both toolchain components and the exact arguments with a
normalized root. It never publishes Cargo's environment. Cachegrind
counts instruction references in the final rustc or rustdoc process.
Dependencies, the warm-up, patching, Cargo and separate linker processes
are outside this count. Incremental patched jobs here apply the first
println patch after the warm-up. The small source studies additionally
execute the unchanged step and any earlier patch in the local sequence.

Use the observed contrasts as a portability test. Shared source snapshots,
wrapper options and instrumentation can all differ from the public service.
A repeated sign is much weaker evidence than a repeated relevance decision.

## Dependence on the selected workload

On 21 December 2026, after 28 paired repetitions and before the C pass,
we observed that eight of the 31 choices use `include-blob`. Five of
these eight did not pass the three directional comparisons with the
version controls. We added an exploratory sensitivity check. Use **all**
workload names from the pinned choices, without pooling distinct versions.
Compute the rate over rollups, the mean of rates giving each distinct
benchmark name equal weight and the range of rollup-weighted rates after
omitting one benchmark name at a time. Keep the per-name numerators and
denominators. For the comparison with C use only common cases, keeping
B and C paired, and also report the signed difference of indicators on
those cases. Neither exercise assumes independent rollups or workloads.
The ranges describe changes in weighting, not confidence intervals.
## Repeating matches when only tests changed

[Separate diagnostic](tests_only/README.md) on one matching input per
tests-only member in the complete panels. Three of 12 pairs still passed
a 0.2% margin for both the whole and the tests-only build across three
fresh runs, including one outside `include-blob`. The question concerns
a selected match. It supplies no estimate of the false positive rate.
