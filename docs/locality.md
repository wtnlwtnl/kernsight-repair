# When is one switch enough for every complete rule?

## Motivation and audit fixed before counting

[The switch audit](questions.md) found that 25 supported
answers needed more than one status. In 24 of these two
deadlines mattered **together**. The [balance calculation](balance.md)
shows why that particular pattern can disappear. Does its absence
guarantee that a single switch suffices? No. One edit could
leave several stages slow, as in Repeat 513. We now give a
sufficient condition that handles both obstacles and permits
ordinary timing variation. It applies also to majorities below
the two-thirds threshold of the earlier structural theorem.

We know which cases are supported, their switch losses, and
the earlier analysis of 24 crossings. The following tests are
new retrospective diagnostics on the fixed archive. We have
not yet extracted the single-action late counts, exclusion rates
or bit bounds. No existing proposal, decision or downstream
assessment will be changed.

## Which bits can affect the need for two edits?

Use a fixed pair S and nonempty subsets only. A **complete**
answer assigns S to the full set D of protected stages. At
every protected set J it either recommends a singleton with
at least h valid hits at the hard corner, or recommends S with
at least h valid hits and requires m valid misses at the easy
corner separately for each singleton. Any returned action must
pass the behavior guard. Every outcome uses the same n requests.
Require h+m>n. An answer can use a different single edit at
different choices of J.

Call a singleton *active* if it passes the guard and has at least
h hard-corner hits on the job alone. For each active singleton
T and stage i, count the rows X(T,i) where T validly hits the
hard **job** but exceeds the **easy** limit on i. Set

$$
 r=h+m-n,\qquad
 U=\bigcup_{T\text{ active}}\{i:X(T,i)\ge r\}.
$$

**Proposition.** Whether S is necessary can depend only on
the stages in U. Some complete answer consults only these stages.
When U has at most one element, a fixed rule or a switch on
just that element suffices. The assertion concerns all answers
passing these checks, without an assumption on the pilot.

**Proof.** A singleton with h hits at J also has them at any
smaller choice. This excludes m misses there. Thus the region
where S is required is increasing and unique across complete
answers. If adding i to J changes the need for S, take the
singleton chosen at J. At least r rows both hit at J and miss
at J plus i. Any such row passes the hard job and all of J.
In particular it passes them at the easy corner. Its only
possible reason to miss there is stage i. Hence i belongs to U.

For any J take the recommendation at J union (D minus U).
If a singleton is chosen there, it carries over to J. If S
is chosen there, membership in its region is unchanged at J
and both singleton misses are already certified at J. This
constructs an answer using only U. It need not preserve a
preference between two equally suitable singletons. The result
does not by itself authorize replacing a report after testing.

**Sharp threshold.** With n=13 and h=m=10 the threshold is
seven, so six exceptional rows per unrelated stage cannot change
the need for the pair. The following additive example needs two
status bits exactly at seven. Use reference (100,100,100). Let
A restore stage one to 100, B restore both others to 100. All
outputs are valid. On seven requests install (300,160,160),
on three install (300,100,100) and on three (300,230,230).
At ±500 bp A hits the hard job on ten rows. On seven of these
it misses both easy limits on stages two and three. On the last
three rows A exceeds the easy job cap, supplying the remaining
misses. B alone always misses the job, AB always hits. Either
of the two limits forces AB even though restoring both always
returns to reference. This is the logical OR case.

## When can both single edits be active?

Assume also that h>n/2. Two active edits require at least
q=2h−n simultaneous job hits. With the notation $I,A,B,W,R$
of [the timing bound](balance.md), define

$$
 H=W+(A+B-I-W)+|A-B|,\qquad
 \tau=c(1-2g)/(1-g).
$$

Each shared hit needs $H<\tau R$. Consequently if **fewer
than q** rows satisfy that inequality, at most one singleton
can be active. If in addition each active singleton has at
most one stage reaching r, every approved rule has an
equivalent one-switch or fixed implementation. With at most
one active singleton even the choice of action is preserved.

If effects add and W is at least R, then H is at least R.
This suffices when $\tau\le1$, or $g\ge(c-1)/(2c-1)$
for $c\ge1$. For the paper's symmetric width this begins
at 397 bp. It even suffices on n−q+1 rows. With h=m=10 in
13, seven such rows suffice. The separate single-stage
condition need not assume perfect isolation of the edits.
At 396 bp the [attaining example](balance.md) has one slow
stage per single edit but both edits are active and two
deadline bits are necessary.

