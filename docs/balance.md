# When must a genuine two-deadline decision lose its range?

## Motivation and fixed comparison

A particular [single switch](policy-controls.md) often tied the
full method. Yet [even the best switch](questions.md) would miss
some supported actions. We know the original counts, example
traces and widths. We have derived the calculation below after
these results. This is an exploratory explanation. No experiment
to date specifically tabulates the timing condition below. Fix
the audit before extracting those statistics.

A pair might be necessary whenever **either** of two deadlines
is protected. We ask instead about **both**. Let a crossing
mean two distinct stage limits i and j, each allowing a single
edit when protected alone, together forcing the pair. Include
these decisions even if some *other* stage can force the pair on
its own. A crossing defeats every single-stage switch. The
converse need not hold.

## Algebra

Use the same n requests on all versions with k votes per required
condition and $3k>2n$. The [structural theorem](structure.md)
says that two incomparable maximal single-edit sets must use
different edits. A crossing is equivalent to having two such
maxima. Given two maxima choose i and j from their opposing
differences. Each is covered by only one maximum, while no
maximum covers their union. Conversely the two singletons in
a crossing cannot extend to a common maximum. In particular
the two distinct single edits must each pass the job constraint
at least k times. They pass together on at least $2k-n$ rows.

Let $I,A,B,W$ be current, first single, second single and both
total times on one request. Let R be the sum of pre-release
references and $H=W+e+u$, where
$e=A+B-I-W$ and $u=|A-B|$. We use e as an algebraic residual.
Run order or ordinary noise can produce a residual even for
independent stages. Calling it a measured interaction would
require further evidence. The absolute difference u is a cost
of imbalance. Exactly $2\max(A,B)=I+H$. At the hard corner
of a range with half-width r let the saving be $g=0.2+r$
and the multiplier $c=1.5-r$. Simultaneous job hits imply

$$
 H<(1-2g)I,\qquad H\le 2cR-I.
$$

For valid rows these inequalities are also sufficient for both
singletons to meet the job constraints, independent of any local
limits. The smaller right side attains its maximum at
$I=cR/(1-g)$, so the following is necessary on at least
$2k-n$ confirmation rows in every confirmed crossing.

$$
 W+e+u < R\frac{c(1-2g)}{1-g}.
$$

If the two effects add exactly and restoring both returns to
reference on every matched request, the left side is at least R.
A crossing at nominal limits then needs $5R/3<I\le 2R$ and
$u<R/8$ on each simultaneous hit. At the best possible balance
the width must satisfy $0.1-2.6r+2r^2>0$ in $[0,0.2]$. The
smaller root is $(13-\sqrt{149})/20$, about 3.97 percentage
points. Thus even a five-point box is impossible under exact
restoration and additivity. At five points the right side
is $29R/30$. A sufficiently fast retained change or a negative
residual can make a wider decision possible.

## Planned audit of published-in-repository cases

1. Use the complete roster of [the switch test](questions.md),
   including the required-versions period rather than the selective
   period in the last physical panel. Recreate nominations and
   compare every deadline selection, issuance and held outcome to
   the original. Preserve all controls and exclusions as originally
   defined. Do not pool reused episodes for inferential tests.
2. Count every complete, supported complete, confirmed crossing,
   supported crossing and supported crossing covering 500 bp.
   For each crossing record support both at nominal and its own
   endpoint, along with the best switch's unavoidable losses.
   Check the equivalence to two incomparable maxima by enumerating
   every pair of stages. Record unsupported and single-maximum
   cases requiring multiple questions separately.
3. On every confirmed crossing count joint job hits at nominal,
   at the reported endpoint and, if covered, at 500 bp. Keep the
   direct and algebraic tests separate. Verify the row lower bound
   and the bound on H including the strict inequality. For each
   diagnostic report how many simultaneous hits would clear the
   necessary bound replacing W by R, e by zero or both. Also
   test these substitutions using the actual I. Keep u fixed.
   These calculations expose the conditions in the recorded
   times. They are not counterfactual re-executions.
