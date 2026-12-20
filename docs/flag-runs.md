# When can an existing detector open a single repair trial?

## Question and design recorded before scoring the archive

[Shahedi et al., ASE 2026](https://doi.org/10.1145/3832783.3834426)
combine evidence from critical paths, resources and performance
archetypes. Their [author copy](https://arxiv.org/abs/2609.17179),
§§3.7 and 4, reports F1 of 0.867 on a classification task with
single-function injections in six C/C++ programs. That is useful
when reviewing individual executions. A service that acts once
has a different loss. One false alert can consume the only
investigation before the change arrives.

Can we start with the detector's **unchanged binary output**, use
a reference panel of ordinary predictions in place of fresh
old-build calls during monitoring, and still budget for an
[order-robust repair](order-range.md) after the first alarm?
We trade a design assumption about randomized pairs for an
assumption about stability of the healthy inputs. This trade can
be unsafe with drift. We do not replace the paired design.

We have seen the authors' paper results, the extraction code, the
header, a few example predictions, and the (program, input,
iteration, class) counts. We have not yet computed any grouped
alarm rates or delay statistics from these outputs. We have
the following procedure in mind before implementing it. This is
a secondary analysis of a published benchmark. No change times
or repairs are supplied by its authors.

## Frozen inputs and population

Use only [detection_results.csv](https://github.com/mooselab/performance-archetypes/blob/ed7fc95613f280be8988684882fd483b43b60487/results/rq2/detection_results.csv)
at that revision. SHA-256
`8ba346fdd14fd96a9615b5ebf1ac0052a206e2262e46f2206d28f541cc3d7a48`.
Keep the original `is_regression` and `detected` bits. Check
the reported F1 over all rows. Reduce to one record per
(program, class, input), keeping the first available iteration
by number. Use the last available iteration for sensitivity.
There are 847 healthy and 2,525 injected groups. Some healthy
OpenSSL inputs have fewer than three iterations. Injected
groups have only one. Identical numeric IDs across classes do
not establish pairing. We never use them as pairs.

For each program and each fixed prefix length h in
0, 6, 12, 18, 24, draw 24 reference inputs then h healthy inputs
from the healthy roster **without replacement**, in uniform order.
Independently draw 24−h ordered inputs without replacement from
the injection roster. This is a change in the input population.
The injections can concern different functions and different
slowdowns. They do not describe a single version or field incident.
The reference must be new to the frozen detector. No training on
the reference or filtering it by score.

Compute exact first-stop probabilities, averaged with equal weight
per program. Primary comparison at h=12. Count early (index ≤ h),
timely (h < index ≤ 24) and silent paths. Also count detection
in the first eight changed inputs, expected monitored inputs
until stop or 24, and per-program outcomes. Use h=24 to
illustrate the cost of running the individual classifier as an
alarm on healthy inputs. Results refer only to these sampling
laws. Give separate counts for contributions to pooled F1.

## Schedules to compare

1. Act on the first flag or require two consecutive flags.
2. Transfer the paired monitor's pattern directly, eight consecutive
   flags or ten in eleven. None of these three schedules has a
   general 5% guarantee under the present assumptions.
3. Use a table indexed by the number of reference flags c.
   Stop on d(c) consecutive flags **or** d(c)+2 in d(c)+3.
   A requirement longer than 24 cannot trigger. Require d to be
   nondecreasing. Make the delay vector lexicographically as small
   as possible starting at c=0, certifying at most 5% for every
   healthy prefix length and every total number of healthy flags
   on the reference and prefix. This is the main procedure.
4. Use the same calibration with consecutive flags only.
5. Calibrate the two patterns for the alarm alone. Also calculate
   the envelope if the subsequent repair risk were ignored at
   design but charged at use. As another control, charge the
   least expensive final band for every alarm, actually using
   its more demanding confirmation cutoffs in any application.
   These comparisons measure an opportunity to test a repair.
   The archive cannot establish the success of any repair.

## Loss budget

For any fixed h from 0 to 24, assume exchangeability of the
24+h healthy outputs. This is exact in the design above. After
h allow any suffix, even one chosen from the history. Require
a downstream probability of a false timing claim at most b(t)
conditional on all history and selection at a timely alarm t.
Take b from the [order and range proof](order-range-proof.md),
using the first band for alarms before 8. This just indexes a
pre-existing confirmation schedule, with no dependence on the
number of measurements used to select the proposal. Use fresh
randomized confirmations, including any required build and
behavior checks. Charge one for an early alarm, b(t) at a
timely alarm and zero for silence. The bound is per release.

For fixed c and healthy prefix, appending ones is worst since
the charge is nonincreasing. For a specified set of deadlines
on uninterrupted and singly interrupted blocks, firing exactly at
the first required crossing is the latest possible policy and
minimizes this envelope. This refers to guarantees for every
input word under the stated downstream budgets. It does not
optimize mean delay, or require that the downstream proof be tight.
Check all table entries with integer arithmetic and compare
to brute force on short horizons. Release the grouped counts
and complete price checks. Do not redistribute the source traces.

## Additional comparison from the envelopes, before applying to the archive

The initial calculation gives d=2,3,15 for c=0,1,2. Even
silencing counts above two, replacing 15 with 14 fails the
price check at h=9 and total K=2. We computed schedules with
d(0) forced to at least 3, 4 or 5, which move the jump to a
different count. Instead of choosing a floor from measured
performance we add a second, mathematically defined objective.

Let a(c) be the shortest feasible delay at c, allowing a
different nondecreasing schedule for each c. To achieve d at c
with the smallest envelope, set all earlier delays to d and all
later delays to 25. This gives a nondecreasing vector a of
individual optima. Choose the smallest integer L for which
min(25, a(c)+L) simultaneously passes the envelope. No schedule
can have smaller maximum additive loss relative to these optima.
At that L shorten delays lexicographically within their limits.
In the finite comparison silence is coded as 25, not a promise
to detect at input 25. Apply to the joint price and both
patterns, keeping the original joint schedule as primary.
Report how the worst additional wait differs. Also evaluate
the original scan using band 16 or 19 as the **minimum**
confirmation band at every stop to fill the gap between the
original and final calendars.

## Exact calculation

Fix h and let K be the total number of flags among the M=24
reference predictions and h healthy inputs. By exchangeability
each word has weight $1/\binom{M+h}{K}$. Group by the reference
count c and keep the last two consecutive runs of flags (x,y)
since the last two zeros, newest first. On zero they become
(0,x), on one (x+1,y). Check the updated x against d(c) and
x+y against d(c)+2. The latter needs at least d(c)+3 actual
positions including the separating zero. With none so far
the uninterrupted condition has already stopped the test.

Let $E(d,h,s)$ sum costs on words of length h with s flags.
Each stopped word costs 1. For a survivor, adding
$d-x-\max(0,y-2)$ ones is sufficient and no shorter
continuation can trigger. Charge b at that stop if within 24,
otherwise 0. For consecutive runs alone set y to zero. Count
all paths by forward propagation up to each h, with multiplicities.
Check all 925 constraints

$$
  \sum_{c=0}^{24}\binom{24}{c}
    E(d(c),h,K-c) \le 0.05\binom{24+h}{K}.
$$

Out-of-range entries contribute zero. By conditioning on h
(fixed), K, the history and the first alarm in that order,
these inequalities suffice for the joint limit. Necessity is for
a worst-case suffix **and** any downstream procedure that may
spend its full conditional price. Use uniform words at any
violating K, append ones, then let an independent randomized
claim spend exactly b(t). This example need not be realizable
by our more structured order test.

A larger d(c) can only decrease costs. At any c, the smallest
next feasible d is found by initially reserving silence at all
later counts. For the minimax problem reserve their latest
allowable alarms instead. Previous choices are fixed. A failed
constraint cannot be rescued by shortening any reserved delay,
and the reserved completion itself is feasible once the checks
pass. This gives the lexicographic tie break by induction.

## Calendar results

With the original confirmation bands the first three delays
are 2, 3 and 15. Worst additional wait relative to the individual
optima is 12. Minimizing this worst loss gives exactly 2.
The vector allowing just one extra wait per count has a
charge of 4034919335987 / 78430129356800 (5.145%) at h=8 and K=9.
The vector allowing two reaches at most 4.969% and shortening
it lexicographically takes it to 4.999% (rounded).

~~~text
Reference flags     0  1  2  3  4  5  6  7  8  9 10 11 12 13 14 15 16 17 18 19 20–24
Individual optimum  2  3  3  4  4  5  5  5  6  6  7  8  9 10 11 13 15 17 21 22   25
Low counts first    2  3 15 15 15 15 15 15 15 15 15 15 15 15 15 15 15 17 21 23   25
Minimax             4  4  5  6  6  6  6  6  6  6  9 10 11 12 12 13 15 17 21 23   25
~~~

Calibrating the alarm alone then spending the original price at
the first detection admits an envelope of 6.591%. This is a
failure of the combined budget check, not an observed error rate
of the order test.

## First alerts in a finite roster

Across 5,038 records, 2,089 of 2,525 injections were flagged,
as were 206 of 2,513 ordinary executions. F1 is 2089/2410.
Keep the first available iteration and 65 of 847 healthy groups
are flagged (last iteration gives 70). To avoid treating these
proportions as independent Bernoulli probabilities, count each
complete binary roster with the observed number of flags once.
A stop at time t with s flags in the active roster allows
$\binom{N-u}{K-s}$ completions when u positions from that roster
have been consumed. Sum these over prefixes. Transfer the final
run state when changing rosters. The denominators are products
of two binomial coefficients. No simulations or fitted rates.

Table entries are percentages at h=12. Within eight counts only
timely stops in the first eight changed inputs. Last column uses
a separate all-healthy horizon. Mean inputs exclude calibration.
The first three rows serve as uncalibrated controls. The final
row prices detection alone.

|Monitor|Early|Timely|Silent|Within eight|Mean inputs|Alarm at h=24|
|---|---:|---:|---:|---:|---:|---:|
|First flag|57.19|42.81|0.00|42.81|8.72|76.70|
|Two consecutive|7.29|92.67|0.04|92.18|14.03|14.24|
|Eight or ten in eleven|<0.01|51.97|48.03|25.58|22.60|<0.01|
|Low counts first, consecutive only|0.75|46.94|52.31|45.64|19.84|1.51|
|Low counts first, both patterns|0.75|46.94|52.31|45.64|19.84|1.51|
|Minimax, both patterns|0.02|84.42|15.56|67.54|19.20|0.04|
|Minimum band 16|0.75|54.29|44.96|45.64|19.83|1.51|
|Minimum band 19|0.96|95.38|3.66|88.90|16.44|1.98|
|Final band only|0.96|95.41|3.63|88.93|16.43|1.98|
|Alarm budget only|0.96|95.47|3.57|88.98|16.43|1.98|

The band number is the minimum index for **confirmation cutoffs**,
not an extra wait before detection. For instance, an alarm at 6
with minimum band 19 charges and runs the confirmation for 19.
Tougher confirmation tests can mean fewer *approved repairs*
even when more alarms are available.

|Program|Healthy flags / rows|Injected flags / rows|First flag timely|Low counts first|Minimax|Band 19|
|---|---:|---:|---:|---:|---:|---:|
|cURL|39/450|419/450|38.65|43.63|98.28|98.75|
|FFmpeg|68/450|356/450|12.47|7.22|68.57|88.08|
|jq|36/450|344/450|26.82|24.96|68.97|90.65|
|OpenSSL|18/422|364/425|65.52|81.09|95.23|99.02|
|SQLite|13/450|352/450|84.59|96.63|88.43|99.03|
|Zstandard|32/291|254/300|28.81|28.12|87.06|96.76|

The first two columns include every iteration for F1. Remaining
columns use the per-input samples. SQLite favors low counts first
over minimax. With the last iteration for every input the six-program
timely rates are 37.93%, 41.91%, 84.36% and 95.37% in column order.
At h=18 the two-consecutive control leads the budgeted procedures
(87.25% versus 80.07% for band 19), with 14.24% alarms on
24 healthy inputs. Choosing a row after seeing the outputs has
no joint guarantee. A reference reused across releases would also
need new analysis.

## Reproduce

See [the grouped inputs and source attribution](../results/flag-runs/NOTICE.md).
The study checks all 925 entries per schedule, 600 stop-count
vectors, and cross-checks the classification total. Add
`--csv path/to/detection_results.csv` to verify the original file.
Without it everything runs offline.

~~~sh
python scripts/flag_study.py --out results/flag-runs --verify
python -m pytest tests/test_flag_runs.py
~~~