These are sufficient conditions. They do not infer additivity
from an absence of interactions, or measure how often engineers
want a switch. They do not remove the timing checks on any
proposed action, its subsets or their behavior.

## Archival comparison

Use every setting from the earlier audit. Preserve the original
denominators. Analyze all issued complete rules with a pair at D,
including those that lost support. Separately restrict to the
supported ones. Also assess the subset of submitted pairs before
confirmation, reporting exclusions only when the proposed
mapping needs a stage that cannot be essential. Treat this
as an explanation of a failed test using the same measurements.
It is not a way to avoid collecting them.

1. At zero and 500 bp and each confirmed rule's largest radius,
   count cases with at most one active singleton, cases with a
   slow-stage set of size at most one per active singleton, cases
   passing the numerical exclusion H and cases certified by its
   combination with the stage condition. Report also the direct
   U test. Separate constant rules. For H use numeric times for
   all four versions, even if a validity guard would already
   exclude a singleton. Never treat an invalid result as a miss.
2. On the same deadlines enumerate all masks. Check every bit
   on which needing S changes. For each such bit independently
   count the two witnessing events on the same rows. Recompute
   timing votes and necessary stages from raw integers. Preserve
   singletons with ties as alternatives. Validate the reduced
   rule at every protected set.
3. Repeat on the assessment records only where the issued rule
   retains support at the stated width, keeping the majority
   cutoff and using the original pair. Do not infer serial order
   control or deployment guarantees from retrospective panels.

## What was observed

[Replay output](../results/locality/study.json) compares the same
3,639 settings. There were 699 pair proposals. Of the 430 that
failed, 135 needed a stage outside U. Even after passing the
full-deadline test, 51 of the 114 remaining failures showed this
obstruction. This explains only a subset of failures. It gives no
additional approvals. Across all action sizes 746 answers were
issued and 725 supported at zero.

Here **H alone** excludes two active edits using the bound with
$I$ eliminated, **H and local** additionally requires at most
one stage per active edit to reach the threshold, **direct**
simply checks $|U|\le1$ and **exact** compares U with the
actual set of essential stages. The width-specific columns
condition on issuing, and, in the last three rows, additionally
on retaining assessment support at that width.

|Panel and width|Pairs|No active|Both active|Local|H alone|H and local|Direct|Exact|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|Confirmation at zero|269|58|24|268|155|154|244|269|
|Confirmation at 500|211|49|15|211|151|151|196|211|
|Confirmation at own endpoint|269|58|24|268|190|189|244|269|
|Assessment at zero|256|55|25|210|60|53|190|215|
|Assessment at 500|199|45|14|172|69|63|159|173|
|Assessment at own endpoint|230|50|20|208|88|84|189|209|

### Why the first three exact counts are inevitable here

If a singleton labels a maximal set M, every stage outside M
has at least r qualifying rows by the edge argument. Every
stage inside M has at most $n-h$ since h rows hit there.
If $2h+m>2n$, then $n-h<r$, so this singleton contributes
**exactly** the complement of M. If every active edit labels
some maximal set, the union recovers the essential stages.

At zero the 269 issued pairs used 10 of 13. In 58 constant
cases no edit alone was active. In 186 switches and one OR
case there was one active edit, the one actually used. In
24 crossings both were used. We checked all 1,204 directed
edges that add a binding deadline and change a single to a
pair. This is a check of the argument on observed inputs,
not a prediction experiment. Keeping $I$ gave 243 exclusions
of simultaneous activity versus 155 after eliminating $I$.

With simple majorities on later measurements even two rows
can reach r. Among the 256 still supported at zero, 41 had
extra stages in U. Forty of those had just one active edit.
In 39 cases the estimate grew from one to two stages and in
one case from one to three. The remaining case had two active
edits but needed only a single switch. We never prune a
deadline from a live policy on the strength of this analysis.

~~~sh
python scripts/locality_study.py --out results/locality --verify
~~~

The verifier repeats the full question audit, recomputes
every vote from integer clocks independently, checks each
boundary edge and validates the lifted recommendations on
every set of deadlines.
