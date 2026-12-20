# Coupling the first alarm to the repair test

## Question and study boundary

Suppose an operator can replay each monitored request on two
disposable snapshots. Can the first alarm and the subsequent
report share **one** error budget, even when the machine slows
down and recovers? Is any extra power from coupling the tests
visible at the final decision? This is a more expensive monitoring
regime than the single-stream default. It leaves the original
results and default unchanged. Freeze this design before timing
new requests. The earlier [rank comparison](rank-alarm.md)
motivated the question. Its unchanged controls and correlated
noise were unfavorable to a guarantee requiring exchangeability.

The event to control for a single release is the union of

1. the first alarm arrives before the change, or anywhere if unchanged
2. the first alarm arrives at or after the change and the issued
   report contains any false timing claim

Silence can miss useful repairs. The bound does not cover that loss,
the accuracy of the ranking, behavior beyond the checks, selection
among methods on the same data, repeated attempts or the error
fraction among returns. Include all releases in the main denominator.

## Observation and signal

Use 16 reference readings of the old version. Call the installed
snapshot X and the retained old one Y. For each of at most 24
later inputs, independently flip a fair coin to run XY or YX,
recreating the input for each run. The same code is used for X and
Y before the change. Let b be the vector of warm stage medians.
Use the largest relative pressure

~~~text
E(z) = max( sum(z)/(1.25 sum(b)),  max_j z_j/(1.5 b_j) ).
~~~

Vote one exactly when E(X) > max(1, E(Y)). There is only one vote
per input. The stages need not be independent. Require eight
consecutive ones. Each alarm stops the trial. The recorder can
continue for comparison but decisions have access to prefixes only.

Assume a fixed unknown number m of initial unchanged rows within
the monitored period. Conditional on the past, before the change,
the pair of **slot** time vectors would be the same under either
current assignment. A weaker sufficient version is that their joint
law is invariant to this assignment. The fair coin must be hidden
until assignment. The first slot may always be slower, the machine
may drift and previous assignments may affect these slot vectors.
At most one orientation of the two values permits a one. Hence the
conditional probability is at most 1/2. This sharp null can be
broken by different caches, data, scheduling paths or side effects
attached to the labels even when the user-facing versions are
equally fast on average. Equal means alone are inadequate.

Couple the unchanged votes to independent fair bits, with each
vote at most its bit, by applying the conditional success
probability and 1/2 to the same fresh uniform. The first crossing
of a run is monotone in the bits. For fair bits, let g(m,p)
be the probability of no crossing through m with p trailing
ones. Start at g(0,0)=1. Set g(m+1,0)=sum_p g(m,p)/2 and
g(m+1,p+1)=g(m,p)/2 for p+1 below the required run. Write
F(m)=1-sum_p g(m,p). For a 24-row horizon, F(24) is 0.07323,
0.03499 and 0.01658 for runs 7, 8 and 9.

Eight is the shortest possible delay **if a rule must always
signal by the end of any perfect run of that length** at this
horizon and 5% limit. An unchanged mechanism with the first slot
always higher, above 1, realizes independent fair bits. A rule
with this guarantee on every bit string must include all strings
containing such a run. This argument concerns rules observing
the votes. It gives no delay guarantee for intermittent changes.

## Spending the remaining risk

Let t=1,...,24 count monitored inputs. Retain the pilot, anchor,
full rule, numerical box and vote conditions of the main paper.
At the first timely alarm freeze one rule using three new inputs.
For each possible number of edits use a fixed design (n,k)
depending only on t and the number of edits. Conditional on
monitoring and selection, assume fresh matched confirmation rows
are independent and identically distributed. Within-row dependence
is unrestricted. As in the paper, a first false level requires
a particular condition with vote probability at most half. Let
r(t) be the larger of the two fair binomial right tails at k.
No independence between the monitoring statistic and the selected
action is required. The conditional bound on the confirmation
experiment is essential.

Let d be the required run length and use a nonincreasing r(t).
For each m=0,...,24 a sufficient bound on either error is

~~~text
R(m) = F(m) + sum_{p=0}^{d-1} g(m,p) r(m+d-p)
where r(t)=0 for t>24.
~~~