4. Count rows on which both designated singles pass their
   own protected stage and both fail on the union, and how often
   the pair also passes. All corners and output vetoes are as
   in the original test. If several crossings are possible take
   the lexicographically first two indices in ascending order.
   For four conditions the intersection bound is $4k-3n$.
   Requiring a fifth, the pair's success, leaves $5k-4n$.
   Check both even when they give no guaranteed witness.
5. Repeat numerical diagnostics on later assessment inputs if
   the originally proposed rule is supported at that radius.
   There is no requirement of $3k>2n$ for this second step.
   The assignment of distinct single edits is already fixed, so
   the $2k-n$ intersection still applies at the majority threshold.

An independent experimental design will vary the contributions
to this bound in real executions. The prior archive can supply
examples and counterexamples but cannot establish why the
measured effects occurred.


## Archival results

A setting is a release or assigned period, often reusing changes
and inputs. "Two" counts a crossing as defined above. The table
includes all nominal confirmations and all later support, and
separately gives held crossings out of issued crossings at 500 bp
and at their own maximum. The Required period is the complete
table for just the necessary alternatives in S42. It is not
the selective period used for the 53 in the main comparison.

| Series | Settings | Issued | Supported | Two | Two held | At 500 bp | At endpoint |
|---|---:|---:|---:|---:|---:|---:|---:|
| Discovery | 336 | 159 | 156 | 5 | 5 | 2/2 | 5/5 |
| Repeat | 336 | 183 | 179 | 10 | 10 | 4/5 | 8/10 |
| One call | 336 | 155 | 152 | 1 | 1 | 0/0 | 1/1 |
| Flows | 288 | 20 | 19 | 0 | 0 | 0/0 | 0/0 |
| Chinook | 512 | 8 | 7 | 0 | 0 | 0/0 | 0/0 |
| Sakila | 960 | 39 | 37 | 0 | 0 | 0/0 | 0/0 |
| DuckDB | 56 | 2 | 2 | 0 | 0 | 0/0 | 0/0 |
| Polars | 455 | 0 | 0 | 0 | 0 | 0/0 | 0/0 |
| Linked images | 120 | 66 | 64 | 1 | 1 | 1/1 | 1/1 |
| Separate images | 120 | 59 | 58 | 3 | 3 | 3/3 | 3/3 |
| Required | 120 | 55 | 51 | 4 | 4 | 4/4 | 2/4 |
| Total settings | 3,639 | 746 | 725 | 24 | 24 | 14/15 | 20/24 |

Every one of the 24 required two stage choices and lost two
of eight masks even to the best single switch in hindsight.
Repeat 513 is the one additional supported multi-question
case. A single maximal region there makes either of two
deadlines sufficient to force the pair. No unsupported
multi-question case occurred in these eleven panels.
This is conditional on the same all-deadline nomination and
the same timings. The actual Switch comparator also had gains
from differences in its pilot choices. These counts do not
justify a blanket recommendation to replace it.

### Counting the shared rows

"Both jobs" counts simultaneous single-edit job hits with the
harder saving and cap. "Four" also requires each to hit its
individual target and miss the joint target on the easier
corner, as specified above. "Five" adds success of both edits
together on the hard joint target. A held decision is included
only at widths where it passed its own separate majority
check. In particular a policy can pass 500 and fail at its
larger endpoint. Every panel here contained some simultaneous
five-condition witnesses, although the requirement is only for
separate evidence.

