# Does the timing environment change a decision?

## Rationale and fixed cohort

[The SQLite experiment](catalog.md) used sparse measurement in the live
trial, then a dense comparison and a 38-arm assessment. Of 195 retained
actions, 190 received positive majority evidence for the starting
requirement on 100 new requests, 179 for the entire claimed range and
seven of 14 for the five-point box. The independent shadow pilot with
plan attribution gave 181 decisions and all 181 received support for
their reported endpoints. Those trials used different requests. The
[proof about skipping cells](optimality.md) concerns a fixed score
matrix. It does not address possible changes in timings when additional
programs execute in the same session.

To test this assumption, freeze every retained live action and its
original reported range. Use all 195 episodes in a **new randomized
measurement**. We know the preceding summaries and the comparison by
workload and policy. We have not measured these new blocks. Do not change
the original summaries, retry another candidate or tune any parameters.
This follow-up concerns repeated measurement of previously selected
actions. Its population is these 195 decisions. It cannot measure
the overall effectiveness of an alternative controller.

## Three periods on the same inputs

Shuffle the episodes once. Each episode uses three consecutive periods
in a disposable one-thread SQLite replica, with the same fixed 256
in-memory databases as before. Use one core and the same library. No
refresh between periods. All periods use the same **128 new requests**
in the same order. Reset logical query inputs each time and check the
integer output for every observed arm using the independent dictionary
implementation. Keep the original per-stage references frozen.

* Two periods measure the minimum set of variants sufficient to record
  the complete contrast on every request. This means installed and
  selected for a singleton, or installed, selected and both singletons
  for a pair. No early stopping. This is a small matched block for
  assessment. It is not a new pilot or a replay of the exact live schedule.
* In the third, measure all 38 variants listed in the original assessment.
  For each request, choose a random permutation of the full panel.
  Restrict it to the smaller set for both small periods. Reuse the
  same relative order in all three.
* Assign the large period uniformly to one of the three positions
  independently per episode. Identify the small periods in time order.
  Use seed 99261437, independent substreams for order, input tokens and
  period assignment. Retain timings for the common arms, request and
  action order and any observed mismatch. All 38 arms run in the large
  period. No conclusions or selection based on unshared timings.

The primary endpoint for each period is support at the original
reported level. Require 65 or more votes for each relevant condition,
no loss of the nominee output, and the original pass of the independent
boundary probes. Report the difference between the number supported by
the full panel and the mean count for the two small panels. Count
disagreements between the two small periods as a measure of instability
without varying the number of variants. Also report support at the anchor
and for the 14 five-point claims, by workload, by preceding assessment
result and by period position. Compare job medians using matched ratios
for control and proposal. Distinguish positive evidence, majority
contradiction, an exact tie and an output loss. These are diagnostic
outcomes, without further hypothesis tests.

## A single test of a sharp null

Under a sharp null, the three period verdicts within each episode would
remain fixed for every assignment, allowing arbitrarily different period
effects but no effect of schedule on any period, including later
measurements. This assumption is stronger than equality in expectation.
For observed binary period results a, b, c and chosen large period j
let the integer contrast be three times the result at j minus the sum.
Its sum over episodes equals twice the primary difference. Enumerate
the exact null distribution by convolving the three equally likely
choices per episode using integer arithmetic. Report the probability
of an absolute contrast at least as large as observed. Use one two-sided
test at 0.05 on the fixed primary endpoint. No asymptotic independence
of similar workloads or independence of requests within a period
is required for the randomization calculation. Different choices of
the large period can affect later measurements, so a rejection need
not identify a specific mechanism such as CPU cache pressure.
Reproduction of the pseudorandom allocation is distinct from
replicating the timings.

## Results

The randomized allocation put the large panel first, second or
third 61, 70 and 64 times. All 1,050,880 counted job executions
matched their reference. Of the 195 fixed actions, 175 retained
their entire claim in every period and four in none. The two
small periods disagreed four times. On 12 further episodes only
the full period failed. Here the two small periods are ordered
by time, not by success.

|Endpoint|Eligible|Full panel|First small|Second small|Full minus mean small|
|---|---:|---:|---:|---:|---:|
|Original endpoint (primary)|195|177|189|189|−12|
|Anchor|195|185|190|189|−4.5|
|Five points|14|9|14|14|−5|

The prespecified two-sided test gives p = 0.00003924. The
primary difference is −6.15 percentage points. It is −5 actions
on 80 direct jobs and −7 on 115 joined jobs. The contrasts by
assigned position are −5, −3.5 and −3.5. Multiplying the time
needed by the control and the repair by the same factor would
preserve relative improvement. In fact, across cases the median
ratio of full-panel time to the mean of small-panel times was
1.154 for control and 1.304 for repair, using within-period
medians. A fixed absolute ceiling can also be crossed when both
slow down.

The exact test rejects the sharp null for the original endpoint.
There is no identification of the physical mechanism or of the
effect of a single interfering variant. The claims refer to this
schedule. Even a mathematically exact shortcut on the same timing
array need not reproduce a decision when used to generate a new
timing array. The initial 100-input assessment remains unchanged.
We did not pool its observations with these.

A runtime restart interrupted data collection after 159 complete
episodes. We retained those whole records, resumed from the next
episode with the fixed seeds, and verified each recorded order.
The original endpoints in full, first small and second small
were supported in 144/154/155 cases before the restart and
33/35/34 after. These are descriptive counts among 159 and 36
different episodes. The first segment logged 1,000.3 seconds
through the last complete episode, excluding setup, and the resumed
process took 275.3 seconds including restart and checks. Only the
latter has a complete resource profile. The full experiment needs
about 22 minutes on a single pinned core in this environment.

[Measurements and summary](../results/context/) ·
[Protocol recorder](../scripts/context_trial.py) ·
[Exact analysis](../scripts/context_study.py)

~~~bash
python scripts/context_study.py --out results/context --verify
# Optional new run on a free CPU with the pinned Chinook database
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 taskset -c 3 python scripts/context_trial.py --fetch
python scripts/context_study.py --decisions runs/context-decisions.csv
~~~
