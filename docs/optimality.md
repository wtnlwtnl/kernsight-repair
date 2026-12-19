# What would another verifier have to measure?

This note follows [the target-range study](ranges.md). It formalizes two
questions about one fixed nominee, one ordered family of requirements
and a fixed confirmation horizon. It was developed after the initial
timing replays. It introduces no new settings for any live experiment.

## Model

Request i returns one score per condition j. A score from −1 through L
is the last level supported. The first column is the nominee's ability
to meet the hardest requirement. The remaining columns are valid misses
by its nonempty proper subsets at the easiest requirement. Attach an
extra Boolean veto flag to the nominee cell. A mismatch forces its
score to −1. A non-matching subset also has score −1 and cannot prove
a timing miss. The timing claim at level l needs, for **each** column,
a probability strictly greater than one half of a score at least l.
The returned level is −1 for abstention. The same nominee must pass
the specified output checks. Additional checks can only withdraw an
otherwise positive decision.

Treat the scores as the only statistical observations. Allow any joint
law on a row and independent, identically distributed rows. There is
no assumption that adjusting a different part of the program can only
improve time. In the acquisition argument allow any completion of
unobserved scores, without even a stochastic assumption. This is a
black-box model. Information about a particular program, equivalent
configurations, restricted score combinations, raw latencies or an
infeasible target could enable further savings.

## 1. A largest distribution-free claim in a specified class

Let k be the smallest integer with one-sided fair binomial tail at
most 0.05 in n draws. Allow n+1 if even n successes are insufficient.
Consider deterministic rules satisfying four properties.

* They use the same n matched requests, respect the mandatory veto and
  do not distinguish permutations of the request rows.
* With all outputs valid, **increasing any individual supporting score
  cannot decrease the reported level**. Interpret the same condition on
  score matrices with no nominee veto. A subset's lack of support,
  including an invalid result, has the same representation −1.
* They report a single inner range on the fixed nested path.
* Uniformly over the row laws above, the chance of including even one
  false level is at most 0.05.

Conditional on the already selected nominee, the rule reporting the
minimum of the column kth largest scores, subject to veto, is pointwise
largest in this class. Its error control follows from the first false
level argument in [the main protocol](ranges.md).

**Converse.** Suppose a rule includes level l on a matrix without
a veto but some column has only x < k scores at least l. Raise all
the scores in all other columns to L. In this column raise the x
supporting scores to L and all others to l−1. The rule must still
include l. By permutation invariance and monotonicity it must do so
on every such matrix with at least x high entries. Now draw rows
independently, with a fair coin in this one column selecting L or l−1
and all other scores at L. All outputs agree. At level l one required
probability is exactly one half. The chance of overstating is at least
the fair binomial tail at x, strictly above 0.05 by minimality of k.
This is impossible. The proof requires only invariance to a **common**
row permutation, so the rule could have used within-request associations.

This conclusion is about attainable claims from the given score array.
A procedure allowed to randomize, change n, test a different question,
use a structured response model, or relax the monotonicity condition is
outside this comparison. The dominance statement stops **before** the
external behavior panel. It says nothing about whether a candidate
should be deployed.

## 2. Fewest cell observations for this exact answer

Each request may be used once. The next arm set is fixed before
observing anything from that request. The control is required in any
nonempty block. A cell gives a score, and the first column also gives
the veto flag. A verifier must return the same level as the full matrix
for every completion, including the veto. Charge one execution per arm
and one control per used block. Work from the first request to the last
in the same fixed order. The pilot cost is common.

After the observed prefix let b_j and u_j be the column kth largest
scores with missing values filled by −1 and L respectively. Set
u = min_j u_j. If there was a veto or u < 0 stop. Otherwise read
the nominee, plus each subset j with b_j < u. At the horizon return
the common lower and upper bound for the minimum. Every skipped
column is already at least as high as the highest possible answer.
The lower bounds can only rise and the upper bounds can only fall.

**Necessity.** Even a verifier given the entire dense past for free
would have to read every cell requested by this schedule.

1. A previously skipped column has lower bound at least the current u.
   Revealing its entire past cannot lower u. Every column currently
   requested has been read on every previous block, except that the
   nominee is always read while the trial remains open.
2. If u is nonnegative, completing every future score by L with no
   veto gives a nonnegative answer. Put a veto on the next nominee
   instead. The result changes. A procedure skipping this cell would
   see identical responses under both completions.
3. Fix a requested subset j. Take h = b_j + 1 ≤ u. Suppose s entries
   in its past are at least h. Then s < k and s plus the remaining
   number of rows is at least k. Put exactly k−s−1 entries at L in
   **later** rows of j, with the rest −1. Set the unobserved entries of
   all other columns to L with no veto. Vary only the next cell of j
   between L and −1. These completions give different decisions about h.
   So j cannot be omitted on this request.