| Range | Panel | Rules | Rows | Both jobs | Four | Five | Both jobs with W below R | Both jobs with e below 0 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Nominal | Confirm | 24 | 312 | 266 | 256 | 247 | 266 | 154 |
| Nominal | Held | 24 | 1,520 | 1,287 | 1,263 | 1,229 | 1,283 | 735 |
| 500 bp | Confirm | 15 | 195 | 167 | 163 | 160 | 167 | 95 |
| 500 bp | Held | 14 | 1,320 | 1,083 | 1,070 | 1,040 | 1,079 | 633 |
| Endpoint | Confirm | 24 | 312 | 227 | 217 | 211 | 227 | 143 |
| Endpoint | Held | 20 | 1,080 | 785 | 763 | 733 | 784 | 510 |

### Substituting one term at a time

Start only with the simultaneous hits counted above. Each cell
gives the number still satisfying both inequalities at fixed I
and the number satisfying just the necessary bound allowing
any I. Keep the measured imbalance u. These are algebraic
substitutions on the original witnesses. A changed release
might have other witnesses and different imbalance.

| Range | Panel | Original | W set to R | e set to zero | Both substitutions |
|---|---|---:|---:|---:|---:|
| Nominal | Confirm | 266 | 21 / 154 | 257 / 266 | 12 / 151 |
| Nominal | Held | 1,287 | 131 / 811 | 1,245 / 1,281 | 49 / 789 |
| 500 bp | Confirm | 167 | 4 / 30 | 160 / 167 | 0 / 0 |
| 500 bp | Held | 1,083 | 47 / 175 | 1,030 / 1,070 | 0 / 0 |
| Endpoint | Confirm | 227 | 8 / 50 | 190 / 225 | 0 / 28 |
| Endpoint | Held | 785 | 24 / 108 | 711 / 773 | 0 / 50 |

At five points every one of the 15 confirmations needs at least
seven joint job rows (10 of 13 on each single). Setting W to R
leaves fewer than seven original witnesses for each policy even
with free I. Setting e to zero leaves at least seven per policy
even at measured I. These observations motivated a [controlled
demand experiment](balance-sql.md). They do not identify a
particular optimization as the cause.

## Sharpness and the simultaneous witnesses

For $R=10,000$ let baseline stage times be (2,000, 2,000, 6,000)
and install (6,604, 6,604, 6,000). An edit restores only its own
coordinate. Each single leaves 14,604, meeting the hard cap
at 396 bp with equality and the saving condition strictly.
The unedited stage fails even at the easy corner. Restoring
both hits all the limits. A single serves the corresponding
stage alone and either suffices when neither is protected.
Repeat the row on 13 requests. At 397 bp the cap fails.
This attains the grid boundary with no interaction and no
faster pair.

The row intersection bound $2k-n$ can also be attained.
Take seven balanced rows as above. On three others use
excesses 6,500 and 2,708 instead of 4,604 twice, then swap
for the last three. The sum is unchanged, but only the
larger excess can be restored alone to meet both job criteria.
All deadline choices retain evidence at 10 of 13. Only seven
rows support both job hits. For a general count of m conditions
the common intersection lower bound is $\max(0,mk-(m-1)n)$,
since the complements total at most $m(n-k)$. The
[executable examples](../tests/test_balance.py) also attain
the four- and five-condition bounds at k = 10 through 13
under unrestricted interaction.

## Recheck

~~~sh
python -m pytest tests/test_balance.py
python scripts/balance_study.py --root results --out results/balance --verify
~~~

See [exact numerical tests](../kernsight/balance.py), the
[complete roster](../results/balance/cases.jsonl.gz) and
[summary](../results/balance/study.json). Every prior case
and all clauses at nominal limits are checked against the
[archived switch analysis](../results/questions/).
For an independent check starting at the 24 chosen mappings,
run `python -I -S scripts/crossing_check.py --csv tickets.csv`
from the checkout or extracted [standalone pack](../paper/recount.zip).
The [matched data](../results/balance/crossings.jsonl.gz)
include the stage durations and validity of the four required
variants. The second reader recomputes exact signed slack for
each stage, checks every corner and every one-gate alternative,
and reports the largest width still supported on new inputs.