To see why, charge one to a prefix with a crossing and otherwise
the tail at its earliest possible later crossing, obtained by
appending ones. This upper cost is nondecreasing in each prefix
bit. A coupled fair prefix can only cost more. The formula is
sharp as a bound for an abstract experiment with conditionally
subfair bits and conditional errors bounded by r(t). Use fair
initial bits, all later votes one, and conditional rejection
probability exactly r(t) on a timely alarm. No assertion is made
that particular software realizes this adversary. A stopping time
for the switch chosen in response to monitoring needs a new proof.

### A two-part schedule

After the 21 pilot runs, the 80-run decision budget permits at most
29 matched confirmations for one edit and 14 for two. For each
limit choose the (n,k) maximizing a single condition's binomial
power at vote probability 0.8, preferring smaller n on ties.
There is no model of how likely a complete repair is to pass.
Use the unweighted sum of these two powers at each of the 17
possible alarm positions as a design objective. It values one-
and two-edit opportunities equally. This is an offline criterion
chosen without new workloads.

|First alarm t|One edit k/n|Two edits k/n|Upper fair tail|
|---|---:|---:|---:|
|8–16|19/28|10/13|0.046143|
|17–24|20/29|11/14|0.030715|

Direct substitution gives max R(m)=0.049869 rounded, at m=8.
For optimality within nonincreasing risk envelopes constrained
by R, consider the elementary binomial frontiers. At most 0.05
is available at t=8. At t=18, the m=10 constraint allows at most
(0.05−F(10))/(1−F(10)) < 0.043579. All further times have
no more. Below the 19/28 tail, 20/29 and 11/14 have the largest
attainable powers. Only t=17 can improve on this second row.
It cannot reach the 10/13 tail by m=9. To reach the 19/28
tail there while retaining 10/13 at t=16 would cost at least

~~~text
3/512 + (255/512) tail(28,19) + (254/512) tail(13,10)
= 0.050455 (rounded).
~~~

Thus the gain in one-edit power at 17, about 0.0102, costs at
least the loss in two-edit power at 16, about 0.0491. The scripts
must check these inequalities and the complete frontiers exactly.
The claim concerns this particular criterion and budgets only.

## Fixed empirical comparison

Use the eight GSO routine pairs, original call counts and **new**
inputs. Form the 56 triples, six mixtures per triple and one each
all-forward and unchanged as in [the repeat](replication.md).
Use seed 6549283 to shuffle releases, positions, masks and request
tickets. For each release take three untimed setup requests, 16
reference requests, 4–12 further unchanged requests and 12 after
the nominal switch. That time is hidden from the algorithms.
Draw and save independent order bits from the operating system
for each monitored row. Run both slots serially on a single CPU.
Keep every order and reading. Check both outputs. A mismatch
removes that experiment's recommendations and must be reported.
No later repair of the monitoring records.

For the comparison only, take full measurement tables after
monitoring even after an early alarm or silence. Use 52 independent
new input tickets per release with randomized binding order within
each. Each has the installed variant, three singles and three
pairs. Use three pilot, up to 29 confirmation and exactly 20
held requests. They must be disjoint. Score held support at
11 votes using the nominal targets. A report must first be issued.
A separate query checks the largest issued numerical range on
held data. This is a panel replay. The physical cost of data
collection exceeds the calls read by a single rule. Fewer or
different executions can change the timing environment.

The primary procedure uses the two-part schedule with d=8.
Use the existing two-row projection of X for ranking, the
original output checks and the same fixed and single-switch
comparisons. Retain all these contrasts in separate columns.

* Isolate the confirmation schedule at d=8. Use a uniform
  (0.05−F(24))/(1−F(24)) cap, a prefix cap substituting t−1
  for 24, and the best constant cap from R. Include an uncoupled
  0.05 cap to measure cost. This last option lacks the joint
  guarantee. Include d=9 with a 0.025 confirmation cap.
* Compare with a mixture betting on changes at each of positions
  1 through 17, uniformly. Bet equally on vote probability 0.8
  or 1, against 0.5 after each proposed onset. Cross at wealth 40
  and spend 0.025 on confirmation. This nonnegative mixture of
  test supermartingales controls the alarm at 0.025 under the
  same subfair assumption. As a descriptive comparator also
  require only two consecutive paired votes and use 0.05 for
  confirmation.