These indistinguishable pairs force the same observations even if an
alternative has acquired more cells earlier. At every live step all
requested cells are compulsory. The algorithm is instance optimal
with factor one under the stated restrictions. This does not establish
minimum wall time. It does not allow changing the order, looking at the
control before choosing arms, dropping the veto, substituting the
one-point answer or predicting unmeasured latencies from code semantics.
Exactness on dense arrays also does not imply that taking an arm out of
a real scheduling loop leaves cache state unchanged.

## 3. The extra price of a range is bounded and sharp

To obtain the best exact schedule for the anchor alone, collapse
every nonnegative score to zero and set L = 0. Keep the same veto.
The events that make the anchor impossible occur on exactly the
same rows. Both schedules still need the same controls and nominee
observations. A subset needed by the point procedure has not achieved
k nonnegative votes and therefore has lower bound −1. It is needed by
the range procedure too. Once that subset does have k votes, at most
n−k requests remain. Summing over m−1 proper subsets, **at most
(m−1)(n−k) additional executions** are needed. A singleton costs
nothing extra. A pair with 13 requests and k = 10 costs at most six
extra executions. The 80-call budget already covers the full schedule.

For equality, let the control take 100, the nominee 50 and the
absolute limit be 150. Let each proper subset take 100 for the
first k−1 requests and 80 thereafter. All results agree. A 20%
reduction exactly misses the strict gain requirement. The anchor
therefore skips each subset after k requests. At any slightly lower
required saving the same 80 would pass. One more 100 in the remaining
rows could raise the entire supported range, since those first k−1
votes support every level. Each subset remains necessary until the
last request. Even when n is small, the bound can be reached.

## 4. Knowing the table in advance

For comparison allow an oracle to designate any subset of cells, without
an order constraint, after seeing the entire table. The designated
observations alone must force the answer under every completion. An
unread veto cannot be ruled out. Count the controls as above. This
minimum is useful as a lower bound, not an executable selection policy.

* For a veto, one matched nominee observation suffices. With no veto
  and a negative outcome, one column needs n−k+1 negative observations
  to rule out the first level. A control is needed on each of these
  requests.
* For a nonnegative result z, all n nominees and controls are needed.
  Each subset needs k scores at least z. This suffices when z = L or
  when the fully observed nominee fixes the upper bound z.
* Otherwise one binding subset must also show n−k+1 scores at most z.
  If e of its scores equal z, certifying both bounds in this column
  takes max(k, n−k+1, n+1−e) cells. At most e observations can serve
  both purposes. This maximum can be achieved by taking as many equal
  values as possible followed by the requisite high or low values.
  Choose the binding column requiring the fewest additional observations.

The checks below verify the two extremal-completion arguments on all
small prefixes, enumerate certificates independently on small tables
and compare costs on the fixed measurement tables. They are checks
of the argument and implementation, not independent empirical studies.

## Related principles

The statistical argument specializes intersection–union testing
([Berger and Hsu](https://doi.org/10.1214/ss/1032280304)) and a preset
test sequence ([Bauer](https://doi.org/10.1002/sim.4780100609),
[Angelopoulos et al.](https://doi.org/10.1214/24-AOAS1998)).
[Lehmann, Romano and Shaffer](https://doi.org/10.1214/009053605000000066)
use monotonicity to study maximin stepwise multiple testing. Our
converse fixes a single joint claim on ordinal scores and changes the
row law to test one binding coordinate. Instance optimality follows
the comparison on every input in [Fagin, Lotem and Naor](https://doi.org/10.1145/375551.375567).
A matched software execution has no sorted list or random access to
the results of future calls. The cost proof uses that scheduling
restriction and a mandatory output veto.


## Checks and measured cost

Independently enumerate all tables of three requests with two columns
and three score values, two requests with three columns and three
values, and three requests with one column and four values. Include a
distinct veto in the first column. For every feasible k, index each
possible observation mask by what it would reveal. Take the cheapest
mask with only one possible decision. Independently find the next
necessary cells by comparing all full tables differing at one cell.
Compare both results with the formulas and validate the actual schedule
at each prefix of the archived confirmation blocks.

On the original measurements, the following totals include the same
pilot and exclude the common history and functional panel. All
decisions were reconstructed using the same dense observations.
The point column optimizes just the yes/no answer and veto. It differs
from the older three-grade procedure, which can collect more evidence
to report a weaker restoration claim.

|Source and initial target|Complete|Online anchor|Online range|Extra calls / affected releases|Hindsight range|
|---|---:|---:|---:|---:|---:|
|Mixed local|18,214|16,701|16,715|14 / 5|15,718|
|Mixed overall|19,254|18,598|18,603|5 / 3|18,242|
|Linked overall|6,992|6,194|6,205|11 / 4|5,764|
|Brotli joint|5,188|4,588|4,591|3 / 2|4,108|

The hindsight column assumes knowledge of the future. For the online
columns the complete invocation order and initial nominee are fixed.
No arithmetic here includes an attempt to pick more than one action.
See [per-decision data](../results/ranges/) and [the finite checks](../tests/test_optimality.py).

~~~bash
python -m pytest tests/test_optimality.py tests/test_ranges.py
python scripts/range_study.py --source discovery --root results --verify
~~~
