# How many edits can we screen with one bad timing?

## Failure motivating the change

In the [index calibration study](balance-sql.md), two single
edits predicted to work by the pilot each hit on only three
of thirteen confirmation requests. The rule lost two decisions
to a simpler switch. The confirmation test did its job. Can
we make better initial choices with the same executions?

The original pilot runs the installation, three single edits
and their three pairs for each of three requests. The first
implementation treated the seven durations of a stage as
different. For an isolated edit they represent only **two**
implementations of that stage. We can pool observations without
combining different requests. We also ask how much wider a pilot
fits if complete versions can be screened using these estimates.

## Observation model and scope

Consider $p$ edits, each with a designated stage. For this
design distinct edits have distinct designated stages. Other
stages are allowed. On a given request the time of a stage j
has an unknown value depending only on whether its edit is
present. Within this request the normal readings for each
value can be within $\epsilon$ of that value. A stage without
a candidate has one value. There can be one arbitrarily
corrupted execution per request, affecting even every stage at
once. Changes between requests need not be bounded.

This is a sufficient condition for a pilot **prediction**, never
assumed for confirmation. Altered inputs, different plans or
cache interference can violate it. Expose every action at
least once and test every actual output. When any pilot result
is invalid keep the unmodified three-candidate pilot with its
vetoes. For a wider design abstain on any invalid output.

For each stage and requested state predict its time by the median
of that state's readings on the same request. With integer clocks
round a half upward. Use the common state for stages outside the
candidates. Recompose the job by summation. Use these estimates
only for nomination and selection of the deadlines in the rule.
Two votes among three predicted requests are still required, in
the same size and rank order as before. A predicted time or an
unobserved version can supply **no confirmation evidence**.
If actual execution is nonlocal, some predictions may be wrong.
Assess on the original measured clocks with no stage pooling.

### Necessary measurements

Three observations of each state per request guarantee recovery
of its interval (take integer endpoints for integer clocks).
At least two of any three are inside the interval. Even with
more readings only one may be bad. With fewer than three
observations of one state exact recovery is impossible in
general. Set the other times constant. With two observations
that disagree, either one could be bad. With one or zero
there need not be a good measurement. This argument concerns
an arbitrary timing error, not independent random noise.
For exact integer times and zero tolerance the estimator
recovers all candidate durations. For positive tolerance each
sum has error at most the sum of the component tolerances.
Near a threshold the vote can still change.

Use three requests, always include the installation, allow
only singles and pairs, and measure every singleton at least
once. Let X and Y be the total numbers of single and pair
executions. We need

$$
 X\ge p,\qquad X+2Y\ge 9p,\qquad 3+X+Y\ge 3+5p .
$$

With 52 executions reserved for confirmation, a budget of 80
allows at most **five** candidates. This upper bound holds for
a schedule fixed before timing and the stated recovery task.
It does not limit other nomination strategies. It is attained
while physically measuring each pair twice.

### Schedules

Number candidates by rank starting at 0. Each row includes the
installation. The second and third columns specify **included**
singletons and **omitted** pairs from among these candidates.
All other pairs are measured. This is a schedule of versions,
not an execution order. Each block orders its versions separately.

|Candidates|Request|Singles|Omitted pairs|Executions|
|---:|---:|---|---|---:|
|3|1, 2, 3|all|none|7 each|
|4|1|0, 1, 2, 3|01, 23|9|
|4|2|1, 2|12|8|
|4|3|0, 3|03|8|
|5|1|0, 1, 2|01, 02, 12, 34|10|
|5|2|3|03, 13, 24|9|
|5|3|4|04, 14, 23|9|

Each candidate appears three times on each request and is absent
at least four times. At four the schedule uses 25 pilot calls
and measures every singleton twice. Under this stronger coverage
requirement $X\ge2p$ gives a lower bound of 25 including controls.
For three, three appearances per request require both available
pairs and each singleton if versions are distinct within a
request. For five, the three lists of omissions partition all
ten pairs. The total costs with full confirmation are 73, 77
and 80. The confirmation rows are 26 for one edit or 13 for a
pair. Reported outputs must pass the original behavior checks.

## Retrospective comparison fixed before new analysis

We know the earlier decisions and inspected the two losses to
Switch. We have not applied this smoothing or collected any new
measurements under these schedules. Treat all results on these
archives as exploratory. Keep **all** experimental units in their
own denominators, the original first alarm, rankings, fresh
confirmation and independent assessment. Use the existing
opportunity set at each trigger, including the original vetoes.
Changing an alarm after seeing the scores is forbidden.
Count supported complete rules at nominal thresholds as the
main outcome. Also record actual issues, unsupported issues,
crossings, losses and gains versus the original, behavior,
monitoring eligibility, decisions at 500 bp and full scheduled
costs. Where an original procedure used selective execution,
use only dense measurements for comparisons that require
alternative actions. Neither comparisons between procedures
nor choices made after seeing confirmations carry a joint
error guarantee.

1. Compare the raw proposal to within-request pooling on the
   three mixed routine rosters (336 each), linked and separate
   native images (120 each), DuckDB (56), both direct and joined
   Chinook (256 each), Sakila (960), and the 196 settings in the
   balance experiment on the wall clock. Include all non-sham
   settings in the named main groups regardless of initial
   success, and all 28 unchanged balance controls. Use three
   candidates and the same seven physical executions per
   request. In particular, do not treat edited indexes as
   though their queried plans were guaranteed independent.
2. For the same rosters compare Fixed and Switch before and
   after pooling. Also replace each version's three observations
   of each stage by their median across requests instead of
   pooling across versions. For a negative control rotate the
   state indicator of each candidate stage to the next candidate
   cyclically in rank order. Keep other stages as in the proposed
   method. Do not fit any coefficient. Report the losses on
   other tasks even if the motivating two cases are recovered.
