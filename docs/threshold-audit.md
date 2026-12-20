# Do maintainers change performance gates?

The experimental thresholds in this project are design points. We would
like to distinguish a plausible maintenance question from a claim about
what fraction of projects need a particular setting. This contextual
audit follows the mixed replication. We have read the documentation of
ASV and github-action-benchmark, including their worked examples. We have
not inspected the results of the commit queries below. No observation in
this audit changes the interventions, target values, cohorts or primary
comparisons.

## Sampling rule

Search public GitHub commit messages using the following four queries.
Append `is:public committer-date:2025-01-01..2026-10-31` to each. Use
best-match order. Keep at most the first ten results per query, including
irrelevant hits. This convenience sample is conditioned on mentioning a
gate and on the search engine's ordering. The URL list pins the actual
hits. A future search may return different results.

1. `"performance regression threshold"`
2. `"benchmark threshold"`
3. `"alert-threshold" benchmark`
4. `"regressions_thresholds"`

Inspect the public diff and description on the first occurrence of each
commit. Treat the same SHA in multiple forks as a single change. Code the
following observable outcomes in order.

* **Changed**. An enforced or reported timing or throughput comparison
  has a different explicit numerical tolerance or time limit in the
  same context before and after. Retain both displayed settings. Note
  whether the scope is a named workload, a group of tests or a shared
  rule. An edit that only changes a measured baseline is insufficient.
* **Scope**. Which targets are evaluated changes, or a new performance
  limit is added or removed, without a verifiable old and new numerical
  tolerance for an existing check.
* **Other**. No visible change of either kind, including changes in
  purely diagnostic prose or illustrative tests of a benchmarking tool.
* **Unknown**. Unavailable or incomplete evidence prevents deciding.

Do not interpret a threshold for *alerting* as a threshold for *accepting
a repair*. Changing the former is evidence that performance criteria and
their granularity evolve. It gives no estimate of the probability of
post-trial renegotiation. This audit has no access to developer intent
beyond published descriptions. Report single-reader coding as such.
Keep only source links and factual annotations, without author metadata,
emails, file contents or raw diffs.
