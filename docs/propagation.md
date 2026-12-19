# Localising a service when delays propagate

## Status and scope

After seeing our earlier detection and localisation results we read Fang et al.,
[FSE 2026](https://doi.org/10.1145/3797100), in the
[authors' accepted-paper artifact](https://doi.org/10.5281/zenodo.19522409).
Their preliminary study finds that simple rules can compete on existing
benchmarks. They collect Train Ticket telemetry under harder propagation
patterns and validate user-visible impact. We use the
[extended archive](https://doi.org/10.5281/zenodo.17105974), not the ten-case
review sample. This document precedes fitting or scoring on these files.
We have inspected archive headers, a few injection labels and measurement
schemas. In the first normal trace many child spans extend outside the
parent's wall-clock interval across services. We do not synchronise clocks
by aligning them to a fault or subtract cross-machine instants for latency.

The primary question is whether separating observed waiting from local
time changes **which service is identified at the first alarm**, relative
to using the same signals without trace links. This is a new study motivated
by the weakness of transferred rankings on Nezha network incidents. Its
candidate labels, calendar, observability and selection criteria differ
from those of RCAEval. Report this separately. Do not compare percentages
with the published methods using a supplied incident interval. In particular,
this archive was selected for user-facing impact. It cannot measure the
prevalence of healthy deployments or population false-positive risk.

## Input and observation clock

- Recombine the two shards per telemetry source. Do not expose filenames,
  shard membership, fault times, task labels, identifiers of services or
  their numerical order as predictive features. Never open precomputed
  analysis, graph, conclusion or issue files. Only service keys for
  grouping and span IDs for joining are used. Ignore logs except counts
  and error keyword matches.
- Start at the first metric timestamp rounded down to the second. Use
  nonoverlapping 10 s bins timestamped at their right boundary. Use the
  first 12 bins for reference and freeze the candidate roster to services
  observed then. Stream for at most 40 bins. Missing metrics carry forward
  within a recording, zero until first available. Count metric presence.
  When no span or log arrives in a bin, report zero for its summaries.
- A span becomes observable at start plus duration. Use the later of the
  two recorded completion times for an edge. Assume zero export latency
  in this offline event-time replay. Include no child finishing after its
  parent's observed end in a local duration adjustment. Do not assume
  availability at span start, or impute a missing response from a later file.
- Keep every case. Use start_time in injection.json as the evaluation
  origin, check discrepancies with the recorded split, and use the labelled
  service set as alternative correct answers. Missing labelled candidates
  cannot receive credit. Document incompatibilities. Cap the first-decision
  budget at 120 s from injection, endpoints inclusive. A premature alarm
  terminates the trial with no credit. No retry after a wrong first rank.
  Use expected credit under uniform tie breaking. Report yield among
  all cases, conditional accuracy, early, timely and missed decisions.

## Signals

**Resource and log view (M).** Pod CPU in millicores, working memory in MiB,
container readiness and restart counters, CPU sample count, total log count
and count matching error, fail, exception, timeout or refused without case
sensitivity. Summarise gauges by their within-bin means, readiness by minimum
and restarts by maximum.

**Unlinked view (F).** Add server and outgoing HTTP client request counts,
mean, 90th percentile and maximum duration in ms, and error counts. A span
fails on error status or an HTTP status of at least 400. Each span is
assigned to its reporting service.

**Decomposed view (D).** Add three sets of complementary observations.

1. For each incoming server span, walk parent links from locally issued
   HTTP clients to their enclosing server on the same trace and service.
   Subtract the length of the **union** of these client intervals. Nested
   or concurrent calls must not be counted twice. Apply the same duration
   summaries to remaining time. Also count failed server invocations
   without a failed outgoing client. This proxy still includes untraced
   waits and local database access.
2. Match each remote server to its caller via trace and parent IDs.
   For each edge take the positive part of caller duration minus server
   duration. This elapsed-time difference needs no subtraction of remote
   timestamps. It may include queueing, network or instrumentation costs.
   Summarise its distribution on the sender and on the receiver, including
   counts. Use only matched pairs. A proxy can itself report a server span.
3. Count disagreements in the two directions of error propagation at the
   endpoints. A missing link does not certify a failure. No service label
   is required to compute any of these signals.

## Training, decisions and controls

Transform nonnegative observations with log(1+x). For each channel use
the difference from its mean over the first 12 bins and the standardised
latest change against the preceding 12 bins. Add 3- and 6-bin shifts, each
against its own preceding 12 available bins, and their signed intersection
with the 1-bin contrast. The scale floor is 0.1 transformed units. D1 uses
only the first two features per channel on the same linked inputs. Use the
same training rows and histograms for the shared inputs of M, F, D1 and D.
Fit a histogram gradient boosted classifier independently per view with
64 iterations, 15 leaves, 50 samples per leaf, L2 penalty 1, learning rate
0.1, no early stopping, seed 9712. A training service and bin is positive
if it is labelled and within the 120 s response horizon. Use bins after
warmup up to this horizon. Sample one quarter of negatives by a shared
seeded random mask and balance total positive and negative weight.

Compare with the largest unlinked server p90, a peak absolute standardised
change, a two-sided Page CUSUM with drift 0.5, and a one-sided robust IQR
maximum over three recent bins. Use the full D raw channels for all three
statistical methods, the initial reference for Page and IQR and the D
short-horizon change for the peak. Use an IQR denominator of one when
constant. These are controls, not claims of reproducing another system.
For each detector require two consecutive high scores **at the same service**.
Calibrate the maximum of these minima over pre-injection bins per calibration
case using the upper order statistic in the RCAEval experiment, with strict
exceedance. Use a nominal 10% early rate, plus 5% and 20% as sensitivity
checks. At the alarm rank by the current score. In addition compare all
rankings at D's first alarm, including a uniform candidate, and at the last
observation by the end of the true 120 s horizon. Only the latter has known
timing and cannot be used for the first-decision claim.

## Splits and inference

Group complete fault_type IDs. Shuffle sorted unique IDs with NumPy
default_rng(9712), and split into five groups of nearly equal numbers of
types. Rotate the test group, using the successor for calibration and the
other three groups for training. Report fold sizes. This measures transfer
to held-out type IDs, not to another system or necessarily another fault
family. Related mechanisms, templates and clock periods can recur across
groups. Additionally use a chronological 50/20/30 split, purging training
and calibration cases whose end overlaps the next period. This stricter
time experiment allows recurrence of fault types and may change the test mix.

Report paired differences D minus F and D minus D1, both with each model's
own detector and on D's common first alarms. Include a type-clustered
bootstrap on events for the grouped experiment, macro averages, per-type
counts and the chronological check. The five fits share data and the
calendar has overlapping deployments. Intervals are descriptive. Do not
tune a new rule on test predictions or interpret a successful diagnosis
as evidence that a rollback will work. Any new analysis after seeing
the scores is exploratory.

### Additional outcome fixed after examining the review sample metadata

Some reviewed faults annotate a pair of services. A hit on either endpoint
may leave the other unranked. Also report the fraction with the entire pair
in the first two positions (expected credit over ties), with all two-service
records in the denominator. Treat this as coverage of annotations. Two
endpoint labels need not imply two separate software defects. Record how
many labelled services are absent from the warm candidate roster.

## Archive audit and amendment before model fitting

The downloaded snapshot matches the published MD5. Preparation stopped at
the expected-count assertion. An independent GNU tar listing has 21,413
entries in 1,422 distinct directories, each with all eight inputs. The
SHA-256 set of the directory names exactly matches our extractor. We cannot
reconcile this with 1,430 configurations reported in section 6.1.1 of the
accepted paper. We make no claim about which eight, if any, are unavailable.
All ten review-sample measurement arrays are already present. Do not append
them. We corrected the expected archive count and rechecked each cached
record against the same bytes and extractor before resuming.

One recording has only 60 seconds before injection and 60 after. Its only
12 CPU bins are exhausted during warm-up. For every method retain this
recording in the held-out count with zero credit, including at known time.
Do not train or calibrate on it. The general rule requires an opportunity for
a two-bin decision strictly before onset, and coverage through the fixed
120-second endpoint. Apply this rule to the evaluator and learning partitions
only. Use no padding after the actual data to earn credit. With this amendment
the main comparison includes all 1,422 recordings and 25 types.

The archive also has 83 marker files called `.invalid` (one belongs to
the short recording). The platform zip at the same DOI checks a larger file
set than the one distributed in this tarball. For example, its validator in
`src/rcabench_platform/v2/datasets/rcabench.py` expects `k8s.json` and two
trace-index files that are absent from every directory here. The reason for
individual flags is unknown. Keep all cases, report a second result for
test recordings without flags, and test refitting on the reduced set.
Neither the flags nor archive positions are predictor inputs.

## Observed first alarms

Across the full recordings 38,123,012 of 49,043,175 matched remote edges
were not nested in the caller's recorded time interval. This motivates
avoiding a cross-host subtraction. No single explanation of clock offsets,
instrumentation or concurrency can be identified from this statistic.
Of 1,422 recordings 1,053 have two annotated services. All 2,475 service
labels were on the frozen rosters.

| Experiment at the nominal 10% early level | Cases | F first hit | D first hit | Difference |
|---|---:|---:|---:|---:|
| Held-out type IDs | 1,422 | 45.64% | 51.41% | +5.77 pp |
| Later records | 427 | 45.55% | 52.46% | +6.91 pp |
| Unmarked test records, original models | 1,339 | 46.00% | 51.61% | +5.60 pp |
| Unmarked later records, original models | 414 | 45.77% | 51.93% | +6.16 pp |
| Refit and repartition without markers | 1,339 | 45.41% | 52.35% | +6.95 pp |
| Refit and repartition, later records | 402 | 47.51% | 51.74% | +4.23 pp |

On held-out types, D gains on 188 and loses on 106 recordings against F.
The paired type bootstrap interval is +0.88 to +9.68 points for the
event-weighted difference. Twelve types improve, six decline and seven
tie. Giving each type equal weight reduces the difference to about 2.2
points. At D's common first alarm D minus F is +5.45 points. D1 is a
useful counterexample. D1 scores about 70.3% at known event deadlines
and only 23.3% on its own first alarms. D minus D1 becomes slightly
negative under common alarms. This is evidence that timing matters.

The [primary results](../results/propagation/propagation.json),
[header checks](../results/propagation/headers.json),
[same-model sensitivity](../results/propagation/audit.json) and
[refit](../results/unmarked/propagation.json) include all denominators and
tie-weighted credit. The [time-boundary analysis](clock.md) addresses the
unusual concentration of alarms at the start of an injection. RCA here
predicts annotated services in a laboratory benchmark. No training label
or observed action establishes that reverting them changes a symptom.
