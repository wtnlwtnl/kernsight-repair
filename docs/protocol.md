# Evaluation plan recorded before scoring the new systems

This local protocol is a timestamped design note, not an external registration.
The original README, aggregate statistics, data schemas and injection schedules are known.
Changes after the first evaluations must be disclosed, with any exploratory results labelled.

## Question and scope

When are the symptoms sufficient to justify a reversible performance repair?
Evaluate three distinct claims. Do not multiply rates across unrelated datasets.
The process that scores an alarm sees only metric prefixes. Ground truth times,
service names and action outcomes belong to separate evaluators.

1. On AMTrace, do past-only local contrasts improve detection of new events and
   end-to-end root metric yield over the shipped static detector? Use all original
   node splits. Report the shipped overlap metric for replication but use one-to-one
   event matching for comparisons. Count an alarm only if issued during a labelled
   span, with one credit per event, unmatched alarms as false positives and all
   reference events in the denominator. Include the 1-minute subset and a sensitivity
   analysis on primary and primary_weighted events. Include all events for the primary
   analysis. Weak labels can establish agreement only. Never use label-derived
   scores, event edges, IDs or splits as numerical inputs.
2. On the 735 RCAEval cases, does diagnosis survive deployment to a different
   application? Use leave-one-system-out across OB, SS and TT. Train and calibrate
   only on the other two applications, keeping repetitions of the same
   (dataset, service, fault) together. Do not infer an onset from recording length,
   absolute time, file names, fault identifiers or the injection schedule. No target
   system training. Use 5-second trailing blocks, 180 seconds of initial reference
   and stop at the first alarm. Require a decision within 120 seconds of injection.
   A premature alarm, a miss and an incorrect service each score zero for the
   primary end-to-end top-1 result. Report premature alarms and delays separately.
   Also score rankings at a common alarm and with known injection for diagnosis
   only. Calibrate the nominal per-record false-alert target at 10% on independent
   normal prefixes. This is an operating target, not a guarantee under domain shift.
   Compare statistical baselines, a supervised static model and multiscale features.
   Report per-system and per-suite results. Treat RE3 code defects separately.
3. Measure repair on live, process-local workloads only. Keep hidden the injected
   fault identity, its schedule and outcome. Compare blindly applying the first
   recommendation, accepting recovery after a probe, and checking the effect
   against an interleaved untreated replay with an output-invariance check.
   Include nonrepairable and spontaneously recovering controls, multiple possible
   edits, and a rollback path. Report false acceptance, repair yield over all
   repairable trials, abstention, verification cost and regression on independent
   post-decision work. Do not infer repair success from simulated or observational
   reset of metrics. Trials whose controls recover are not examples of repair.

Use paired resampling of nodes in AMTrace and of fault families within applications
in RCAEval. Use paired comparisons within the same measured repair episode.
Report coverage alongside any conditional accuracy. No guarantee of production
recovery or of generalization to unseen systems follows from these experiments.

## Exploratory follow-up after inspecting the first external results

The frozen initial results at ba337ff show that 187 of 194 early alarms for the
peer model come from Train Ticket. A clipped peak baseline has a calibration
threshold at the clip bound and fires zero times. This motivates the following
secondary analyses. They are exploratory on RCAEval, including under unchanged
held-out splits. They do not replace or retroactively tune the original results.

* Replace absolute resource levels by within-stream log ratios and compare a
  candidate with previous extremes and its peers. Use positive unit floors so that
  a zero baseline is finite. Compare with the same canonicalization given to
  a Page CUSUM, a standardized peak, a rolling robust score, an unsupervised
  multiscale scan and a level-free single-window learner. Compare every method
  at the same source-calibrated false-alert targets.
* Evaluate a deployment with separately available normal recordings of the
  target application. For each test group the calibration normals must come from
  disjoint fault families, and are never used to refit the model. Keep this
  separate from the cold-start deployment. It is a retrospective sensitivity
  analysis, not a chronological rollout.
* Isolate the extra contribution of robust history in AMTrace. Reuse seed, alarms
  and rankers from the first run for fixed-interval checks.
