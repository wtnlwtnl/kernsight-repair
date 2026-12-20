# Keep useful answers when an entire rule cannot be confirmed

## A follow-up motivated by a negative result

The [unit waiver experiment](waivers.md) obtained no intermediate
level. We know its summaries, which of the two kinds of obligations
limited coverage, how often a known choice was supported and the
breakdown by failures of the all-stage nomination and confirmation.
This is a new procedure, designed in light of those results. Treat
the comparison as exploratory. We have not calculated the following
orderings or their success. No extra input from the assessment is
permitted in either phase of a decision.

Use the same **2,264** deployments and all nominal choices as in
the waiver study. Build the procedure on no more than eight stages
with the existing two- or three-candidate pilot. Keep the original
detector and ranking. All changes here use the dense matched timing
schedule. For supported preselected queries count each choice once.
Report unsupported returns and calls as well. Keep every early alarm
and absence in the denominators.

## First try the original pilot

If there is a proposal at the all-stage target, freeze exactly the
same assignment of edits to deadline choices. Reserve exactly the
same fresh rows and controls. Place the all-stage choice first.
Rank the other choices by two quantities from the **three pilot
requests** only.

1. Count votes separately for the recommended action's hits and every
   required valid miss. Use the smallest count over these obligations.
2. Compute the largest simultaneous numerical radius for which the
   three pilot requests still give at least two votes per obligation.
   Use the same basis-point grid and end at 2,000. Give choices
   without two votes a score of −1.

Process these pairs lexicographically from high to low. Treat exact
ties as an indivisible group. Require every earlier group and every
answer in the next group to pass at the nominal numbers. Stop at
the first failure, retaining only earlier groups. Check outputs of
every recommendation and independent edge guards. Only a complete
report can proceed to numerical radii on the confirmation rows. This
order may increase the number of choices reported. It must retain
every original complete answer and every original anchor.

## If there was no all-stage proposal

Use a **pilot-only** fallback. Apply the same pilot nomination to the
job alone. If that also gives no choice, abstain. Otherwise take just
its nominated action, on the same size-dependent schedule. Consider
only those stage selections where this action itself passes every
two-vote pilot check. Place the job-only selection first. Use the
same score order on the rest. The all-stage choice is necessarily
absent. A failed confirmation never initiates this fallback. Up to
73 decision executions including the pilot still suffice for three
ranked changes. Report calls any such new experiments would have
required.

## Controls

* Known in advance and the original all-or-nothing report with
  anchor fallback are frozen in the previous comparison. Separate
  gains in cases with a pilot fallback from those with the original
  scope. Count assessment support for **all returned choices together**
  as well as individual support. Do not equate a partial return with
  a complete one.
* As a simpler alternative, test the exact same choices in increasing
  integer mask order after the first choice. Break no ties with data.
* Drop the anchor priority but use the pilot order on all choices.
  This can lose an anchor as well as gain other answers. Do not use
  it in addition to the primary ordering in one deployment.
* Apply Holm's step-down procedure across the same frozen choices
  as a separate comparator. For each choice, take the largest
  one-sided binomial tail across its obligations (or one on a
  behavior veto). Stop at the first failure against 0.05 divided
  by the number of remaining choices. Use exact rational arithmetic.

All comparisons reuse historical measurements. Check prior figures
against the archived records. Explicitly test both the choice scores
and the new confirmation using independent integer comparisons. The
entire pilot ranking is frozen before confirmation. For any one
ordering, under the trial's IID conditions the first false claim is
fixed. Reaching it requires passing a particular false obligation
at the original 5% cutoff. This argument applies whether the scored
choices themselves are nested or not, since the **cumulative lists**
are. Ranking on fresh data, switching between these comparators after
seeing measurements or extrapolating across absent choices invalidates
the argument.

## Answers supported / without assessment support

