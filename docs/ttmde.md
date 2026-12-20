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
