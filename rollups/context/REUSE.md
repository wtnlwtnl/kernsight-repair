# Can the decision survive a change of target workloads?

22 December 2026 UTC. Exploratory analysis after reading the results
for [time horizons](../SEGMENTATION.md), [summary decisions](GAIN.md),
[ordering](ORDER.md), [margin checks](MARGINS.md) and the
[repetitions](../replication/README.md). We already know the broad
marginal results and several examples, including #165244 and #165760.
We have not yet tabulated the reuse costs.

## Question and information

Fix the service member flags. Let D be the original whole-merge
increase flags and H_i the matching subset for PR i. A reader may later
care only about a subset S of D, for example the flags still supported
by two change point procedures. Use

    G(S) = |S ∩ (union of H_i)| − max_i |S ∩ H_i|.

Set G of the empty set to zero. At every stage the roster, summary
bounds and information in a detail are the same as in the main
[inspection experiment](GAIN.md). One detail reveals all the PR's
matches on D, even when the current question concerns fewer keys.
Use separate primary and secondary upper bounds and the same path
tie break. Assume no undercount. Keep the full table sealed except
for the rows opened, for scoring and for the retrospective minimum.
Never reuse an answer across changes to the parent, versions,
measurement rule or the member matches themselves.

## Two related but different decisions

1. A change of target actually observed in the study. On all 73
   complete panels take the service flags supported by both BinSeg and
   PELT at W after fitting the 24 pre-merge positions and five positions
   beginning with W. Switch to 20 positions with the same common
   support (including transitions to and from the empty set). Use the
   original two counts, never counts refitted on the subset. Check the
   binary decision G(S) > 0 in descending displayed total as in the
   original study. First solve on the five-position task. Upon switching,
   reuse every detail already open and its full contents. Report
   transitions, whether the sign would be wrong if simply carried over,
   whether the previous details suffice to **recompute** the verdict and
   how many more would be needed. Compare to solving each from scratch.
   Keep the two fits together within a rollup. The menus reflect
   retrospective fits. This replay does not require that member results
   were already visible after five observations or that a developer
   actually used those fits.
2. Unknown future choices. Find when we can recover G(S) for **every**
   subset of D without opening another detail. A correct yes/no answer
   for D alone can fall short. Test whether the yes/no, exact-count
   and union stops for D would be reusable. Compare a procedure below,
   all nonzero or unknown summaries, and the minimum set of details
   with hindsight. Use the main 73 and, separately, the later six
   complete panels. Count detail reads. Also report how many fixed-target
   decisions already suffice for all subsets. Do not charge an extra
   query for a detail previously read. The universal task is stronger
   than the two historical questions and could cost much more.

## Proposed check and order

For every completion, G(S) equals the fewest keys that must be removed
from S to make one member cover all attainable matches on the remainder.
Thus knowing the sign on **every** subset determines the exact amount
on every subset. The original binary test suffices whenever it proves
G(D) = 0. Otherwise, consider the completion with all pending rows empty.
Once this completion has positive gain, a proposed reusable stopping
condition is that **every allowable hit set of each unread row is a
subset of some opened row**. The opened row may differ by hit set.
Look for a counterexample among sets that contain at least one key
outside every opened row while respecting both category bounds.
Test this condition and the minimum below against direct enumeration.

Use descending displayed total to settle the binary question for D,
then, for a positive verdict, open eligible rows in decreasing capacity
to add unseen keys until the union is settled. Finally open rows that
can still contain a counterexample, by displayed total, until none
remains. Compare with starting directly with the union and with using
displayed total throughout. For the last order, once the sign is known
positive, skip only rows that can no longer give a counterexample.
Use the binary minimum when G(D) = 0. When positive, start with all
rows whose bounds permit a set that is contained in no true row, then
add one representative of each distinct inclusion-maximal true row not
yet represented. Report differences with the hindsight minima and
check on small cases by exploring all possible subsets of details and
all completions. The aim is to characterize the stronger decision,
without a claim of online optimality.

## Simplicity check added after the first replay

After seeing the staged count of 154 and the exact amount for D already
sufficing in 71 of the 73 complete panels, we fixed three cheaper-to-code
alternatives for comparison. All start by settling the binary question in
the same order, using the same counts and early stop at zero.

1. If positive, open every remaining nonzero or unknown summary.
2. If positive, finish the union in the same order as the staged policy.
   Then read all remaining rows with total capacity of at least two
   under the original category limits truncated to D. Empty rows and
   individual keys cannot affect G on any subset once the union is
   known.