| Series | Original | Ordered | Numeric | Score first | Holm | Known separately |
|---|---:|---:|---:|---:|---:|---:|
| Discovery | 1,288 / 15 | 1,442 / 19 | 1,401 / 17 | 1,504 / 20 | 1,458 / 10 | 1,634 / 22 |
| Repeat | 1,477 / 16 | 1,613 / 16 | 1,557 / 16 | 1,698 / 16 | 1,658 / 2 | 1,818 / 26 |
| One call | 1,261 / 10 | 1,395 / 10 | 1,337 / 10 | 1,450 / 10 | 1,394 / 8 | 1,538 / 22 |
| Sakila | 2,474 / 24 | 6,754 / 146 | 6,486 / 154 | 7,754 / 192 | 7,366 / 74 | 10,106 / 356 |
| DuckDB | 20 / 1 | 46 / 3 | 34 / 5 | 64 / 0 | 47 / 2 | 78 / 11 |
| Linked images | 525 / 8 | 568 / 8 | 567 / 8 | 568 / 8 | 566 / 8 | 588 / 10 |
| Separate images | 474 / 4 | 517 / 4 | 512 / 4 | 536 / 4 | 538 / 0 | 562 / 4 |

A single row of the Discovery series has eight choices. There are
336 rows. The first column includes the retained all-stage choice
on partial trials. The last treats each query as the only one the
owner registered. Read across a series only. Every ordered comparison
uses a single budget per deployment, evaluating all relevant columns
of one matched panel. The counts of assignments are not counts of
independent observations or of successful releases.

## What accounts for the change?

| Series | Supported gains on same nomination | Supported from fallback | Calls before → after | Reports with all offered answers supported / reports | Fully supported complete reports, ordered / Holm |
|---|---:|---:|---:|---:|---:|
| Discovery | 92 | 62 | 18,214 → 19,254 | 203 / 209 | 156 / 138 |
| Repeat | 88 | 48 | 19,912 → 20,692 | 222 / 226 | 179 / 161 |
| One call | 84 | 50 | 18,538 → 19,578 | 197 / 200 | 152 / 136 |
| Sakila | 63 | 4,217 | 24,529 → 51,881 | 472 / 491 | 37 / 26 |
| DuckDB | 12 | 14 | 1,965 → 3,161 | 10 / 13 | 2 / 1 |
| Linked images | 1 | 42 | 6,148 → 6,876 | 80 / 82 | 64 / 60 |
| Separate images | 7 | 36 | 6,210 → 6,730 | 73 / 74 | 58 / 55 |

Every primary ordered list retains all original reports and all
anchors. This follows from placing the anchor first, and from testing
a conjunction of exactly the same conditions for complete coverage.
Across Discovery, changing only the order to numeric would lose 49
and gain eight compared with Ordered, including the fallback cases.
The effect of the new order over numeric is modest in linked images.
The 526 additional job-first nominations in Sakila cost 27,352 more
executions and account for 4,217 of the 4,280 added supported answers.
First ask whether those job-only opportunities are worth testing.

The primary ordering does not maximize the number of answers.
Score-first gains 68 supported choices and loses six against Ordered
on Discovery. It loses six supported all-stage decisions. Holm gives
more supported individual answers there and fewer unsupported ones,
but fewer complete decisions. This is a trade-off between the
questions the maintainer wants answered. No user frequencies were
measured. The comparison also presumes that extracting different
schedules from a dense experiment preserves response values. The
[order experiments](grouping.md) show why real execution can differ.

## Use and verification

~~~sh
kernsight lab --ordered --protect returns --save runs/ordered.json
kernsight receipt runs/ordered.json --protect none
python scripts/ordering_study.py --out results/ordering --verify
~~~

The [algorithm](../kernsight/ordering.py) freezes the sequence before
seeing fresh observations. [The live runner](../kernsight/experiment.py)
records the nominated groups, fresh order and checks, and applies
vetoes before displaying the surviving sets. A partial report cannot
be extrapolated. A job-first result can have no all-stage statement.
Earlier sparse receipts retain their previous meaning.

[Archived decisions](../results/ordering) use the same signed action
masks as the waiver comparison. The scripts recompute all pilot
scores by checking the integer inequalities at the reported score
and the next grid point, recompute confirmation with an independent
reference, and compare against the [previous archive](../results/waivers).
