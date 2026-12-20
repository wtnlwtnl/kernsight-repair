# How many deadline decisions can a repair require?

A report can cite just two steps to explain why a pair is needed.
That does not mean an owner who has not selected the protected
steps yet can obtain a prescription by answering two yes/no
questions about particular stages.

## Retrospective comparison, fixed before this recount

The [structure audit](structure.md) already records maxima and
whether each pilot can possibly pass. Prior [deadline tables](deadlines.md)
identify one-gate rules, and the [physical comparison](physical.md)
includes a specific switch based on pilot votes. We know these
results. The question now is which losses **any** single-stage
switch must incur, even with hindsight. Do not select a policy
from this analysis or use the results for a new significance test.

Use all main groups of the archived structure audit. Also use both
the linked and separate 120 mixed image cohorts, and the dense
Required period of the 120 later linked releases. Keep the all-stage
nomination and the measured variants, requests, output checks,
confirmation cutoffs and later majority criterion fixed. Consider
only nonempty subsets of that nomination. Count all episodes,
confirmed complete rules and complete rules supported at zero
radius. Repeated designs and periods share code and measurements.
Do not pool them as independent jobs.

For each supported complete answer, independently calculate the
sets at which each action would satisfy confirmation and assessment.
Then try the fixed nomination and every mapping which uses the
nomination when one designated deadline is present, and a single
fixed subset of it otherwise. The designation and subset may be
chosen with knowledge of **both** tables. Require the **same mapping**
on both. Compute how many selections of protected stages out of all
2^d are necessarily unsupported for the best such mapping. This is
a count of choices without a distribution over requirements. Check
that the loss is nonzero exactly when at least two distinct stage
statuses are essential. Repeat the count for confirmation alone.
Report the number of jobs that genuinely need more than one bit,
missed choices in those jobs, and contrast with the repeatability
of individual one-switch decisions in the existing analyses.

## Application

Read only a verified complete report within its stated radius.
Allow an owner to specify some required deadlines and some waivers
while leaving others undecided. Give the same action immediately if
it holds for all completions. Otherwise expose the remaining relevant
questions, an attaining completion for each possible action, and the
minimum worst-case number of individual statuses that must be
resolved. Asking whether *any* member of a set applies is a different
question with a separate cost. An owner can use the recorded rule
without looking at the timing table. This interface neither relaxes
requirements nor authorizes deployment.

## A small decision tree, with optimal worst-case cost

Write X for a protected set and U for the still undecided stages.
Each maximal label M says to take its edit if none of the stages
outside M is in X. In the [two-thirds regime](structure.md) a
confirmed pair has at most two labels and, if there are two, they
must recommend different singletons. Keep their original priority.

Delete a label already contradicted by a required step. Its remaining
test, if retained, is whether X intersects B = U minus M. Return the
edit for an empty intersection. Skip a later test if B contains the
set for an earlier test. The later branch is unreachable. Stop at
the first empty B, adding an unconditional default if necessary.
Each retained branch is attainable. Protect one stage from each
earlier test outside the branch's B, add any requirements already
given, and waive the remaining undecided stages. The tool checks
these witnesses by calling the original rule.

Suppose the owner can answer an individual status question at unit
cost. On the restricted domain let r be the size of the union of the
retained tests. Reading r bits is sufficient. **Even an adaptive
deterministic algorithm needs r answers in the worst case.** A
decision tree of depth t has, for any one output, an indicator
that is a polynomial of degree at most t in the Boolean answers.
Sum over leaves producing that output, multiplying the answers or
their complements along each path. Repeated powers can be removed
on this cube. The multilinear representation is unique by restricting
the last variable to zero and one and inducting.

* A constant needs none. One test B has an absence indicator
  given by the product of (1 − x) on B, of degree r.
* For two tests B and C, write those products as P(B) and P(C).
  If B contains C, the first output alone has degree r. If B
  were contained in C, the second test would have been skipped.
  Otherwise the default indicator is
  1 − P(B) − P(C) + P(B union C). Only the last term has
  degree r, and its top coefficient has magnitude one.

Thus the bound is exact, including after partial answers. If
a question can ask whether **any** member of a specified group
applies, the list itself costs at most two questions. It achieves
the lower bound of zero, one or two binary questions for one, two
or three possible actions. This says nothing about how difficult
an organizational decision is, or how likely each answer is.

