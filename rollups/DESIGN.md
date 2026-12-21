# Implementation choices before scoring the cohort

2026-12-21 UTC. Supplements [the collection plan](PROTOCOL.md). At this point
the 351 merge titles and successful member lists are known. We have inspected
the aggregate bot status categories, whether a member table exists, how often
triage is requested (105 structured discussions), the size distribution and
some individual comments. Comparison downloads and a separate member-PR
audit have started. We have not computed the new matched-panel endpoints.
The previously described pilot is known. Keep the original main contrast.

## Inclusion and sensitivity

Use the first parent of the GitHub merge commit. Compare successfully merged
members from the rollup body with the bot's table. The table must point at
that parent. A SHA is insufficient. Seek benchmark reports both on each
rollup and in each member's own thread. For a duplicate table prefer the
earliest successful listing with a same-parent comparison link, then the
earliest successful listing. Check both SHA fields, PR identity, reported
contiguity and equality of the base statistic. Log each case of disagreement.
Record failed attempts separately. Use only versions with reported measurement
dates before the common cutoff. Rows of several metrics or architectures
never increase the event count. Inspect the server's current relevance rule
and distinguish its use from a historical bot comment.

For the original endpoint also exclude all pilot examples by identifier.
Summarize the last period separately (merges on or after 2026-11-21 UTC).
Treat it as a time slice, not a prospective independent replication.
Use 0.1%, 0.2% and 0.5% additional effect floors on both signals, within the
original complete panel, and repeat on the server's primary benchmarks.
Also collapse matched cells to benchmark names, keeping the exact match
requirement before aggregation. Report changes in denominators. Evaluate the
opposite sign on already selected cells, within-benchmark cells without a
bundle flag, and another architecture when present. All are diagnostics,
none are ground truth labels or estimates of causal precision.

## Missing comparisons

Retain a ternary result (yes, no, unknown) for every member and every
aggregate slowdown. Bound the **number of additional cells beyond the best
single member** over all completions. The minimum can be computed by letting
one member cover as much as permitted of the known union. To maximize it,
first cover all feasible cells, then minimize the maximum member load by a
capacitated assignment. Check the extremes against brute force on small
matrices. These unrestricted completions are deliberately pessimistic.
A second analysis over a narrower set of events with some measurements is
conditional on that selection. Untested code is never presumed harmless.

## Replay choices

* Follow successful roster order, descending changed lines, and a path prior.
  The last prioritizes changes to Rust files under compiler/, then library/,
  then everything else. Within tier, use decreasing total lines changed,
  then roster position. Metadata are recovered from the PR snapshot. Audit
  completeness and differences from unrolled diffs where possible. No
  training or text features from future discussions. The prior is specific
  to compiler performance. Uniform random permutation is analytically
  averaged, including first-hit cost. Plot coverage against queries, including
  budgets of 1, 2, 3 and 5, capped at the number of members.
* Compare stopping at the first nonempty match with checking one more
  member, finishing the current source tier, and checking all members.
  All may stop after matching all aggregate cells. If nothing matches,
  the first-hit procedure runs to exhaustion. Measure the cost and incremental
  evidence of continuing, not only the success rate conditional on returning.
  A complete scan can leave cells unexplained. Cost counts a revealed member
  comparison, with no claim that these queries take equal CPU time.
* Compare with hindsight best single and union. If an adaptive method is
  developed after looking at data, label it exploratory. Treat ties and
  near-zero gains as informative. Retain the opportunity to recommend a
  simpler policy. Do not equate duplicate flags with independent causes.

## Scope

The work evaluates detection signals and isolated builds on real changes.
Only actual measured removal or forward-fix evidence can support a specific
repair narrative. Seek a linked case and report what remains unverified.
Do not combine unrelated lab tasks into the Rust denominator.
