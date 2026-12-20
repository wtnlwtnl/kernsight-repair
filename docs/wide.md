# How many deadlines can force a larger repair?

This extension follows the proof for [a pair](structure.md) and the
[policy experiments](policy-controls.md). Discovery, Sakila and the
earlier experiments have been analyzed. The native image experiment is
running. We have its preflight and progress counts but have not read
decision or assessment outcomes. The extension below fixes a replay
and validation plan. The primary method, its 80-execution cap and all
existing analyses remain as specified.

## A local size bound

Fix a set of edits S and a choice J of local deadlines that requires
all of S. For each nonempty proper subset T of S we have m valid
misses at J. For **each** deadline i in J, suppose that after dropping
i we can exhibit an alternative T strictly inside S, with h hits.
For each T use the same n matched rows at every choice. Require
h + m > n. Use the hard numerical corner for success, the easy
corner for failure. The job requirements apply at every choice.
An invalid result is neither a hit nor a valid miss.

Assign i to one such T. Write t for the number of valid misses by T
on J. At least h + t − n of these rows hit on J without i. This
is a set of pivotal rows for i. For fixed T, these sets are disjoint.
A row hitting after dropping i and separately after dropping j hits
at their union J, even at the hard corner. It cannot be an easy miss
on J. If z deadlines are assigned to T, then

    z (h + t − n) ≤ t
    z ≤ floor(m / (h + m − n))

since t ≥ m and the ratio decreases weakly with t. Sum the bound over
possible alternatives T. In particular a forced full reversal of s
edits has an explanation using at most

    (2^s − 2) floor(m / (h + m − n))

deadlines if there is a complete verified rule over subsets of S.
Minimize J by removing still redundant deadlines. Each deletion
from a minimal J must yield a verified smaller action by completeness
and the opposite vote requirements. One can replace the factor by the
number of distinct proper actions actually serving these deletions
and allow different n, h and m per action by summing their bounds.

No probabilistic assumption enters this conclusion. It applies to
an individual measured table. For h = m = 10 and n = 13 the factor
per action is one. For h = m = 2 and n = 3 it is two. For
h = m = 11 and n = 20 it is five. Failing to verify necessity
after removing a deadline does not exhibit a smaller alternative.
For example, with n = 13 let A miss a different deadline on each
of 10 requests, hit everything on the other three, B always miss,
and AB always hit. All ten deadlines are needed for ten A misses.
Dropping one yields four A hits, not ten. A complete policy is
impossible.

### Tightness

Let b be the integer factor above. Give every nonempty proper edit
subset T its own group of b distinct deadlines. Have S always hit.
For each T use m rows, on each of which T violates exactly one
deadline of its group. Give every deadline of that group at least
h + m − n such rows, distributing the remainder arbitrarily. T hits
every deadline on the remaining n − m rows. If all of its group are
protected, T has m misses. If at least one is dropped it has h hits.
Choosing an inclusion-minimal action with h hits at every choice
therefore passes all conditions. The full S is forced exactly when
every deadline is protected. With at least two edits these times
are realizable. Use limits 150, installed time 300 per stage,
late time 180 and timely time 20. Even a row with a late stage
passes the total goal. No invalid outputs are needed.

## A test without enumerating deadline choices

Order labels (M,A) by priority. Serve a request for deadlines J with
the first A whose M contains J. Every label must serve at least one
choice. End with the all-deadlines label for S. To check one label
it is necessary and sufficient that A hit at M, and that each
nonempty proper subset T miss throughout the part of the subsets
of M **outside earlier labels**. For T keep its easy-hit deadline
mask on each valid job hit. On invalid outputs keep the entire M,
and on valid job misses keep nothing. Intersect each kept mask with
M. An intersection of n − m + 1 such masks outside every earlier
label identifies a required choice with too few misses. Conversely
every miss shortfall supplies that intersection. This is the original
paired check with a different restriction per label. The rule can
have incomparable alternatives of several sizes. It can still cost
exponentially many variants in the size of the patch. Checking
intersections is exponential in sample size in the worst case.
The pilot and labels must be frozen before confirmation.

## Validation and transfer plan

* Enumerate single-action multisets of row outcomes with up to three
  stages and five requests, including invalid and valid job misses.
  Check the size bound at all relevant vote cutoffs. Construct
  equality examples for one, two and three edits where applicable,
  including unequal cutoffs. Compare the priority test to direct
  evaluation on every deadline set on small tables.
* Reanalyze Discovery including its 56 all-reversed trials, Sakila
  including the extra demand shift, and both native image designs
  under exact agreement. Their archives include all eight joint
  bindings of the first three ranked edits on pilot, confirmation
  and assessment inputs. Original and One-call repetitions lack
  measured triples. Do not fill missing calls with zeros, versions
  from other experiments or deterministic sums.
* Use the same alarm, ordering, guards and new requests as in the
  original analysis. Read three requests on all eight configurations
  and nominate by increasing size, then rank. Require valid outputs
  throughout, two pilot hits and two separate valid misses per
  proper subset. A smaller single edit or pair chosen at the anchor
  keeps exactly the original rule, row schedule and vote thresholds.
