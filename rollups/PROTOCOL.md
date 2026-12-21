# Rust rollups | initial analysis plan

Recorded 2026-12-21 UTC, before collecting the cohort. This is a versioned study plan,
not an independent preregistration. The original project and the previous paper
remain available on `main` at `fbef4c4`. The research branch asks a narrower question.

## Decision and evidence

A Rust performance sheriff observes a regression on a bundled merge. After one
member tested against the old base reproduces a signal, how much evidence can
still be gained from the other members? How many measurements are needed to
retrieve it? The primary unit is a merged rollup. A match is a fact about
recorded measurements. It neither identifies a unique cause nor establishes
what removing the member from the deployed bundle would do.

We have already inspected an earlier 2025 example (#147603), the search index,
the bot implementation and examples of the new format (including #166004,
#166114, #166152, #166230 and #161458). In particular we have seen API results
for all members of #166230. This pilot motivated the endpoints. Report a
sensitivity excluding the pilot and the other known examples. Do not use the
pilot as independent confirmation. Document extensions and changes separately.

## Sampling and provenance

* Query rust-lang/rust merged PRs titled like "Rollup of N ... pull requests"
  (also check title variants) from 2026-08-01 through 2026-12-13 UTC inclusive.
  This spans the adoption of the public member triage protocol and allows
  one full week after the last merge. Use a common cutoff at 2026-12-21
  00:00 UTC for comment creation. Comments and API summaries are mutable.
  Log fetch times and expose the identifiers and missingness. Do not infer the
  population from weekly reports alone. Report search truncation and duplicates.
* Distinguish a SHA list, an actual request to test, a measured member and an
  all-member result. Cross-check the roster, whole-merge comparison and previous
  master where available. Include neutral, improving and mixed events in the
  sampling flow. Preserve missing, failed and partial attempts. For each event
  use the same parent, metric, measurement key and baseline statistic for
  every compared version. Keep one record per event and member. Resolve
  reruns with a documented outcome-independent rule. Never count selected
  members as the whole population.
* Use the public Rust performance server's compile instruction counts
  (`instructions:u`). Primary platform x86_64-unknown-linux-gnu. Key by
  benchmark, profile, scenario, target, backend and frontend threads.
  Primary flag = server `is_relevant` and a strictly larger value than base.
  Retain continuous values and thresholds for alternative definitions.
  No conversion to time. AArch64 is a secondary analysis where covered.
* Primary comparisons require all listed members and a complete common panel
  for every flagged whole-merge cell on the primary platform. Check parentage
  and count failures. Also describe what would be lost on common support only.
  Use member measurements made for triage, not unrelated subsequent commits.
  Scope all estimates to observed cases. No imputation of missing gains.

## Questions fixed before collecting the cohort

1. Report the sampling funnel and evidence availability. Per complete
   regression event let D be its flagged cells. Let H_i be the subset also
   flagged in isolated member i. Report the union U, the largest H_i and
   the unmatched D minus U. Main contrast is the fraction of events with
   |U| > max_i |H_i|, including events with zero matches in the denominator.
   Also report the per-event gain divided by |D| and the fraction unmatched.
   A cell can occur in several H_i. These are neither independent defects
   nor independent replications. Distinguish a second match from additional
   coverage. Compare primary-only benchmarks, coarsening to benchmark names,
   and stricter magnitude gates.
2. Replay, revealing only the member queried. Use member tests as the cost
   unit. Report full enumeration, exact uniform random order, roster order,
   a simple prior from changed code or title and stopping on the first match.
   Evaluate paired event-level coverage at equal query budgets and the cost
   of leaving tests unrun. Separate attainable (hindsight) bounds from
   implementable policies. The archive does not contain arbitrary bundles.
   No simulated delta debugging or bisection presented as measurements.
   No wall-clock or infrastructure savings without cost data. Any new policy
   after inspecting aggregate outcomes is exploratory. Train only on strictly
   earlier events if training is used. Preserve data for a later temporal test.
3. Check whether additive approximations reproduce the aggregate movement.
   Departures can arise from noise, selection and interactions. Use matched
   non-flagged cells where observable, noise thresholds, sign and magnitude
   sensitivity. Describe maintainer dispositions separately from tested
   removal or recovery. Seek independently checkable follow-ups, including
   failures. If removal outcomes are unavailable, do not claim validated repair.

## Uncertainty and release

Report counts and intervals (Wilson for event proportions, paired resampling
at event level for means, sensitivity by calendar period where possible).
These describe uncertainty conditional on the sample, not coverage of hidden
or unmeasured merges. Report simple baselines, zero gains and negative results.
Document what the pilot, missingness, selection of benchmarks, non-random
triage and changing tooling permit. No decision threshold on a result or
target sample size justifies dropping cases. Avoid releasing personal fields,
full comment text, credentials, or upstream binaries. Publish compact derived
records, collection and scoring code, source pointers, tests and the manuscript.
