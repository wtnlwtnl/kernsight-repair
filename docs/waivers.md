# When should the owner decide which deadlines to keep?

## Question and chronology

A team might settle all its requirements before any measurement. For
such a user, a separate experiment for just that choice is a strong
alternative to covering every choice at once. We also ask if a team
can safely relax just a few deadlines when the complete report is
unavailable. This is an exploratory comparison on stored measurements.
We know the earlier [full results](deadlines.md), [one-switch
comparison](questions.md), whole-job comparisons and original anchor
counts. We have not run the new analysis over masks. Keep the original
series, ranks, thresholds and data partitions.

## Additional intermediate levels

After passing the all-stage target, require a correct answer whenever
at most one stage deadline is waived, then at most two, and so on up
through all stages. At this point test the original numerical radii.
The first failed level ends the sequence. All use the **same frozen
mapping**, output vetoes and matched requests as the original rule.
Report the largest number of waivers allowed. No new timing observation
is requested in a dense schedule. A sparse schedule chosen without
these levels may already have discarded evidence and is outside this
comparison. Do not apply the new guarantee to arbitrary retrospective
reorderings or queries beyond the reported level.

A weight for each waived deadline can also be fixed in advance. Use
positive integers and report a budget. The data comparison uses unit
weights. At any fixed budget the admissible protected sets are upward
closed. Consequently

* the hardest set for the default action is still the all-stage set,
* a maximal label needs a valid hit test only if its own set fits,
  since every other set it serves costs at least as much to reach,
* a missing miss witness for a proper subset exists within budget
  iff an uncovered intersection of n−k+1 non-miss masks fits. Any
  witness is contained in one of these intersections, which can only
  reduce the waiver cost. Invalid subset rows cannot show a miss.

Find the least expensive violation across these three checks. One
less than its cost gives the largest safe budget, with −1 denoting
an unsupported anchor. If there is no violation the answer is the sum
of all weights. Nesting preserves the original first-false-level
bound. Within one trial under the stated sampling conditions, a
spurious timing claim at any reported choice or radius has probability
at most 5%. Costs concern relaxing obligations, not the price of edits.
A lack of votes is not proof the proposal would fail.

## Comparison fixed before computation

For each deployment and each possible set of protected stages, compare
the following access to the specification. Keep the job conditions
fixed. Never compare different users' requests as independent trials.

1. **Known in advance.** Assume the owner commits to just this set
   before the pilot. In the existing three-candidate family, choose
   the first pilot-eligible singleton or pair for this set, including
   alternatives outside the all-stage proposal. Require all three
   outputs correct, two hits and two valid misses per nonempty proper
   subset. Confirm separately with the original 26/18 or 13/10
   number of rows/votes for a singleton or a pair. Require valid
   recommended outputs and independent checks. Do this even with no
   all-stage proposal. This gives the performance of one prespecified
   query at a time. These separate answers cannot be pooled as a single
   5% simultaneous report. No new measurement or prescience about
   timings is assumed.
2. **Original.** At the nominal numbers use the all-stage result for
   the anchor. For any other choice require the complete rule.
3. **In stages.** Use the new waiver budget, with unit costs, at the
   same nominal numbers. A complete report must be identical to (2),
   down to every answer, and the anchor identical too. Compare the
   compressed computation against direct testing of every mask.

Use the three standard historical profiles (336 each), the standard
960 Sakila changes, the 56 DuckDB changes and the two dense mixed
native image modes. Use first alarms, ranks, plan information and
all groups as in [the rule audit](structure.md). Do not add the live
image periods with missing alternative timings. A missing or early
alarm gets no credit. Preserve pilot, confirmation and assessment
separation, edge vetoes and strict-majority held checks. Archive the
per-deployment choices and assessment decisions including abstentions.
Compare all choices with equal weight within each series, separately
stratifying by the number of waived deadlines. Report answers with
and without individual assessment support, changes of action and the
paired cost and benefit in supported answers. For (3) also count
partial reports supported **simultaneously** at their stated waiver
budget. Check (2) against archived full results. Do not estimate how
often users need specific deadlines from these frequencies.

## Results

The following table lists individual deadline choices with assessment
support / without it, among answers returned. The same deployment
occurs 8 times in a three-stage series and 64 in Sakila. The last two
columns count supported only by the rule and only by the separately
specified query, respectively. Assessment requires a strict majority
for each witness, along with the output checks. A contradiction is
not necessary for absence of assessment support.

| Series | Choices | Known in advance | Rule with anchor fallback | Rule alone | Known alone |
|---|---:|---:|---:|---:|---:|
| Discovery | 2,688 | 1,634 / 22 | 1,288 / 15 | 2 | 348 |
| Repeat | 2,688 | 1,818 / 26 | 1,477 / 16 | 2 | 343 |
| One call | 2,688 | 1,538 / 22 | 1,261 / 10 | 0 | 277 |
| Sakila | 61,440 | 10,106 / 356 | 2,474 / 24 | 0 | 7,632 |
| DuckDB | 448 | 78 / 11 | 20 / 1 | 0 | 58 |
| Linked photos | 960 | 588 / 10 | 525 / 8 | 0 | 63 |
| Separate photos | 960 | 562 / 4 | 474 / 4 | 0 | 88 |

The conditional procedure paid for reuse in coverage. When both gave
an answer they always named the same action. A single query can have
more confirmation inputs when it directly nominates a singleton.
The additional price of demanding the all-stage decision was large
in Sakila. Among 10,106 supported answers with the requirements
settled in advance, 5,502 came from trials without an all-stage pilot
proposal. Another 2,044 were lost where it failed confirmation or
behavior checks. Choose the requirements in advance when possible.

**No partial gains.** The idea of simply requiring coverage of fewer
waivers failed here. Across 2,264 trials, 109 had an anchor without
a complete report. All 109 failed at the very first layer. Removing
one deadline could already require a different decision. Among these
109 cheapest witnesses 62 concerned a failure to rule out a smaller
repair and 47 concerned its sufficiency. A unit-cost policy would
therefore add nothing. The weighted method and an example where it
helps are provided for analysis, with no claim of a gain on these
deployments.

Code and evidence are in [waivers.py](../kernsight/waivers.py),
[unit tests](../tests/test_waivers.py) and [results](../results/waivers).
Each archived answer encodes abstention as zero and otherwise a bit
mask of edits, positive for assessment support, negative for absence
of support. The original report returns the staged answer if the whole
rule was confirmed or all stages were requested, and zero otherwise.

~~~sh
python scripts/waiver_study.py --out results/waivers --verify
~~~
