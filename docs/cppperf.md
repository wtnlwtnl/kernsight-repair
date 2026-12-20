# Does a whole-suite budget hide a regression when an optimization is removed?

## Study plan before scoring

Ho, Etemadi and Su's [CppPerf, ASE 2026](https://doi.org/10.1145/3832783.3834606)
pairs executable C++ optimization commits with their previous revisions.
We read the [authors' manuscript](https://arxiv.org/abs/2605.10890)
and looked at the pinned [artifact](https://doi.org/10.5281/zenodo.20097425),
including the code that parses durations and generates the test statistics.
The paper reports 35 of 347 patches with a significant test improvement
and 136 touching multiple files. We know these figures. We inspected
field names, types, counts, collection settings, the number of changed
files and the names of projects. We have not inspected the archived
durations, computed their ratios or selected projects on measured outcomes.

This analysis tests a motivation for a local budget. Suppose a team
considering a backout knows the typical whole-suite time and the
typical times of its individual tests on the optimized revision. Could
the old revision meet the whole budget while exceeding one of those
test limits? This question is about a candidate **backout** of a real
optimization. The direction is deliberate. No observation of a
maintainer's actual backout, demand for deadlines or use of our
method is implied. We will also describe the opposite direction,
with the old revision as reference. It can expose slow tests
introduced by an optimization. No version is executed in this study.

### Frozen units

* The entire 347-file dataset in Zenodo 20097425, SHA-256
  `e34b5da0881311872499cb6fa7624b67410e417bd543053afe17865daeddc7df`.
  Each file is one old / new commit comparison, covering 42 repositories.
  Never filter by significance. Count both commits and repositories,
  and show the largest contribution by one repository. The files
  without any test timings remain in the denominator and are labeled
  unavailable for the local comparison.
* For a suite take the authors' old and new full duration vectors,
  discarding the first of 31 entries as directed. Use their clocks,
  without summing test labels. Within a test use the published vectors
  directly. The archives report one warm-up and 30 repetitions, yet
  the 13,797 individual test records contain 28, 29, 59, 60, 90 or
  121 values per side. We do not know their correspondence to full
  runs. Use each published test label as an empirical distribution,
  including the long vectors. Flag comparisons with nonpositive
  clocks, different lengths, duplicate labels or missing values.
  Never invent old-to-new or test-to-suite matches. Use integer
  nanoseconds, rounding half to even. Treat a nonpositive observation
  as unavailable, not as evidence. State any necessary amendment
  before summarizing.
* The job event A is that a draw from the old suite is at most
  1.5 times the median of the new suite. For each recorded test j,
  event B_j is that a draw from the old test exceeds 1.5 times
  its corresponding new median. Report exact bounds over arbitrary
  couplings of the marginal empirical distributions on the fraction
  satisfying A and **at least one** B_j. A primary positive requires
  its lower bound to exceed one half. Also report possible positives
  with only the upper bound above one half. Ties never pass.
* A stricter secondary question asks for these same events **and**
  a new-suite draw at least 0.8 times the old-suite draw. Such a
  comparison cannot justify applying the optimization by a saving
  above 20% on total time. Bound this version over all old-new suite
  matchings too. This measures a blind spot of the whole-job goal.
  Neither comparison is a complete repair trial. There is no pilot,
  fresh confirmation, frozen two-edit rule or output veto.

### Checks on interpretation

1. Repeat both directions at joint multipliers of 1.1, 1.25 and 2.
   Repeat also with a 1.25 suite limit and a 1.5 test limit.
   Report intersections with the authors' archived Mann–Whitney
   improvement indicators at suite level and at any test. The two
   methods ask different questions. Neither conclusion validates
   the other. Compare the archived classifications to Section 3.1.
2. Check whether a **single named test** suffices for every primary
   positive and record the strongest witness. In the subset touching
   two or more files report the primary count separately. Stratify
   by repository and report the range after dropping one repository.
3. Repeat the main comparison with all clocks moved adversely by
   up to 5 ms, down to zero. Also perform a sensitivity check assuming
   the 28 and 29 readings are distinct members of 30 measurements,
   with the others completely unknown. For the test reference take
   missing values arbitrarily high, and for candidate violations
   treat all missing rows as on time. Ignore labels over 30 readings
   in this latter calculation. Report clock-only, missing-only and
   combined lower bounds. These are stress scenarios. The archive
   does not establish either missingness mechanism or time precision.

No distributional guarantee, significance test on the reused sample,
or false alarm rate is inferred. Baseline medians are fixed empirical
budgets. Even an exact lower bound concerns these marginals only.
A later attempt to build any promising project is separate and should
fix its selection rule before running.

## Exact bounds

Write a for the observed fraction satisfying A and b_j for the
fraction satisfying B_j. With only the marginal empirical laws and
no pairing information, the fraction of interest ranges from

    max(0, a + max_j b_j − 1)  to  min(a, sum_j b_j).

To minimize the overlap, nest all late-test events and place the
largest across the complement of A first. To maximize it, fill A
using disjoint parts of those events until A is covered or no more
events remain. The marginals can be realized by splitting equally
weighted draws on a common probability space. No rounding to a
number of 30-row matches is needed for the test labels. The lower
bound always has a single-test witness. A clock relationship such
as one event duration being part of another may narrow the range.
We make no assumption of such a relationship across different clocks.

For the stricter question first find the range of a for the
additional whole-time comparison. The old and new suite arrays
have equal size. Assign the smallest unused new time to the
smallest eligible old time for which it saves strictly over 20%.
Each matched pair is safe to keep in a maximum matching. If the
old time was matched to a larger new one, that other new time can
serve any later old row that the first new time was serving. Old
rows too small for this new time cannot use any remaining one.
Subtract the number matched from the eligible count to get the
minimum number of non-savings. For the maximum, exchange sides and
test the weak inequality. Ineligible rows can absorb all remaining
partners. Arbitrary couplings of the two uniform samples cannot
improve these extrema since they are mixtures of permutations.
Use the lower and upper values of a in the respective overlap
formulas. The test marginal assignments remain free in each case.

[Tests](../tests/test_cppperf.py) compare both endpoints to enumeration
of old-to-new and suite-to-test matchings on small panels. All raw
suite times and test vectors were positive, with consistent per-label
lengths and no duplicate test names within a record. No amendment
was needed.

## Results

In the backout direction 15 of 347 commits from seven repositories
have a majority overlap under **every** coupling. Another 78 allow
such an overlap under some couplings. For 241 the upper bound
does not exceed half. The remaining 13 lack individual test records.
In 11 of the 15, every coupling also gives a majority overlap when
we require the new suite to save at most 20% against the old.
Eleven of the 136 multi-file commits meet the primary condition.
The largest contribution, four, comes from GEOS. Dropping one
repository leaves between 11 and 15 positives, with the fraction
ranging from 11/341 to 15/327. Four cases are positive in both
directions. Different tests can slow down on different versions.

Each cell below gives the number meeting the majority criterion
under every coupling followed by the number meeting it under some
but not all couplings. The stricter columns add the non-saving
condition. All 347 remain in the denominator, including the same
13 unavailable throughout.

|Suite / test multiplier|Backout|Backout, stricter|Forward|Forward, stricter|
|---|---:|---:|---:|---:|
|1.10 / 1.10|57 + 99|54 + 102|57 + 98|54 + 104|
|1.25 / 1.25|27 + 104|19 + 112|35 + 99|21 + 113|
|1.25 / 1.50|11 + 80|11 + 80|11 + 80|11 + 82|
|1.50 / 1.50|15 + 78|11 + 80|12 + 79|9 + 82|
|2.00 / 2.00|4 + 12|3 + 12|0 + 12|0 + 12|

Several labels take just 10 or 20 ms. The following counts are
the retained positive **lower** bounds at the 1.5 multipliers.

|Sensitivity|Backout|Backout, stricter|Forward|Forward, stricter|
|---|---:|---:|---:|---:|
|Recorded marginals|15|11|12|9|
|Adverse 5 ms|8|5|4|2|
|Missing observations|9|7|2|2|
|Both|6|4|0|0|

The six primary cases that survive both perturbations come from five
repositories. In primecount, for example, the archived `api` label
has a median of 0.85 seconds on the old version and 0.49 seconds
on the new version. The suite medians are 67.35 and 68.485 seconds.
Even after the two perturbations the overlap lower bound is 29/30
and its stricter counterpart is 14/15. This is a counterexample
to treating one overall duration as a substitute for all test
durations in the archive. The records do not establish that the
cache change caused either difference.

## Publication and clock audit after scoring

We found several distinct indicators. The planned comparison counts
11 files with the suite Mann–Whitney flag and 168 with a positive
test-level aggregate. Three and thirteen, respectively, are among
our fifteen. Counting individual test rows with a positive
Mann–Whitney flag gives 91 files. Row counts and aggregate counts
differ in 136 files. The archived `src/utils/test_analyzer.py`
computes the aggregate by comparing p-values and also checks the
size of the change for a row flag. No single one of those fields
reconstructs the authors' group of 35.

The directory `data/significant/` has exactly the **35** files
reported in the manuscript. Each is byte-identical to the copy
in `data/dataset/`. Membership coincides with having at least
one row with the paired-test flag, and also with having at least
one row containing **both** that flag and the Mann–Whitney flag.
This is an equality of file sets. It cannot establish how the
authors made the selection. Nine of the 35 meet our primary
criterion, five survive both sensitivity checks. We use the
published directory for this comparison and keep every original
indicator in the separate audits.

We also checked the launch structure because the sum of test medians
on one fmt version exceeded 35 seconds while the reported suite
median was below half a second. The framework can choose between
two different timers for each vector. In 46 jobs test scripts contain
separate commands. Those clocks need not describe one physical run.
In 301 cases from 39 repositories both commands explicitly invoke
`ctest --output-on-failure`. Restricting to those after seeing the
initial results gives 13 primary cases (five repositories), including
ten meeting the stricter condition. Four survive both perturbations,
three under the stricter question. A [follow-up](cppperf-replay.md)
takes all four. Physical replay has a different target and is
essential before interpreting these as local delays on new runs.

## Recheck

[Archived timing marginals](../results/cppperf/README.md) ·
[per-case bounds](../results/cppperf/bounds.jsonl.gz) ·
[study](../results/cppperf/study.json) ·
[selection audit](../results/cppperf/audit.json)

~~~sh
python scripts/cppperf_data.py --out results/cppperf --verify
python scripts/cppperf_study.py --out results/cppperf --verify
python scripts/cppperf_audit.py --out results/cppperf --verify
python -m pytest tests/test_cppperf.py
~~~

For an independent check against the original 27 MB archive run

~~~sh
python scripts/cppperf_data.py --fetch --verify-source --out results/cppperf
python scripts/cppperf_audit.py --source data/cppperf/CppPerf-main.zip --out results/cppperf --verify
~~~

Only acquisition requires a connection. The scripts read the JSON
members, never invoke their commands or import third-party scripts.