3. As in 2, but also skip a row if **one** opened row contains the
   complete set of keys the row could individually match. Update this
   condition after every step in descending displayed total. This bound
   ignores how category caps constrain combinations within that set.

All three are sufficient. Compare costs, surplus over the sharp minimum
and where the exact test helps. Report a tie if there is one. This
comparison cannot establish how well any order would work on a
different workload distribution.

## Worked example and software

The [first note](https://github.com/wtnlwtnl/kernsight-repair/commit/60db8a5)
preceded this replay, the [simpler baselines](https://github.com/wtnlwtnl/kernsight-repair/commit/10d8191)
followed it. From the study root run

```sh
python -I -S triage.py context/reuse-example.json --goal amount
python -I -S src/reuse.py context/reuse-example.json
python -I -S src/reuse.py triage-example.json
```

The [small example](reuse-example.json) has targets a, b and c. Two
details have revealed {a,b} and {b,c}. The third permits at most two.
The first command knows that the gain is one on all three targets and
can stop. The second constructs a counterexample. If the investigator
later keeps just {a,c}, the answer is one with an empty last row and zero
if the last row matches {a,c}. It asks to read the third row. The third
command starts from two actual detail views for #165760.

The [adviser](../src/reuse.py) uses exactly [the ordinary input](../TRIAGE.md).
Give every read row **all** of its matches on the original target list,
even when you are currently interested in fewer. Follow `next` until
`stop`. The default `staged` order starts with the binary verdict.
Use `--policy total` to continue by total once a positive gain has
been established. Pass `--query FILE` to evaluate a JSON list of key
identifiers from the original target list. For the small example that
file might contain `["a","c"]`. The adviser only reports `query_gain`
once the evidence is reusable. A null `maximal_rows` on a final decision
means G is zero on every list, even though the matched keys may still
be unknown. The statement concerns potential **additional coverage**.
It need not identify which member to inspect or what code to modify.

The implementation assumes no silent undercount. A known breach causes
it to request every remaining row. To check a new metric, a fresh
comparison, or a rule that changes which members match, start again
with valid summaries. A change of workload alone must leave the
original comparisons and keys fixed.

## Why it works

For fixed complete data, put U equal to the attainable union on D.
For each S, G(S) is the minimum of |S ∩ (U − H_i)| over i. It is
nondecreasing as we add targets. Removing exactly those missed keys
for one minimizing i gives a zero-gain list. Conversely, if removing
R from S gives zero, some i covers every attainable key remaining, so
R contains all its missed keys in S. This proves the deletion identity
and explains why knowing the binary decision on every possible list is
as strong as knowing all amounts. This is removal of **targets** from
a question, separate from removing **code** from a build.

Start with all unread rows empty and let V be the observed union.
If G(D) is uncertain, obviously the evidence is insufficient. If
G(D) is known to be zero, monotonicity resolves every subset. In all
remaining states the all-empty completion has positive gain, hence
V is nonempty. Check every hit set X allowed in any unread row.

* If each X is contained in some observed row, adding any number of
  these sets changes neither the union nor the largest intersection
  with any S. A containing row may depend on X.
* If X is a subset of V but no opened row contains it, use S = X.
  Every key of S is already matched. No single observed row covers
  S. Adding X to the permitted row takes the gain from positive to
  zero.
* If X has a key k outside V, take any v in V and use S = {v,k}.
  The row may take {k} alone, since limits are upper bounds. This
  changes the gain from zero to one.

This reduces the test to a hitting-set question. Keep one copy of each
inclusion-maximal observed row. An escaping X must hit the complement
in D of **each** retained row. Pick one remaining row. Try each key
outside it and discard all rows missing that key. Recurse until every
row has been discarded. Cache by remaining rows, retaining a witness
for each undominated pair of primary and secondary sizes. Each chosen
key cannot help again on the same path. Testing a cap pair requires only
one witness weakly below both caps. Rows with identical contents need
only be tested once. The search can visit exponentially many subsets
of maximal rows, at most five distinct maximal nonempty rows in any
of the **complete** data tables. The number for a partially read table
may be larger. The procedure assumes no fixed bound on that size.

### Minimum number of details, given hindsight

If at least one observed row has matches, any reusable certificate
must exhibit U. Otherwise the preceding two-key counterexample
applies, even with zero observed gain. Every true inclusion-maximal
nonempty set must occur among the opened rows, since the row that
has it is either opened or contained in an opened one. And every
row whose bound permits a set escaping **all true rows** is mandatory.
Open those mandatory rows, then one member for each still unrepresented
distinct maximal set. This achieves the lower bound.

There is one other possibility. With no observed matches, all unread
rows could be empty. To exclude positive gain it must be impossible
for two different pending rows to take two different singleton keys.
After ignoring rows that can only be empty, either at most one remains
or every remaining row has the same single eligible key. Try leaving
each such group unopened. Only truly empty rows may be opened in this
case. Take the smaller valid cost. A simple order need not attain the
minimum. If the last of n rows can match {a,b} and all earlier ones
actually match only {a}, with all summaries permitting both, viewing
the last alone suffices. Following the given order can cost n reads.

## Results and checks

The [observed horizon change](../results/horizon_reuse.csv) retained
623 and 495 targets respectively. The sign changed in **one** of the
73 panels. In #164285, three keys grew to six, adding the documentation
build of `regex-automata-0.4.8`. #164059 covered all three early
targets and five of the later six. #162727 covered the additional
target. Reusing the two details exposed the new answer. Recomputing
with earlier details sufficed in all panels. The total was 47 reads
instead of 47 + 43. In the 42 panels with nonempty targets on both
fits, the counts were 44 and 44 + 43. No time of availability is
implied by this [replay](../results/horizon_reuse_summary.csv).

| Question or rule | Details opened, main | Main panels reusable | Details opened, later | Later panels reusable |
|---|---:|---:|---:|---:|
| Binary on D by displayed total | 85 | 57 | 3 | 6 |
| Exact G on D by capacity | 150 | 71 | 3 | 6 |
| Entire union on D by capacity | 180 | 71 | 7 | 6 |
| Read every nonzero or missing summary | 234 | 73 | 12 | 6 |
| Same, but first stop at a verified zero | 162 | 73 | 3 | 6 |
| Settle sign, then union if positive, read remaining capacity ≥2 | 158 | 73 | 3 | 6 |
| Also skip a row if one opened row contains every possible key | 154 | 73 | 3 | 6 |
| Open for the union first, then complete the reusable test | 185 | 73 | 7 | 6 |
| Continue by total after settling sign | 154 | 73 | 3 | 6 |
| Staged | 154 | 73 | 3 | 6 |
| Hindsight minimum | 154 | 73 | 3 | 6 |

[Individual paths](../results/reuse_panels.csv) · [Summary](../results/reuse_summary.csv).
The staged policy spent 85 reads on the binary verdict, another 65
finishing the union when positive, and four resolving remaining
counterexamples. The exact test did not beat the simpler containment
shortcut in this sample. The shortcut can be conservative. If the
opened rows are {a,b}, {a,c} and {b,c}, a fourth row limited to two
primary keys among the three adds no ambiguity despite the absence
of a single row containing all three.

The [scorer](../src/reuse_eval.py) computes certificates and replays the
policies. The [audit](../src/reuse_audit.py) enumerates all 53,504
subsets of potentially necessary detail rows across the original
panels and 76 in the later panels, excluding known empty rows.
For each set of opened rows it independently counts allowable subsets
outside their union of power sets by inclusion–exclusion. In each
intersection of rows, multiply the two sums of binomial coefficients
through the category limits. When no row has shown any match, check
all pairs of potential singleton matches. All policy certificates and
minimum costs agreed. [Audit results](../results/reuse_audit.csv)
include the number of ties at the minimum. The [tests](../tests/test_reuse.py)
compare against all possible completions, all target subsets and
all inspection subsets for 3,925 two-key, three-row tables with a
canonical representation of counts or a missing summary. They also
test explicit witnesses and larger generated families.
## Interactive check

Save [the offline page](../targets.html) locally. Switch from five to
20 positions in #164285 with two details still open. Then try
#163244 with four details open. The full-list gain is fixed at four.
Select the example subset (keys 25 and 339). The counts so far allow
both answers. Two more details resolve the question. All 79 panels
allow custom selections. The historical menus apply to the original 73.

The staged order seeks to settle every subset. It can differ from
the order used in the two fixed-horizon experiments. The page stores
that path and its examples, along with only the outcomes ultimately
needed on it. It derives the current bounds from the opened prefix,
independently of the recorded full-list answer. It does not try to hide
future steps from someone inspecting the HTML source.

Run `python -S src/targets.py` to build it. With Playwright and Chromium,
`python src/check_targets.py` compares 8,227 intervals across 236 prefixes
with the restricted Python solver. It blocks access to future results
during these queries and checks the two final menus against
`horizon_reuse.csv`. Offline navigation tests include English and
Chinese and five viewport widths from 320 to 1,280 pixels.