* On X alone use the earlier two-high, three-high, rank and
  Bayesian alarms, the 26/13 available-row convention of the
  repeat and the same post-alarm cap of 80 calls. Also give
  two highs the full 29-row availability here. These read no
  old slots but were measured alongside one. A change in the
  physical monitoring schedule could affect them.
* Change ranking alone after the primary alarm to the median
  over the last eight rows of each stage's X minus Y time
  divided by the job deficit on that row. Use stage order to
  break ties. Report the number of timely alarms ranking a
  reversed change first and recovering all reversals in the
  top one or two, as appropriate. This is a constructed
  direction label. A reversal need not be a useful repair.

Report first alarms, lag, silence, ordered comparisons, number of
nominations, issuance, support and monitored and decision costs.
The main panel has 336 releases. Separate the 56 forward and 56
sham controls. Count paired gains and losses. No pooling with the
earlier experiments and no confidence interpretation across
triple combinations. Simulate no-effect pairs separately by
holding pre-change or sham slots fixed and resampling only
orientations, using exact conditional probabilities under a
stronger assumption of no carryover. Include deterministic
examples of the sharp-null requirement. Record failures rather
than drawing replacements.


## What is inherited and what is being tested

[Duet Benchmarking, ICPE 2020](https://doi.org/10.1145/3358960.3379132)
pairs concurrently running instances to reduce cloud measurement
noise. We randomize the order of two serial slots. The same-slot
null and practical threshold serve a different purpose.
[Abdullah et al., SEAA 2022](https://doi.org/10.1109/SEAA56994.2022.00017)
use earlier experiments to predict where to stop tests.
[Wang et al., CIKM 2026](https://doi.org/10.1145/3799682.3840821)
describe multi-objective online experiments with contrast
sequences and adaptive allocation. [seqbench 0.1.0](https://cran.r-project.org/web/packages/seqbench/seqbench.pdf)
compares mean paired losses sequentially. These decision targets
and data access models differ. We do not report a runtime
comparison with these systems. The descriptions of Abdullah and
Wang are based on the published abstracts.

The probability tools are established. See [Howard et al.,
Section 3](https://arxiv.org/abs/1810.08240) for mixture bounds,
[Goeman and Solari](https://doi.org/10.1214/10-AOS829) for
sequential rejection and [Tian and Ramdas](https://doi.org/10.1177/0962280220983381)
for online familywise error control. Here a single unknown
transition separates false alarms from opportunities for true
ones. The particular calculation uses the distribution of the
unfinished run at that transition to set the later repair test.
It does not solve general online multiple testing.


## Exact checks and conventions

The program enumerates every feasible integer design. The largest
joint risk bound is 52291/1048576. Applying the full 5% limit
independently after the same alarm has an upper envelope of
67919/1048576. The equal-weight mean power of one vote condition
is 0.8402 for the two-part rule, compared with 0.8245 using
the optimal constant cap, 0.7939 spending by the prefix alone
and 0.6966 using the full alarm horizon at every stop.

A long run can miss an intermittent change. Conditional on surviving
eight initial fair bits, with independent votes of probability 0.8
thereafter, the chance of a signal in 12 more observations is 0.353.
For probabilities 0.9 and 0.95 it is 0.652 and 0.830.
These are analytic illustrations, separate from real runs.
An experiment where the first slot always costs twice as much
as the reference and the second always equals it attains the fair
null law. Conversely, if a warmer cache always follows the label
Y and makes X appear twice as slow, the chart crosses at eight
with certainty even if the programs are identical. This violates
the assumption on assigning slots.

Reorientation holds both physical slot times fixed on every null
pair. Mark a pair eligible if one assignment would vote one and
ineligible if neither would. In the counting recursion advance a
fair step on eligible pairs. Reset the run to zero otherwise.
This integrates out all possible reorientations, with no sampling
error. The null part of sham includes its full monitored trace.
For performance comparisons the nominal switch still determines
when a proposal is possible, including on sham. Count any sham
signal as a null alarm regardless of when it arrives. Use only
output comparisons available to a method at its first alarm.
Preserve and count mismatches anywhere else as diagnostics.
Common preparation and the 16 reference inputs are shown
separately from post-warm monitored calls. Durations of these
calls and decision calls sum the instrumented stages only.

## Results of the matched run

The recorder used 9,013 pairs, 448 × 19 preparation and
reference jobs and 448 × 52 × 7 intervention jobs, for
189,610 job executions. Each job can contain repeated calls.
All recorded output comparisons passed. The collection took
5,672 wall seconds on a single allowed CPU while other jobs ran
on separate CPUs.

The table counts **336 mixtures** except the final column,
which counts any alarm on the 56 shams. Set is exact recovery
of reversed changes in the first one or two ranks among timely
alarms. Held requires both issuance and support on the 20 new
requests. Box checks the largest issued extent. Plus and minus
count supported rules unique to the coupled and comparison
procedures, respectively. M and D are monitored and decision
job counts, beyond the common preparation.

|Procedure|Early|Silent|Timely|Lag|Set|Nominated|Issued|Held|Box|Plus|Minus|M|D|Sham|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|Two highs|79|2|255|2|253|237|149|148|138|29|28|2929|17679|20|
|Three highs|38|4|294|3|294|270|170|167|156|12|30|3546|20214|12|
|Rank|12|30|294|3|293|271|163|160|148|12|23|3947|20266|8|
|Bayesian|38|34|264|1|252|237|139|137|126|35|23|3474|17868|20|
|Two, 29 available|79|2|255|2|253|237|149|148|138|29|28|2929|18131|20|
|Coupled|0|58|278|8|277|252|152|149|141|0|0|11260|19750|0|
|Full horizon|0|58|278|8|277|252|135|133|128|16|0|11260|19638|0|
|Prefix|0|58|278|8|277|252|146|143|136|6|0|11260|19762|0|
|Best constant|0|58|278|8|277|252|148|145|138|4|0|11260|20182|0|
|Separate 5%|0|58|278|8|277|252|153|150|141|0|1|11260|19406|0|
|Nine, split|0|68|268|9|268|244|139|136|130|13|0|11820|18244|0|
|Bet|0|77|259|10|259|234|134|131|125|18|0|12308|17543|0|
|Two paired|97|1|238|2|235|221|141|138|128|36|25|5640|16910|27|
|Paired rank|0|58|278|8|278|252|152|149|141|0|0|11260|19750|0|

The gains over the best constant are settings 101, 118, 314 and
446, all two-edit nominations at times 12–16. They met the 10/13
threshold. Two met only the anchor at 11/14 and two lost even
that. At 413, a one-edit nomination at 19, the separate 5% test
gave a supported rule at 19/28 which failed at 20/29. Giving each
test 5% lacks the joint bound. Three highs supported 18 more rules
in aggregate than coupling but also had 38 early alarms. Monitoring
the paired slots consumed 97.0 seconds of measured live stages and
99.5 seconds on the old version. The decision stages added 276.8 seconds.

The primary rule had 195/197 supported/issued anchors. Across all
deadline selections, a fixed action gave 113/115. The single switch
gave 149/152, tied with the rule, with five supported examples
unique to each. The rule gained 36 and lost none against fixed.
All gains were in two-reversal mixtures (52 vs 16 of 168).
Single-reversal mixtures gave 97 vs 97 of 168. On 278 timely alarms,
277 ranked a reversed change first and 245 nominated exactly the
reversed set. No supported complete default differed from that set.
Using the paired rank got one more first choice right without adding
a supported repair. Knowing direction falls short of knowing necessity.

No control received a proposal. On 56 forward releases, counts of
early/timely alarms were 20/0 for two highs, 5/1 for three, 2/0 for
rank, 11/15 for Bayesian and 23/0 for two paired votes. No other
paired detector signaled. Under fixed-slot reorientation the expected
number of eight-runs triggering a first alarm on the null prefixes was
63/512 for mixtures, 1/256 for forward and 2815/32768 for shams.
Of 2,733 null pairs on mixtures, only 1,239 could vote one in either
orientation. The fair-bit bound allows all pairs to be eligible.

### Replay

Use the GSO inputs of [the replication](replication.md) for a
new measurement. The archive verifier needs no original workload.

~~~sh
python scripts/shadow_proof.py --out results/shadow --verify
python scripts/shadow_study.py --out results/shadow --verify
# Optional fresh run, using a CPU available on this host
python scripts/shadow_proof.py
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 taskset -c 2 python scripts/shadow_trial.py --data data/gso
python scripts/shadow_study.py
~~~

See [study.json](../results/shadow/study.json) for all paired
comparisons including the two separate one- and two-reversal groups.
