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
