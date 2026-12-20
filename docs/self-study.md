# Can the original KernSight computation diagnose its own slowdown?

## One application of the method

We know the [paired kernel speedups](legacy-speed.md), the old
and new implementations and the full AMTrace-v2 Complex results.
We have inspected the command arguments and code paths. The three
operations below have not been timed as one linked job. This
controlled engineering exercise is separate from the paper's
independent test data. No new production incident is inferred.
We use the method to test an optimization of the supplied project.

A **request** is an offline update on eight validation alerts
and eight test alerts from the real first stage. Each batch
recalibrates weights on its validation data only. This is deliberately
smaller than the production whole-split update. It need not select
the same weights as the published run. The preserved outputs are
the outputs of the corresponding batch with the other code paths.
Keep the original stages for detection and recommendation generation
outside the measured update. The monitored object is the update cost.
There are two different notions of diagnosis here. The inner kernels
rank system metrics, with weak labels. The outer detector, attribution
and repair pertain to the speed of that software.

## Three linked operations

1. Use the original PyRCA HT ranking on both streams. Include normal
   and abnormal window selection, validation of sufficient history,
   derivation of the five signals and the original candidate policy.
   No oracle onset or graph. The fast implementation reuses numeric
   conversions and looks up time boundaries in sorted observations.
2. Pass these computed signals, candidates, status and ordering to
   the actual reranker. Choose weights on the validation portion
   over all 1,001 candidates at step 0.1. Apply them to both splits.
   The fast implementation batches validation ranks. No substitution
   of cached scores from a previous run.
3. Give the newly ranked test rows to the lagged model. It consumes
   the new top metrics and scores. Its fast path uses indexed windows
   and avoids redundant cleaning of finite inputs. The candidate
   features may change when validation weights change. Make all eight
   root-metric features available and check the feature identities.

Keep isolated CPU affinity and one numerical thread. Load data, group
by node, prepare time indexes and import libraries outside the measured
job, without sharing any results across executions. Include the record
transformations between steps in the elapsed and CPU totals. Keep
garbage collection enabled. Hash the ranking results, including skipped
events, validation sweep, both sets of annotated rankings and final lagged
outputs after timing. Check every digest within a matched request.
A differing result or failed guard precludes that action. Use the
existing full-run parity as a separate implementation guard. Do not
store raw alerts in the artifact.

## Freeze before the linked runs

* Use all eight installation states of the three legacy switches in a
  shuffled order, including an unchanged installation. Start each
  transition with all three fast paths enabled. A bit set at release
  means the corresponding stage reverts to the older computation.
  An edit reenables a fast path, idempotently. A request for an
  already active path cannot change that code. Execute even those
  variants afresh. Never use the changed mask to select the action.
* Reserve an extra request for untimed functional checks of all eight
  bindings. Shuffle positions separately in validation and test, without
  replacement. Then assign 84 disjoint batches per transition, keeping
  the original order within each split of a batch. Record the input
  selection and output digests. Events can overlap in time and
  underlying hosts. The same sampled alerts are used for every
  version of one request. Use seed 48159926 and named Python random
  streams for task order, positions and within-request order.
* Use 23 previous and 12 deployed measurements including 16 for
  reference. Stop decision making on observing two consecutive
  high readings on the same channel. Keep early signals and silence.
  Retain later monitoring rows for diagnosis only. Use the original
  25% and 50% alarm floors. Rank with the paper's two-request
  projection. Report both top-ranked membership and recall at the
  true number of changed stages as diagnostics only.
* For each batch in pilot (3), confirmation (26) and assessment
  (20) collect the control and all single and paired edits, in
  fresh random order per batch. Also execute the triple during assessment. Use
  wall time for decisions, process CPU time in a separate diagnostic
  replay. The actual decision uses only the original pilot and
  preset 13 or 26 confirmation rows and its prescribed bindings,
  at most 80 executions after monitoring. Charge the complete dense
  experiment separately. Dense execution need not behave like
  measuring only necessary variants.
