# How many fresh starts does a timing claim require?

## Question and scope fixed before the measurements below

[Chen et al., ASE 2026](https://doi.org/10.1145/3832783.3834367)
study detectability-guided microbenchmarking. They estimate a
minimum detectable effect, stop when resolution is adequate or
unattainable within a budget, and test for regressions using two
effect thresholds. They consider AR(1), Newey–West and fork-based
variance estimates as well as an independence baseline.
The [paper](https://doi.org/10.24406/publica-11126) received an
ACM SIGSOFT Distinguished Paper Award on the
[conference program](https://conf.researchr.org/program/ase-2026/program-ase-2026).

We ask a different question about our repair criterion. Does
replacing random measurements with adjacent ones invalidate the
required majority? How much does protection against this risk
cost on **the same fixed archive**, in terms of decisions and
the number of random starts? A developer may want to validate
a proposed restoration with fewer switches between requests.
A complete release, working repair, independent tests or onset
cannot be recovered from these measurements.

We have read the paper and the RQ3 analysis code, counted entries,
looked at headers, a few example records and file formats, and
calculated synthetic cutoffs. We know the paper's results. We
have not computed vote rates, linked detections to this target
or evaluated runs of any length on these records. This is a new
analysis of published data. We will not execute downloaded code,
load pickle objects or train a detector on the test records.

## Frozen input

Use [the authors' package](https://doi.org/10.5281/zenodo.21760554)
under CC BY 4.0, SHA-256
`6a4bdfb393ca563f57184630ae66ac88320e0607c3dac2c918d0ac2b9c30170d`.
It contains Eclipse Collections, RxJava and Zipkin results. Include
all 3,060 distinct mutant–benchmark–parameter rows of
`results/mde-reproduce/rq3/case.mar1.delta0-0.001.delta-0.05.flat-0.01.all.csv`,
representing 81 distinct mutation labels. Use its MAR1 detection
field as published. Check against all paired raw JSON files for the
same mutant, benchmark, parameter index and parameter values.
Reconcile the matching log with the archive and report any exclusions.
Keep a digest of each source and the aligned binary votes, not copies
of the input source code or the measurements themselves.

For each row require a pair of matching throughput arrays of five
forks and 100 one-second iterations per fork in ops/s. Require all
entries finite and strictly positive. Match **ordinal** fork and
iteration numbers. The JVM runs were separate. There was no real
paired deployment, and no crossed intervention on two mutants.
The performance mutation uses the authors' heavy-weight operator
with a sleep. Its removal is the only candidate. At throughput
A for the unmodified binding and B for the mutant, a vote means
B < (1−g) A, the reciprocal-throughput time saving condition for
returning to the unmodified binding. This excludes the job deadline
and functional checks. Do not interpret inverse throughput as
observed individual request latency.

Use the last 50 of the 100 iterations in each fork for the primary
250-position roster, following the fixed warm-up split of the
paper's Standard comparison. Use g = 0.20 as in our main study.
Use the same split at g = 0.05 to relate the indicator to the
MAR1 setting. Treat the full 500-position roster and a 25-place
circular rotation of B within each retained 50-iteration fork as
separate sensitivity analyses at both thresholds. Rotation can
change the target itself. Never pick the setting with a favorable
result. A published alert tests a different quantity using
different evidence. Compare its overlap with the finite vote target
without treating either as a ground-truth label for the other.

## Draws from a sealed roster

Define a null table by **at most half** its positions voting one.
This finite-table property is known exactly. For the single-action
design take 26 draws and compare 18 votes with 21, the respective
independent and alternating-position thresholds. Use fixed chunks
of length b = 1, 2, 3, 4, 5, 6, 13 or 26, truncating only the
final chunk to fit 26. Draw a fresh uniformly random fork and
position with replacement at each start. Take consecutive positions
in the same fork, wrapping around that fork only. Thus even the
26-position schedule gives every draw exactly the same marginal
chance of a hit. A repeated draw costs a vote. There is no
re-execution of the software or extrapolation to fresh traffic.

Count every possible starting position in each fork. Convolve the
resulting integer histograms across starts. Use exact integer
comparison against 5%, without Monte Carlo error. On null tables
report how many individual false-return probabilities exceed 5%,
and their maximum and mean. On positive tables report mean return
probability. Break down primary outcomes by project. Also report
distinct mutants affected and means with equal weight per mutant
having any table in that class. The parameter rows overlap in
code and often share a mutation. We make no sampling inference on
the prevalence of a problem.

## Sharp cutoffs with dependence inside a chunk

Use a common probability p for a vote at each position **averaged
over a chunk**, conditional on each prior history. Given the fixed
roster and independent uniform starts this holds even when chunks
overlap, a last one is shorter, or earlier results affect dependence
within a new chunk while preserving its conditional mean.
For a false condition p ≤ 1/2. Allow any conditional distribution
of the count in each chunk with this bound on its mean. Alternative
claims and their witnesses are fixed before the first start.
Across chunks the law may otherwise depend arbitrarily on the past.

Starting from a required remaining count k at the last step, compute
the largest probability of reaching it. At a chunk of size m and a
required s, let F(s) be the optimal continuation for the remaining
chunks with F(s) = 1 when s ≤ 0. At the terminal stage F(s) = 0
for s > 0. The preceding value is

~~~text
max over integers 0 ≤ i ≤ m/2 ≤ j ≤ m
    ((2j−m) F(s−i) + (m−2i) F(s−j)) / (2j−2i).
~~~

For i = j use F(s−i). Increasing the count can only help. Hence
it suffices to saturate the mean constraint at m/2. Probability
vectors with fixed mean and total mass form a bounded polytope.
Three positive coordinates would allow a small nonzero perturbation
preserving both constraints in either direction. So a vertex has
at most two, yielding this formula. A maximizing transition at
every history, assigning positions uniformly given its count,
realizes the bound with common conditional mean one half.
The sharpness claim applies to this history-dependent class. On a
particular sealed roster direct convolution may give a much lower
risk. This is a generalization of the original fair-bit recursion,
not a replacement for a measured execution budget.

Report the smallest deterministic vote cutoff giving a 5% bound
on the total count. If the test can never return, include that
outcome. With fewer than five chunks, a fresh fair all-hit or
all-miss chunk already makes unanimity too likely. Keep the same
26 observations for each schedule. As a diagnostic also enumerate
the 13- and 16-row cutoffs without reassigning those horizons to
the single-candidate application. For the repair rule the same
first-false-level argument applies separately to the chosen
schedule and cutoff. It does not cover trying multiple schedules.

## Results

### Reconstruction

All 3,060 published parameter rows were recovered. The project
indexes point to 1,371 distinct file pairs. The first pass stopped
on an empty baseline. That pair has no published row. Record it
in the [inventory](../results/ttmde/input.json) and keep 1,370
paired files. The raw directory has 102 unindexed mutant files
and 103 unindexed baseline files, 57 and 27 of which are empty.
No such file is a new test. The counts below concern votes at
matched positions in separately launched JVMs.

At the primary threshold 857 of the 3,060 tables have more than
125 votes. The published MAR1 comparison signals on 850 of them
and on 339 of the other 2,203. At 5% saving, 970 qualify and
MAR1 signals on 948 of those plus 241 of the remaining 2,090.
The original comparison uses the authors' stopping procedure,
not the last 50 positions alone. Neither discrepancy measures a
false detection or a missed repair.

### Same marginal probability, different error

On each null table we computed the exact chance of a false
return. The two central pairs of columns count tables exceeding
0.05. The last pair is the average probability of a return on
positive tables using the chunk-specific cutoff, with each table
weighted equally. There is no qualifying cutoff for one or two
starts. An unavailable procedure abstains on every table.

| Chunk | Starts | Cutoff | 18 votes at 20% | 18 votes at 5% | 21 votes at 20% | 21 votes at 5% | Adjusted return at 20% | Adjusted return at 5% |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 26 | 18 | 0 | 0 | 0 | 0 | 99.45% | 95.45% |
| 2 | 13 | 21 | 0 | 6 | 0 | 0 | 99.11% | 93.22% |
| 3 | 9 | 22 | 2 | 12 | 0 | 0 | 99.06% | 92.74% |
| 4 | 7 | 23 | 10 | 41 | 0 | 0 | 98.95% | 92.14% |
| 5 | 6 | 24 | 12 | 52 | 0 | 3 | 98.87% | 91.83% |
| 6 | 5 | 26 | 14 | 58 | 0 | 4 | 98.49% | 90.77% |
| 13 | 2 | – | 17 | 100 | 14 | 66 | 0% | 0% |
| 26 | 1 | – | 51 | 234 | 45 | 178 | 0% | 0% |

At length 26, for g = 20%, the worst rate under the original
18 votes is 40%. Across all null tables the mean is just 0.529%.
The 51 above 5% involve 28 of the 75 mutation labels represented
among the nulls. The [alternating-position test](carryover.md)
still exceeds 5% on 45. One fork can correlate many same-parity
positions. The chunk-specific tests never exceed 5% on a null
table in any of the six settings.

In Eclipse Collections' `CountTest.serial_lazy_jdk` at
`megamorphicWarmupLevel=3`, paired with the mutation at
`AbstractRichIterable.count_463`, the five counts are
**0, 0, 0, 50 and 50**. This example was selected after inspecting
the maximum risk. Starting in either of the last two forks makes
all 26 votes favorable, although a uniform position succeeds
only 40% of the time. One cannot tell from ordinal alignment
whether this reflects different physical environments, optimization
by the JVM or another cause.

| Source | Null tables at 20% | Above 5% | Affected mutants | Null tables at 5% | Above 5% | Affected mutants |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Eclipse Collections | 1,219 | 25 | 9 | 1,185 | 140 | 21 |
| RxJava | 625 | 14 | 7 | 549 | 43 | 10 |
| Zipkin | 359 | 12 | 12 | 356 | 51 | 20 |

Sensitivity to alignment and warmup was smaller than sensitivity
to the saving. At 20% the contiguous procedure exceeded 5% on
52 of 2,205 null tables retaining all iterations and 55 of 2,204
after rotation. At 5% those counts were 245 of 2,094 and 246 of
2,093. The calibrated procedures protect this sealed-roster target
at the price of fewer reports. They do not calibrate the original
TT-MDE procedure.

### How concentrated is the utility?

Of 857 positive tables at 20%, 852 are from RxJava. The 32
mutation labels contributing positives include three accounting
for 281, 133 and 116 tables. First averaging the positive-table
probabilities within mutation, then giving each mutation equal
weight, changes the estimated return at the adjusted thresholds
from 99.45% to **88.27%** for 26 starts and from 98.49% to
**83.76%** for five starts. At 5% saving the corresponding estimates
are **76.29%** and **58.08%** after giving equal weight to each
mutation represented among the positives. Counts of parameters
alone overstate how broadly the schedule works in this archive.

## Reproduction

See [attribution and license](../results/ttmde/NOTICE.md). The
[derived tables](../results/ttmde) retain lists of votes per fork
in hexadecimal, least significant bit first. A return count in
`paths.json.gz` uses denominator N raised to the number of starts,
with N the number of eligible positions. The [analysis](../scripts/ttmde_study.py)
rechecks the maximizing conditional law by propagating probabilities
forward. Run offline with the project environment.

~~~sh
python scripts/ttmde_study.py --out results/ttmde --verify
python -m pytest tests/test_starts.py tests/test_ttmde.py
~~~

For a separate audit from the 273 MB archive, add the next command.
Omit `--out` and `--verify` on the data and study commands for a
fresh calculation under `runs/ttmde`.

~~~sh
python scripts/ttmde_data.py --fetch --out results/ttmde --verify
~~~
