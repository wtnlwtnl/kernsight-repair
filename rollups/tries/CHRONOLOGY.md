# When was review evidence visible, and how much information is needed?

21 December 2026 UTC. Exploratory audit after the main review analysis,
the [one-week check](../later/README.md) and initial measurements on
a missing comparison. We have read example bot messages including
the rollup warning on #165569, and inspected the
[bot decision](https://github.com/rust-lang/rustc-perf/blob/ee091931ffa5a28947ea277053ad1545aaadad9e/site/src/github/comparison_summary.rs#L221-L230).
The November and December Rust versions are not the same as the
measurement service. The service can itself change over time.

## Historical visibility

We matched reports by creation time, so an edit after the merge is a
possible source of leakage. For each of the 367 and 15 reports already
identified, query the public comment again. Check the number, author
type, creation time and body against the cached record, retaining
no comment text. Seek the updated time and last edit metadata. Use
a conservative replay limited to reports with both last edit and
last update before the merge, or no edit and last update before the
merge. Count unavailable records separately. If the original selected
report fails these checks, give that member no promotion. Do not
replace it. Show this contrast against path for the original sample
and next week separately. Service measurements and thresholds are
still retrospective.

## A comparator available directly in the discussion

Rust's bot can also publish a directive such as `@bors rollup=never`
or `@bors rollup=iffy`. These directives indicate a risk of batching
but do not establish how the final PR was approved. We know from the
source that the choice between modes can depend on how many benchmarks
changed. Compare at **one** query, fixed path tie-break:

1. Under the original revision criteria, prioritize `never`, then `iffy`,
   then no directive. Also compare a single bit for either warning.
2. Regardless of PR head, prioritize any PR with a `never` or `iffy`
   in any of the identified reports, and, separately, rank by a regression
   or mixed heading on its latest identified report. These deliberately
   coarse rules can reflect evidence on an older revision.
3. Compare the count rule to each alternative using the same paired
   bounds, with a contrast to path as context. Report how often the
   first choice actually changes. Inspect the subset of review-based
   promotions without the strongest warning. Never infer a violation of
   project policies from a PR that was eventually included in a rollup.
   These analyses supplement the frozen rules. No tuning, replacement
   of the main estimates or pooling across time windows.