Before any partial answers, the r-bit lower bound also applies to
**every** alternative prescription in the nominated pair that
passes on these same confirmation votes. At each protected set,
an eligible singleton with enough hits prevents the pair from
getting enough misses. A passing pair prevents any singleton
from getting enough hits. The pair indicator is therefore unique.
With two incomparable maximal labels its degree is the same r
computed above. In particular, a correct one-stage gate exists
for these observations exactly when r is at most one, counting
a constant action as a gate which ignores its input. When r is
one, the already supported complete rule itself is such a gate,
so that conclusion still holds after requiring support as well.
This argument uses the confirmation cutoff to force uniqueness.
It does not assume the independent assessment uses two thirds.

## Try the stored example

The [four-stage example](lab.md) has two indexes. Both are needed
if refunds or returns must individually meet their limits. The
other two step decisions never change this report.

~~~sh
python -m kernsight.questions examples/lab/receipt.json
python -m kernsight.questions examples/lab/receipt.json --waive refunds
python -m kernsight.questions examples/lab/receipt.json --protect returns
python -m kernsight.questions examples/lab/receipt.json --waive refunds --waive returns
~~~

The first command leaves exactly two undecided relevant stages.
The second leaves just returns. The third always requires both
index edits. The last one requires only the order index. The
examples never edit an index. Omitted stages are undecided.
A list in `first_match` is an ordered program. Use the earliest
row whose listed stages are all absent. The last row is the
fallback. Each example of protected stages is a complete assignment.

[Tests](../tests/test_questions.py) cover all 127 ordered
four-stage shapes up to edit renaming, all 10,287 partial
assignments and 32,512 completions across those assignments.
An independent recursion minimizes worst-case tree depth by
trying every legal next question. The code uses no tree search.


## Which switches are indispensable?

In the following table C denotes all complete confirmations,
and H the complete confirmations also supported on the assessment
requests. Columns 0, 1, 2 give individual worst-case answer counts
among H. The last column counts deadline selections where **even
the best** one-bit rule failed at least one criterion, out of
all selections in H. Each assessed deployment may choose its own
best switch after seeing both panels.

|Series|Jobs|C|H|0|1|2|Loss / settings|
|---|---:|---:|---:|---:|---:|---:|---:|
|Discovery|336|159|156|115|36|5|10 / 1248|
|Repeat|336|183|179|129|39|11|22 / 1432|
|One call|336|155|152|104|47|1|2 / 1216|
|Linked images|120|66|64|43|20|1|2 / 512|
|Separate images|120|59|58|39|16|3|6 / 464|
|Required, fresh linked images|120|55|51|34|13|4|8 / 408|
|Flows|288|20|19|19|0|0|0 / 76|
|Chinook|512|8|7|6|1|0|0 / 1792|
|Sakila|960|39|37|33|4|0|0 / 2368|
|DuckDB|56|2|2|2|0|0|0 / 16|
|Polars triples|455|0|0|0|0|0|No comparisons|

All the two-question cases missed exactly two of eight choices.
The same numbers of cases needed two answers when testing only
confirmation among C. No case required more answers here.
Ten of the eleven Repeat exceptions also require two group
questions. In the remaining case a single question about a group
is enough. No support was lost by allowing two individual questions
in any of these series.

In Discovery five supported rules involving two edits are impossible
to cover with one gate. The separately piloted Switch nevertheless
ties the total supported count. It loses five comparisons and wins
five others, underlining how the chosen pilot and the expressive
limit of a one-gate rule can have different effects.

On later linked images, this recount uses Required, with the full
confirmation horizon for every necessary variant. The adaptive
Rule period had 53 supported answers and the other adaptive Switch
period 48. The [physical study](physical.md) recorded seven
discordances between these two periods. Four of seven involved
identical advice. There were six discordances just repeating Rule.
Only the one-table comparison above keeps all execution conditions
fixed when testing whether a design is even possible.

The result limits the practical magnitude of this benefit. On most
supported cases a single gate or a constant can express all choices.
None of the counts is a prevalence estimate for production.

[Ledger](../results/questions/cases.jsonl.gz) ·
[Counts and individual IDs](../results/questions/study.json)

~~~sh
python scripts/question_study.py --root results --out results/questions --verify
python -m pytest tests/test_questions.py
~~~

