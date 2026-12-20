# What if the request identifiers are gone?

The ordinary paired decision in [the paper](../paper/main.pdf) needs
the same input on the installation and its alternatives. Some archives
preserve all the values and lose the association. The following check
answers a sensitivity question. Would the report still be justified under
**every** possible pairing of the fresh measurements?

## Try an archived decision

Use the [local example](../examples/lab). Run without truncation and
keep the JSON. The audit does not rerun the workload.

~~~sh
kernsight lab --save runs/full-receipt.json
kernsight receipt runs/full-receipt.json --protect returns --pairing --explain
~~~

A trial with no nominee has no comparison to audit. An unconfirmed
nominee gives no new authority to recommend an edit. The audit requires
a full schedule. Skips that are sound for a particular matched
comparison need not preserve this information. The supplied example
receipt uses early stopping, so make a fresh dense receipt as above.

The top-level advice and scope are conservative. The pairing field
also records the earlier level, earlier advice and, if any support
was lost, the first lost level and a witness. Index 0 in that vector
corresponds to the first **confirmation** row of the named alternative.
Its value is the zero-based control row assigned to it. Keep other
edits and all pilot rows unchanged. A failed miss is evidence against
claiming minimality. It does not by itself certify the smaller edit.

Python callers can supply a vector of nonempty string labels as
the groups argument of [pairing.receipt](../kernsight/pairing.py).
Each confirmation row can be matched only within its group. Use
these labels only when the metadata really do survive. Identical
labels recover the all-pairings analysis and all distinct labels
preserve the known matches. The receipt is verified first. An
unpaired archive with no such receipt can use Panel or bounds
directly, subject to the restrictions below.

## Identification on a finite panel

Fix the alarm, limits, ranked edits, pilot, action map, stages and
one panel of n fresh rows. Match **whole** time vectors of each
alternative to the n controls by a bijection. Do not permute stages
separately. Invalid outputs follow the edited observation even when
it moves. They contribute neither a hit nor a valid miss. A failure
of an output gate still vetoes an action regardless of timing.
Controls must always be valid.

For one edit and deadline subset, at a signed numerical shift r,
put

* c = (8000 − r) times the control total,
* u = 10000 times the alternative total, if the output is valid and
  all applicable absolute ceilings hold at r. Otherwise set u to
  the maximum c.

A hit is exactly u < c. Equality at the relative threshold fails.
The absolute ceilings are inclusive. The hard corner for hits uses
positive r, while the easy corner for proving misses uses its negative.

This is a finite threshold-matching instance of an established
[fixed-marginal distribution bounds problem](https://doi.org/10.1137/1126086).
We use its elementary counting form with explicit assignments. Sort
both lists nondecreasingly. Let b(j) count u values **strictly** below
c(j), with both indices starting at 1. Over all bijections the exact
minimum L and maximum U counts of hits are

~~~text
L = max(0, max_j [ b(j) - j + 1 ])
U = min(n, min_j [ b(j) + n - j ])
~~~

For any j, at most j−1 of those b(j) short observations can avoid a
hit by matching to a smaller control. And at most b(j) hits can come
from the first j controls. For sharpness, rotate the sorted list of
controls, assigning the i-th smallest requirement to control i−L
with indices wrapping to 1 through n. For every j through n−L,
b(j) ≤ j+L−1. Thus requirement j+L fails at j, giving at most L hits.
For the rotation by U, b(n−U+i) ≥ i for every i through U, giving
at least U hits. Both inequalities are attained, including ties.
The minimum number of valid misses is **v−U**, where v is the number
of valid alternative outputs. Add the per-group bounds for disjoint
strata. One condition needs O(n log n) time and O(n) auxiliary space.

## From comparisons to a complete decision

Every-pairing support for a conjunction is a conjunction of
every-pairing conditions. Different conditions may have different
worst witnesses. There is no corresponding inference that each
favorable witness can be realized simultaneously. Nor does failure
at one pairing establish failure at the actual pairing.

Apply the [same deadline boundary argument](deadlines.md) to every
pairing separately. For the default action check the full protected
set. For a labelled singleton check its largest covered set. For
each proper subset of a proposed pair check a valid miss at every
minimal mask outside all labelled regions. These are the minimal
sets meeting each complement of a label. Generate them without
scanning all deadline masks. A minimal set requires a private label
for every included deadline. With p labels on d stages this leaves
at most the sum of binomial(d,i) over 0 ≤ i ≤ p, though that can
still be large. The implementation recursively branches on the
first selected member of an unhit complement. It prunes any selection
that loses a private label. At p = 0 it tests the empty set. Test
the anchor separately, then locate the largest simultaneous radius
by binary search, since harder conditions cannot help any matching.

If the data were genuinely matched, with a fixed pilot and valid
independent fresh units under the paper's assumptions, the result can
only shrink the matched report. Any error on the smaller nested report
would also be an error on the matched report. This is a deterministic
implication, not a new sampling guarantee for arbitrary time series.
On inherently unmatched measurements it is just a statement about
the finite multisets. It cannot supply missing inputs, output tests,
observations, independence or representativeness. If pilot pairing
is also uncertain, this analysis conditions on the original proposal.

Two frozen maps can also be compared after some stages are removed.
[agreement.disagreement](../kernsight/agreement.py) tests at most
(p+1)(q+1) masks for maps with p and q labels. Treat the default
as a final cover of all stages. Intersect each cover on the left
with each cover on the right, lifting the retained stages into the
original order. If the actions differ anywhere, enlarge that input
to the intersection of the two covers that decided it. Earlier
covers rejected the original input, hence also its superset. The
same two actions must disagree at the intersection. This compares
recommendations, not their validity. Both maps must be checked on
their respective workloads.

## Erasing real matches

This is a retrospective audit specified [before rematching](benchmark-transfer.md).
The discovery, repeat and one-call runs share functions and changes.
We keep all 336 changes in each, including nonreturns. Pilot, monitor,
guards and the two disjoint panels are exactly as in the original
study. For each entry below the condition must pass both confirmation
and assessment. Job denotes the action assigned by the frozen map when
no individual deadline is protected. Complete requires every mask, and
varying is the nonconstant subset of Complete. The two numbers show
matched support followed by support for every pairing.

|Run|All deadlines|Job|Complete|Varying|Complete at 500 bp|
|---|---:|---:|---:|---:|---:|
|Discovery|187 → 167|213 → 185|156 → 123|41 → 25|137 → 107|
|Repeat|210 → 194|241 → 208|179 → 147|50 → 32|161 → 133|
|One call|184 → 159|198 → 165|152 → 119|48 → 31|134 → 105|

For discovery, 15 complete decisions failed only confirmation under
rematching, 3 only assessment and 15 both. A further 27 retained initial
support with a narrower joint radius. The other runs lost 32 and 33
complete decisions and narrowed 29 and 21. Varying rules were especially
sensitive in all three. These differences measure loss of information.
They do not mean 98 repairs were wrong.

[Raw decisions](../results/pairing/decisions.jsonl.gz) include witnesses
at the first lost level in each phase. The [independent oracle](../scripts/pairing_reference.py)
forms an explicit binary matrix with integer products and uses SciPy's
linear assignment solver in both directions. It verifies the permutations
and both bounds on all 47,947 condition evaluations across the three
runs. This count includes separate phases and different reports of the
same comparison. The study also enumerates every mask at the initial
threshold. See the [published timing transfer](benchmark-transfer.md)
for an example without observed pairs.

~~~sh
python scripts/pairing_study.py --out results/pairing --verify
python -m pytest tests/test_pairing.py tests/test_experiment.py
~~~

