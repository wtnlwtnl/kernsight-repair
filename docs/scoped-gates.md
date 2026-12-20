# Can a narrower timing check change while a broader one remains?

The [first audit](threshold-audit.md) found numerical and scope
changes. It does not say whether teams add, remove or change one
deadline **alongside** a broader check in the same job. This smaller
follow-up asks for that narrower pattern in settings that make
it directly observable. The follow-up uses public k6 load tests.
They have a vocabulary for aggregate metrics and filtered metrics.
The [documentation](https://grafana.com/docs/k6/latest/using-k6/thresholds/)
explains that thresholds can fail a test. A repository need not
actually run its configured checks. The first study and the manuscript's
outcomes so far are known. No new queries in this follow-up have been
inspected at this point.

## Procedure

Use public GitHub commit search by best match for each expression,
with the suffix is:public committer-date:2025-01-01..2026-10-31.
Keep the first ten hits per expression, or all if fewer. Record
commit links in order and code once per distinct SHA. Keep forks,
documentation, test utilities, ambiguous diffs and unmatched hits
visible. Count distinct repositories separately.

1. k6 "per-endpoint thresholds"
2. k6 "group_duration" thresholds
3. k6 "thresholds" remove
4. k6 "http_req_duration" relax

Inspect the diff and relevant before and after files. Code the
strongest visible evidence in this order.

* **Nested**. At least one active duration threshold for a named
  subgroup or operation appears, disappears or changes its time
  bound. An unchanged or modified parent duration threshold governed
  the same script before and after, over a genuinely enclosing
  operation such as an iteration or outer group. A single measure
  scoped differently across two independent tests does not suffice.
* **Pooled**. As above, but only a broader population of measurements
  persists, for example all HTTP requests and a particular route.
  The pooled percentile of a mixture is not a sum of durations.
* **Scoped**. There is a visible change to a filtered or individually
  named timing requirement, without adequate evidence of the broader
  requirement above. Include new tests here if only the post-state has
  both checks.
* **Other**. The visible change is only an aggregate time limit,
  load, data, naming, implementation, untimed check or explanatory
  prose. Ignore changes to rates, request counts, tags or statistical
  notation that leave the duration checks unchanged.
* **Unknown**. Insufficient source evidence for a classification,
  including truncated or unavailable files where relevant.

Record paths and the two relevant observable changes for positive
cases. A script referring to a variable in both versions counts
only if the value changed in a verifiable way or the corresponding
check was added or removed. A disabled threshold is not active.
Do not infer what the developer intended, the prevalence of such
changes, or the distribution of targets after a fix. A percentile
gate is distinct from the paired majority criterion in the paper.
Do not change any experimental timing limits based on the results.

## Results

[Ordered ledger](../manifests/scoped-gates.json) · [Recount](../scripts/scoped_gates.py)

Search returned 10, 6, 10 and 10 hits. Three SHAs repeated. Counting
each SHA once gives 33 commits in 32 repositories, with 0 Nested,
2 Pooled, 13 Scoped, 18 Other and 0 Unknown. Repeated and adapted
examples remain. A4 and A5 contain closely similar tutorials. D8
and D10 have distinct SHAs but the *same* before and after file
hashes. The Pooled observation therefore represents **one duplicated
patch**, not independent replications.

* In [that edit](https://github.com/sishui198/ETAP-AI-WORK-/commit/cff5df627382db2971f5435528ebc0c3e42257fc)
  the pooled HTTP p95 bound goes from 500 to 2,000 ms and the
  health-specific p95 from 200 to 500 ms. The custom health trend
  records response durations in both versions. The exercised
  endpoints also change. We cannot attribute the thresholds to
  any one cause.
* In [B2](https://github.com/mwimpelberg28/k6-playground/commit/1679d205bdb490e6ca6d043e373fd48425bc223d)
  the smoke test retains HTTP p95 below 2,000 ms and adds several
  mean group durations, including a homepage bound of 500 ms.
  A request-duration distribution does not enclose the time of an
  entire group or pool observations of the group-duration metric.
  We classify this as Scoped. In D6 a filtered limit *replaces*
  the aggregate one, so no broader test persists.
* The new test in D1 includes unfiltered limits for connecting and
  waiting. Its per-operation checks do not constitute k6 duration
  thresholds. The new profiles of D7 leave existing per-endpoint
  thresholds unchanged and add a pooled limit for distinct
  overload profiles.

This is a single-reviewer audit of **configuration**, including
example and learning repositories. It supports the existence of
individual timing obligations. It provides no direct evidence
for the frequency of renegotiating a deadline inside a persistent
end-to-end job limit. We do not treat the number of deadline
subsets as an estimate of use or weight them by the search results.

~~~bash
python scripts/scoped_gates.py
python scripts/scoped_gates.py --verify-source
~~~

The second command reads public sources without running the load
tests. It rechecks all 19 recorded file hashes and both pooled
comparisons against their first parents. These checks do not
automate the interpretation of the diffs.
