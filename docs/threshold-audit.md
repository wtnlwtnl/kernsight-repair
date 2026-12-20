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

## Evidence

The [commit ledger](../manifests/gates.json) keeps all 40 links in
order. There were 37 distinct commit identifiers. A single reading
classified six as Changed, eight as Scope, 23 as Other and none as
Unknown. Matching numerical edits were checked in all six positive
diffs. The two different hashes A1 and A4 describe a merge and its
underlying patch. In addition, four of the six numerical edits repeat
one workflow change across a single organization. The substantive
evidence is therefore three distinct examples. This is a check for
the existence of such changes and not a prevalence study.

|Published change|Timing criterion visible in the diff|Caveat|
|---|---|---|
|[swift-idna](https://github.com/swift-dns/swift-idna/commit/7abb2bbb837030c96a0884a03f764f92edfe8cd0)|One named p90 CPU limit moved from 170,000,000 to 160,000,000 for its maximum and from 160,000,000 to 150,000,000 for the minimum.|The [workflow](https://github.com/swift-dns/swift-idna/blob/7abb2bbb837030c96a0884a03f764f92edfe8cd0/.github/workflows/benchmarks.yml) compares static limits separately from the current benchmark baseline. The thresholds can themselves be updated from measurements.|
|[tr31](https://github.com/moov-io/tr31/commit/36a2f8fac1ddae33e4abd54c9d24bd35e8749cb5), [iso8583](https://github.com/moov-io/iso8583/commit/d2e88e350ff9a037f7d0211d7a00ec5d2558171a), [metro2](https://github.com/moov-io/metro2/commit/7a61280c7c6964a683784602a842a9a603825265), [pamspr](https://github.com/moov-io/pamspr/commit/a2676c9f0252b58b027058fa70dfd4bba4b5f2c8)|The alert ratio changed from 120% to 150%.|Repeated template. Sampling and the runner also changed. Alerting does not imply automatic rejection.|
|[Lighthouse checks](https://github.com/dantun9090-crypto/phlab-0c310b4c/commit/140a5f3cb5393e106d15a190ca2f8221c55bd773)|Largest contentful paint tightens from 2,500 to 2,100 ms on desktop and relaxes from 2,500 to 11,000 ms on mobile.|Composite scores and other limits changed as well. A timing rule for one context does not describe the other.|

A counterexample to relying on a commit message alone is
[A6](https://github.com/narumij/swift-ac-collections/commit/dc4d011dd7a77cc1aa2e39082f095d2ce7b00484). The warning text changed from 15% to 20% while the
comparison already used the latter. [A10](https://github.com/narumij/swift-ac-collections/commit/e4d4233f18b516ae52fb98657dbe16bacbde5093) added a 30%
check alongside the 20% check. It could be redundant. We record the
additional condition without treating it as replacing the old one.
The audit checks explicit configuration changes and does not assert
that any workflow actually ran.

[ASV's documentation](https://github.com/airspeed-velocity/asv/blob/main/docs/source/asv.conf.json.rst)
illustrates a default 5% threshold and a configuration with 1% in
general and 20% for a named benchmark.
[github-action-benchmark](https://github.com/benchmark-action/github-action-benchmark#alert-threshold-optional)
supports different alert and failure thresholds. An increase relative
to a previous time and a saving relative to the current time have
different denominators. We have not translated these settings into
repair acceptance probabilities.

~~~bash
python scripts/gate_audit.py
# Optional, requests the six public diffs via the GitHub API
python scripts/gate_audit.py --check-sources
~~~

The offline command checks the pinned hit order, duplicate handling,
codes and totals. The optional command checks the six numerical
pairs against public patches. Neither checks the qualitative judgments
or reruns a live search.
