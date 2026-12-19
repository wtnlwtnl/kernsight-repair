# One historical library with a price for speed

We extend the controlled studies to a native library. The trigger is a
change of release **and** encoder parameters. This is a constructed
maintenance task. No claim about an actual outage or about the intent
of the projects' users. The output must be decodable byte for byte.
A fast encoder that makes the data larger may still breach the service
contract. Can the smaller restoration be chosen with both requirements
in view?

[Kaltenecker et al., Empirical Software Engineering 2023](https://doi.org/10.1007/s10664-023-10338-3)
study performance over releases of configurable software. We read the
article, including its version-specific observations, and examined
the public table schema, some rows, file counts and tag APIs. We have
not yet computed any contrasts from these tables or timed any encoder.
The design follows results on the two other configuration collections,
previous Python trials and pilot designs. Native compilation has started.

## Historical census

Use both [Brotli tables](https://github.com/ChristianKaltenecker/PerformanceEvolution_Website/tree/4ee53dad6b81543c444d44282053def0d82d97b3/PerformanceEvolution_Data/brotli)
from the authors' archive. Performance is compression time, size is
compressed bytes. The table in the article says 181 configurations. The
files contain 180 records for each of 12 releases. Verify the full grid
of quality 0 through 11 and window bits 10 through 24 and match the
coefficients of variation by explicit values. A measured corner is one
aggregate on the authors' workload. No resampling it as repeated runs.

Use every adjacent pair **in that study's sequence** and every directed
pair of configurations changing both settings. These are 11 intervals,
180 initial configurations and 154 possible destinations per initial
configuration. No constraint on whether the library authors released
other intermediate versions. Keep all rows. Orientation always advances
the version. Mask bits 0, 1 and 2 revert quality, window and code,
respectively. Empty is installed and 7 is previous. Compare every partial
restoration with the installed encoder under the following endpoint.

* Latency must drop by more than 20% and may not exceed 1.5 times the
  latency of the old release with its original settings.
* For a joint resource target, also require no more than 5% increase in
  bytes relative to the installed encoder. This cap is a design choice.
  Repeat at 0%, 10% and without the cap. Size is relative to installed
  because compression density could be a benefit of the upgrade.
* A historical slowdown corresponds to an installed time more than
  1.25 times previous. As a sensitivity, also require the absolute
  difference to exceed twice the larger reported standard deviation
  reconstructed from the two coefficients, following the article.

On slowdowns compare full reversal, code-only, a smallest timely
singleton or pair in the bit order above and smallest joint success.
Compare both size-aware search and a size veto after choosing the first
timely result. How often is there a replacement when that veto fires?
Report the harm of losing the code upgrade, changes in minimal scope,
and outcomes by interval. Timing alone does not measure a regression
in behavior. These data have no output-equivalence oracle.

## New native replay

Compile the same twelve upstream releases, plus 1.0.8, 1.0.9, 1.1.0
and 1.2.0, all at [pinned tags](../manifests/brotli.json), using GCC
or G++ at O2. Use the one-shot generic encoder with independent buffer
and state. The two oldest versions require a thin C++ adapter. Validate
each compressed stream with the newest pinned decoder and compare with
the full original bytes outside the timed region. Include no subprocess,
file I/O or allocation of the caller's buffers in the timer. The cost
of creating encoder-internal state is included. This is an in-memory
request workload. The older study timed a much larger file on different
hardware. Report this shift explicitly.

Draw 24 transitions uniformly without replacement in each of the
15 intervals, plus four sham switches per interval. Use the same first
four previous configurations and keep all three bindings unchanged
in the shams. Shuffle the whole schedule. Use Python Random with seed
983541, list previous (quality, window) lexicographically, then new
(quality, window) lexicographically, and draw an episode seed for each
record before shuffling. The 360 changes and 60 shams are the denominators.
Do not condition their selection on measured speed or bytes. For the
first 264 changes compare the historical and new endpoint classifications.
Reserve the last four intervals as a separate **version** stratum. The
workload design is shared.

Requests are independent draws, with replacement, of a contiguous
32,768-byte excerpt, using the six sufficiently long text, map or
binary samples in the upstream 1.0.7 tests listed in
[scripts/brotli_data.py](../scripts/brotli_data.py). Choose the file
uniformly and the valid start uniformly. Repeated or overlapping
content is possible. This sampling specifies a local service mix.
It cannot represent all inputs. Reserve four different fixtures for the
functional check, covering an empty input, zeros, repetitive data across
a long backward distance, and random bytes.

Warm three old invocations. Record 24 previous and twelve subsequent
requests. Set the absolute time limit to 1.5 times the first 16 requests'
median. Stop at the first two consecutive observations above the median
times max(1.25, 1 plus four scaled median absolute deviations of warm
ratios). Freeze all decisions at this alarm. Do not respond to an early
alarm. No further alarm, no oracle rescue. Time and size are measured
on the same request.

### Actual execution and shadow measurements

Physically activate the ranked [nested pilot and confirmation](grades.md)
with the time and 5% size conditions jointly required on each request.
Priority is Q, W, C, preferring a parameter change over removing the
upgrade. One nomination among singletons and pairs on three pilot
requests. On fresh blocks, choose the 26 or 13 block horizon by
action size. Prune only as specified in that design. Require at least
the second level of evidence. On acceptance, perform the four reserved
functional comparisons. Restore the installed program on any failure
or exception. Keep the qualified candidate only in the test replica
and check its final binding before resetting for the assessment.
Record every activation needed for evidence in randomized order. Live
cost excludes detection and a separately counted eight edge executions.
At most 73 timed decision executions are needed. No other policy can
affect the live outcome.

On a second set of requests, after the live trial, collect a **dense**
three-block pilot and 26 fresh blocks over all eight arms in uniform
random order. This is an independent shadow replay, including no-alarm
episodes. Read the first 13 fresh blocks for a pair. Use common blocks
across methods. A single action is nominated once in each method.

1. Replay the sized nested policy on the joint endpoint. Compare
   pass-only, matched-only, fixed 13, reversed priority, and
   fastest-majority pilot then nested confirmation.
2. Select and confirm on time alone. Compare ignoring size with using
   size as a **post-selection** condition, by requesting the same
   nested evidence for the joint endpoint after the time-only pilot.
   A veto permits no reselection. This isolates when the choice itself
   needs to change.
3. Confirm a fixed code-only or a full rollback under the joint
   endpoint using the same 26 paired draws, 18 required. These pass-only
   checks need no pilot. They establish no claim about minimality.
4. From the first 12 historical releases also report the effect of
   transferring the exact joint table recommendation directly, without
   new timing confirmation. Do not use it as ground truth or fit a model
   on new tests.

Follow with **20 untouched complete blocks** on independent requests
and check all actions on the behavioral fixtures, including those
the live policy never reached. The evaluation can observe any
decoding loss independently. A loss on any of the 20 outputs or four
behavioral fixtures makes an arm ineligible. Use strict majority on
the same-request composite target, then inclusion minimality among
all nonempty proper subsets. Also report time-only majority, size
violations, how often code is reverted, excess scope and outright
late cases. A majority performance objective can allow some oversized
outputs. Report any held oversize separately. Report both per-interval
results and a leave-one-interval-out range. Assessment outcomes never
enter nomination, confirmation, edge checking or rebinding. Repeat
the held assessment of the live actions with no size allowance and
with a 10% allowance as sensitivities, without changing the actions.
Do not count the same episode as independent evidence across policies.
Execution costs for shadow policies are counterfactual observation
counts, distinct from the observed sparse dispatch. Report disagreement
between live and dense policy as a repeatability diagnostic. The two
samples differ, so this does not isolate the effect of physical pruning.

## Integrity and failure policy

Use local source archives only after matching all hashes. Only encoder,
common and decoder source files, headers, and the explicitly named test
samples are read. Native source and binaries are not redistributed.
The C compatibility layer may be checked on non-scored inputs before
timing. Report incompatibility, excessive cost or failed checks
explicitly. Do not replace inconvenient releases or samples. All
sources, logged requests and digests are for reproduction. No local
changes go to the upstream repositories.

## Historical results

[Outcome counts and derived histograms](../results/brotli/historical.json)
from the 2,160 measured configurations. Of the 304,920 derived changes,
142,803 exceed the 25% slowdown cutoff. All survive the deviation check.
In fact a change this large has a difference exceeding 20% of the slower
time, so coefficients under 10% make this sensitivity redundant.

|Size condition|Full passes|Code alone|Time then veto|Joint choice|Additional choices|No feasible action of any width|
|---|---:|---:|---:|---:|---:|---:|
|None|142,803|117|142,755|142,755|0|0|
|No increase|26,590|69|4,736|25,912|21,176|115,783|
|At most 5%|44,732|117|39,053|53,337|14,284|88,526|
|At most 10%|66,620|117|70,760|79,068|8,308|63,340|

The two search columns allow at most two reversible settings. Of 14,284
additional choices at 5%, 14,112 require a **larger** set than the first
time-only option. Enlarging a set is useful if the original candidate
misses an explicit objective. Under the composite objective 43,792 of
44,732 effective full reversals have a qualifying strict subset. Of
53,337 ordered choices under that same objective, 51,968 retain the
upgraded library. Every interval contains alternatives to a vetoed choice,
from 1,021 to 2,262. The 264 changes also sampled for the new execution
study include 119 historical slowdowns. Their historical joint choice
counts are 44 at 5% versus 33 with a veto. These aggregate measurements
cannot establish a probability across inputs or predict the new workload.

The audit file contains counts grouped by slowdown, deviation check and
four bit masks of successful actions. The low-order bit corresponds to
the untouched release and is always zero. The last bit is the full reversal.
An additional index stores these six indicators for each sampled transition.
No source tables are distributed. The underlying study and its GNU GPL v2
repository are linked above.

## Fresh native results

[All 420 traces and timed comparisons](../results/brotli/native.json.gz),
[decision records by policy and stratum](../results/brotli/review.json) and
[calibrated simultaneous comparison](../results/brotli/family.json).
The experiment took 1,715 s on one CPU and peaked at 193 MiB.
The 199,060 invocations include monitoring and evaluation.
No decoder discrepancy was recorded. Among 360 changed deployments
the trigger came too soon in 23, after deployment in 148, and never
in 189. Of 181 with a timing opportunity on the assessment, 59 had
a qualifying time-and-bytes option of size at most two. Only 28 of
these 59 had an eligible alert. The 60 shams had two eligible alerts,
no opportunities and no retained action.

|Policy over all 360|Kept|Minimal|Excess|Time only|Missed time|Executions|
|---|---:|---:|---:|---:|---:|---:|
|Physical split trial|12|11|0|1|0|4,462|
|Shadow, split|12|12|0|0|0|4,622|
|Shadow, corrected simultaneous|8|8|0|0|0|11,396|
|Shadow, reversed ordering|14|14|0|0|0|4,636|
|Shadow, pass only|14|13|1|0|0|4,694|
|Shadow, time pilot then joint test|11|11|0|0|0|6,418|
|Shadow, time throughout|107|19|0|87|1|9,690|
|Shadow, whole release|19|0|19|0|0|3,798|
|Shadow, code only|0|0|0|0|0|2,698|

The last two failure columns concern the held assessment. A time-only
success missed the composite majority. Executions count timed decision
calls only. Functional probes cost eight additional calls per confirmed
live action. All live decisions kept the library upgrade. Three of the
11 minimal cases were in the four newer intervals, where there were
14 opportunities among 96 changes. Leaving out one interval at a time
left 9–11 live minimal results. These are small absolute counts.

A majority contract tolerates occasional poor outputs. **Eleven of
the twelve** retained live actions exceeded the byte allowance on at
least one held request, 36 of 240 requests in total. Changing only
assessment to zero tolerance for byte growth left three minimal outcomes.
A ten percent allowance gave 11 minimal and one excessive outcome.
No evaluation supports using this rule for a hard storage limit.

Independent live and dense nominations differed 27 times. They retained
the same action in seven deployments and each acted alone in five.
For the 264 transitions overlapping the historical study, only 32 of
65 historical opportunities also had a current opportunity. Taking
the historical recommendation directly on an eligible alert gave 42
actions, 13 minimal, 22 time only and seven missing the time target.
The available workload, timer and environment all changed. Agreement
between two recommendations does not isolate any one of those causes.

## Reproduction

Begin with no previous runs/brotli directory. Review the pinned sources
before compiling. The native measurement creates the folder. The
historical reconstruction then writes the table beside that measurement.

```bash
python scripts/brotli_data.py --fetch
python scripts/brotli_data.py --build
python scripts/brotli_trial.py --local-build runs/brotli-build
python scripts/brotli_table.py
python scripts/brotli_review.py
python scripts/family_study.py --source brotli
```

The archived copy is checkable without any downloaded library, encoder
or input file. Use the following commands.

```bash
python scripts/brotli_table.py --out results/brotli --verify
python scripts/brotli_review.py --out results/brotli --verify
python scripts/family_study.py --root results --source brotli --verify
```