3. On Chinook compare the top three, four and five by the same
   published plan ranking. On Sakila use the original aligned
   detector and compare the top three against all four available
   candidates. Use the relative order of the selected versions
   on each stored request. Never inspect omitted pilot outcomes
   for nomination. Confirm only the selected arms, using exactly
   the original thresholds and fresh unpooled times. Also
   examine the job-only condition without the local deadlines,
   keeping the same candidate ranking. On Chinook compare with
   another 28-call five-candidate design. Run all singles on
   each request and each pair once, assigning pairs in
   lexicographic rank order round robin across the three
   requests. Use the same median estimator. This design lacks
   the one-error guarantee.
4. Report the separate Polars migration as a diagnostic only.
   The actual confirmations are selective. Compare support of
   raw and pooled nominations directly on the complete assessment
   panel for the 455 primary triples. Do not count this as an
   issued rule or change a failing confirmation to a pass.
5. Reconstruct each unmodified decision and cross-check upped
   and removed recommendations by independent mask enumeration.
   Test single-error correction at every execution position and
   exhibit the ambiguity of two observations. Repeating a
   candidate, profile, or period does not create independent
   software faults.

## Measured comparison

Each row below uses the **same** first alarms and assessment
inputs across methods. The first two columns count all settings
and those with a usable first alarm. An entry x/y is the number
of complete issued rules supported on assessment and the number
issued without that support. Pair gains and losses compare the
pooled proposal with raw on the same setting. The remaining
columns count supported complete decisions. "Across" pools
each stage within a version over requests. "Rotated" associates
each stage with the wrong edit within a request. "Fixed" and
"Switch" use the proposed pooling for their own pilot.

|Series|All|Eligible|Raw|Pool|Gains|Losses|Across|Rotated|Fixed|Switch|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|Discovery|336|278|156/3|169/4|15|2|159|12|124|165|
|Original|336|292|179/4|178/4|7|8|177|4|127|167|
|One|336|286|152/3|157/4|7|2|150|11|110|156|
|Linked|120|112|64/2|65/2|1|0|61|26|45|64|
|Separate|120|110|58/1|58/1|0|0|58|21|40|55|
|DuckDB|56|49|2/0|4/1|2|0|3|0|3|4|
|Chinook direct|256|157|1/0|1/0|0|0|1|0|1|1|
|Chinook joined|256|170|6/1|0/0|0|6|6|0|0|0|
|Sakila|960|861|37/2|15/0|1|23|40|2|15|15|
|Calibration|168|138|55/1|58/1|6|3|56|0|1|51|
|Unchanged controls|28|0|0/0|0/0|0|0|0|0|0|0|

The control row fixes eligibility to zero. The detector still
runs on controls. Use the separate [alarm counts](balance-sql.md)
for false positives. Some negative control assignments inherit
the original pilot because of its behavior check. In particular,
56 linked and 55 separate pilots had invalid outcomes. No other
three-way pilot required this fallback.

**The original two errors.** In trials 179 and 183 the extra
exception disappeared. The pair and the other exception were
retained. The resulting complete rules cover 17 and 115 basis
points respectively in confirmation and at least as much in
assessment. Two earlier successes (13 and 102) were no longer
nominated. At 123 an exception needed on later inputs was lost.
At 500 bp the two initial gains do not count. The calibration
score there went from 31 to 30. At the nominal target seven
supported maps still required more than one status and all
seven beat Switch under identical pooled predictions. There
were no losses to Switch in this comparison. Of these seven,
121 replaced 123.

**Separate diagnostic.** 304 of 455 Polars triples were eligible.
Raw nominated 172, of which 54 passed direct assessment. Pooling
nominated **fewer**, 131, of which 90 passed. It gained 54 and
lost 18 relative to raw. Across-request medians gave 57. Pooled
Fixed and Switch also gave 90. At 500 bp only two raw and five
pooled nominations held. There was no new physical confirmation
of these alternatives. The numbers measure selection only.

### More candidates at the same maximum budget

Totals below are supported decisions in the original
denominators. Each cell gives complete local rules followed by
job-only actions, for different requirements. The last two
columns show different 28-call pilots. Neither used unmeasured
outcomes to count votes in confirmation.

|Series|Raw 3|Pool 3|Pool 4|Pool 5|Once 5|
|---|---:|---:|---:|---:|---:|
|Direct|1 / 78|1 / 83|2 / 85|2 / 83|1 / 83|
|Joined|6 / 103|0 / 20|0 / 9|0 / 10|0 / 8|
|Sakila|37 / 558|15 / 298|16 / 263|—|—|

The wider design reached the tight cost bound. Its error model
was a poor description of the joining queries. Even three-way
pooling eliminated all 25 raw local nominations on joined
Chinook, including six supported decisions. It would be
misleading to attribute this to the shorter five-way schedule.
An index can alter the plan of another query. We do not
recommend stage-based pooling on these inputs. The next test
should first determine which stages really share a state.

Complete choices, exception masks, actual measured confirmation
levels, assessment levels and charged scheduled lengths are in
[cases.jsonl.gz](../results/stage-pilot/cases.jsonl.gz). A
candidate abstention costs only its pilot. A release without
a timely trigger costs zero post-alarm calls. For Polars only the
pilot is counted. At a full decision the three, four and five
way designs use 73, 77 and 80 executions per release respectively.
There is no cost claim for assembling the larger dense archive.
None of the arms in this retrospective study change the timing
history that produced the archive. Selective execution could do so.

~~~sh
python -m pytest -q tests/test_stage_pilot.py
python scripts/stage_study.py --out results/stage-pilot --verify
~~~
