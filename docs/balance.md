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