* For a triple S, take every proper action with three valid pilot
  outputs. Form all intersections of the deadline masks of two job
  hits. Process actions by size. Within each size retain maximal
  masks across the actions, breaking ties by rank. Skip labels
  covered by earlier labels. End with S. Confirm the complete rule
  once and separately report anchor-only decisions. A failed
  secondary action can remove the full report but cannot rescue
  the anchor.
* With 24 pilot executions, at most seven complete eight-variant
  confirmation blocks fit the original budget. Maximizing power
  at 0.8 for a single condition at size 0.05 as before gives five
  unanimously passing requests. For comparison also use 10/13,
  costing up to 128 executions in all. For Discovery use the same
  [historical schedule](grades.md), taking the first five of those
  thirteen when necessary. Other tables use the next requests in
  order. Keep independent assessments and their original majority
  requirement. Compare anchor, complete and constant-action
  answers at the nominal targets. Verify the paired decisions
  against the original implementation where applicable.
* Count extra triple nominations, reports, support and incremental
  executions over the original dense policy. Count the smallest
  and largest minimal forcing sets of each complete triple rule.
  Include failure to achieve support. These are alternative replays
  on overlapping data, not fresh trials or a way to pick the
  strongest looking analysis.


## Checks and results

The [finite check](../scripts/pivotal_study.py) covers all multisets
of 1 through 5 paired mask observations on 1 through 3 deadlines
(761,485 tables). A row stores the hard hit mask and easy nonmiss
mask, either of which can allow no choice. These 36 possibilities
at three deadlines include invalid outputs. For every h and m with
h + m > n, among tables showing m misses we computed the largest
number of distinct single deletions with h hits. This gave 6,844,239
eligible table and cutoff pairs. In every stratum the maximum equaled
the smaller of the width and the predicted integer bound. There
are 27 positive-duration constructions with one, two or three edits,
including both orders of unequal cutoffs. These are proof checks,
never additional measured software releases.

The empirical study uses the joint tables in [Discovery](mixed.md)
and [Sakila](access-paths.md). The first three ranked edits are
examined. In Sakila one of the four switches is consequently
excluded. All existing single and pair proposals and their
confirmations agree between the specialized and general tests.
Counts below are the **increments** due to triples, over all listed
changes. Each cell under a decision type gives the number reported
and, after the slash, the number also supported on fresh requests.
Extra cost counts pilot and confirmation executions beyond the
original dense rule, including jobs where no triple is proposed.

|Changes|Cap|Proposals|Anchor|All choices|Constant|Extra cost|
|---|---:|---:|---:|---:|---:|---:|
|Discovery mixed, 336|80|4|0/0|0/0|0/0|994|
|Discovery mixed, 336|128|4|0/0|0/0|0/0|1,250|
|Discovery all reversed, 56|80|33|8/8|2/1|2/1|1,452|
|Discovery all reversed, 56|128|33|18/18|9/8|4/4|3,564|
|Sakila, 960|80|25|2/1|1/0|0/0|3,583|
|Sakila, 960|128|25|2/1|1/0|0/0|5,183|

The wider search showed no additional supported complete rule on
the mixed releases or Sakila. It cost another 72 calls in Discovery
with unobserved extra work and 165 with shifted demand in Sakila.
No triple was proposed on either, the other improvements or
unchanged controls. With three reversed changes and the 128 cap,
four of the nine reported complete rules always used the triple.
Four needed a single protected stage to force the triple. In one
case two stages were needed together, and this case failed to
receive support. The sole Sakila triple report also required two
deadlines together and lost support. A sharp upper bound does
not imply observed explanations are long. Discovery mixes are
constructed and share operations. No inference treats them as
independent samples from change histories.

Run the offline checks from the repository root.

~~~bash
python scripts/pivotal_study.py --out results/wide --verify
for table in discovery paths
do
    python scripts/wide_study.py --source "$table" --out results/wide --verify
done
~~~

### Transfer on native image pipelines

On the [exact image study](imaging.md), no triple was proposed
for any mixed release. Expanding the pilot added 336 calls to the
120 linked mixed changes and 330 to the separate ones. With all
three optimizations reversed, nine linked and eight separate jobs
proposed triples out of 20 each. These are increases over the zero
supported decisions for the original procedure in those groups.

|All reversed|Cap|Anchor|All choices|Constant|Extra calls|
|---|---:|---:|---:|---:|---:|
|Linked|80|4/4|3/3|1/1|417|
|Linked|128|6/6|5/5|1/1|993|
|Separate|80|6/6|5/5|2/2|377|
|Separate|128|7/7|6/6|2/2|889|

Among the nonconstant rules, one stage sufficed to force all
three edits in every case. The all-forward and unchanged groups
gave no proposals. Strict output checks apply throughout.

~~~bash
python scripts/wide_study.py --source imaging --out results/wide --verify
~~~