* Preserve the initial 20% saving requirement and 1.5 times limits.
  Report the full journey through alert, rank, proposal, confirmation
  and assessment on every transition. Check anchor and complete
  assignments including all eight deadline choices as well as the
  fixed-action comparison. Show assessments of all alternatives,
  including the known triple outside the search budget. Use
  majority voting at 11/20 per condition for that assessment.
  No statement about the original fault labels follows from time
  savings. No automatic deployment or edits to production inputs.

## Linked results

The [unchanged decision logic](../scripts/self_study.py) followed
all eight transitions through 672 requests and 3,184 executions.
Every matched request preserved the **output digests** of the
unmodified installed path, including weight selection and skipped
events. This allows a skip in both arms. Over executions, 391
validation and 410 test event instances were skipped in ranking.
The lagged step skipped 410 test event instances. Requests used
178 distinct weight signatures. The cost of all measured executions
summed to 2,243 s elapsed and 1,660 s of process CPU. The host ran
other bounded experiments concurrently. Wall time matters here
even where CPU time tells a different story.

A, B and C denote PyRCA ranking, grid search and lagged analysis.
Delay counts deployed requests through the first alarm, starting at
one. Order lists all three projected stages. Time is the assessment
median in milliseconds, split by installed path and restoring all
fast paths. Y in a decision column means confirmation succeeded,
with the second letter indicating assessment support. A dash means
no decision reached confirmation. The last column requires all
eight choices of protected stages.

| Slower paths | Delay | Order | Installed / all fast | Proposal | All protected | Whole rule |
| --- | ---: | --- | ---: | --- | --- | --- |
| None | silent | | 422 / 473 | | – | – |
| A | 2 | ABC | 1,004 / 361 | A | YY | YY |
| B | 2 | BAC | 671 / 420 | B | YY | YY |
| AB | 2 | ABC | 1,512 / 433 | AB | YY | NN |
| C | 5 | CBA | 461 / 407 | AC | NN | NN |
| AC | 2 | ACB | 1,506 / 481 | A | YN | YN |
| BC | 2 | BCA | 660 / 368 | BC | YN | NN |
| ABC | 2 | ABC | 1,560 / 414 | | – | – |

The detector signaled on all seven controlled slowdowns. With the
true number of switches used only for scoring, the corresponding
prefix recovered every one of the 12 changed positions. Yet only
three proposals had subsequent support for the all-stage target.
Two also had support across all requirements. All six nominations
were constant across deadlines on elapsed time. An initial AC
proposal for C alone involved a no-op A. The pilot made no
proposal for ABC. There, among all seven alternatives, only the
triple had majority evidence for the all-stage target. The weakest
of its seven obligations had 18 votes.

AC is a useful counterexample. A alone met every timing condition
on 18 of 26 confirmation requests, exactly enough to issue it.
On assessment A passed the job-only target 19 times and the
all-stage target just seven times. The median lagged cost after A
was 134 ms against a 123 ms limit. The AC pair had at least 13 of
20 votes per obligation with all stages protected. We did not
substitute that pair. Retrospectively selecting on these 20 rows
would turn the assessment into another pilot.

Process CPU time gave four all-stage confirmations, three with
assessment support. The two varying nominations in this replay,
on AB and AC, both failed whole-rule confirmation. Two constant
rules were confirmed and supported. This experiment shows an
end-to-end implementation and failure modes. It gives no evidence
of better anomaly or root-cause predictions on AMTrace, of utility
under genuine traffic changes or of a varying rule improving this
particular application.

## Reproduction

Follow the [full-run comparison](legacy-speed.md) through the
legacy setup and the fast run, leaving all AMTrace inputs available.
The new runs refer to the committed full-run inventory in
`results/legacy-speed`. Choose one allowed CPU.

~~~sh
export MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
taskset -c 0 python scripts/self_trial.py --preflight
taskset -c 0 python scripts/self_trial.py
python scripts/self_study.py
~~~

To check the [stored records](../results/self) without PyRCA or
the AMTrace data, run the following in the ordinary project environment.

~~~sh
python scripts/self_study.py --out results/self --verify
python -m pytest tests/test_self*.py
~~~
