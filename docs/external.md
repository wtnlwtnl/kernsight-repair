# External checks after the first experiments

This secondary plan follows inspection of RCAEval and the schemas, clocks,
root dictionaries and fault counts of the two studies below. No scores from
these external files have been computed when fixing the following protocol.

## Transfer from RCAEval to Nezha

Source [IntelligentDDS/Nezha](https://github.com/IntelligentDDS/Nezha/tree/d8140101fdb4e7dfb60d3ef9f64706f382b68470/rca_data),
ESEC/FSE 2023. Include all four days, the 101 injections in the JSON lists
and every available minute of pod measurements, including off-incident time.
Do not read derived event graphs, log templates, thresholds or traces.
The paper uses multimodal inputs and known incidents. Our transfer test has
different information and cannot be compared with its published ranking.

* Align pod reports by sample order within day. Check simultaneity (within
  five seconds) and timestamp each observation at the **last** pod report.
  Use the human-readable UTC clock fields Time and inject_time. One 2022-08-22
  pod has 1,209 numeric timestamps offset by 200 million seconds. 24 of 28
  injections on 2023-01-29 disagree with the text by about eight hours.
  Preserve a count of mismatches. Also score the later test days using
  unmodified numeric injection timestamps at frozen thresholds.
* Use only CPU millicores, memory MiB, server latency P90 and workload.
  No invented measurements. Missing channels are zero in the RCAEval layout.
  Apply models from the fold that excluded **the same application**. Thus
  Online Boutique never trains on Online Boutique, and similarly Train Ticket.
  Keep the original 36-sample context and two-output persistence in units of
  measurements. Here a sample is approximately one minute. No resampling of a
  minute into simulated seconds. No assumption of a fault-free startup.
* Keep the first day per application for retrospective **threshold** selection
  only. Choose among 100 pooled score quantiles and the no-alarm option to
  maximize strict F1. Compare with original source thresholds, unmodified.
  No fitting on either test day. Alert on entering a high run with a
  three-sample suppression interval. Credit the first alarm from injection up
  to 180 seconds exclusive, matching the stated three-minute fault duration.
  All events count, including those missed during startup. Include all alarms.
  The two later days contain 49 events. The small sample and clock conflicts
  limit interpretation. Report each application, including negative transfer.

## Chronological monitoring in DejaVu

Source [Li et al.](https://doi.org/10.1145/3540250.3549092),
[Zenodo record 6955909](https://doi.org/10.5281/zenodo.6955909), CC BY 4.0.
Use all four non-Train-Ticket datasets (A1, A2, B, C), avoiding another
evaluation of that same application. Use the raw metrics, static graph node
to sensor mapping and fault records only. Ignore normalized metrics, pickles,
KPI descriptions and cause-specific edges. Do not pool overlapping time from
A1 and A2 into training for one another. The C timeline is a set of regularly
spaced fault windows. Describe its results separately from continuous time.

For each file separately order observations by timestamp, reserve the first
half for fitting, the following quarter for alarm threshold selection and the last
quarter for testing. Reset history across gaps over a minute. Use only previously
available rows as context. The primary positive window is the first 120 seconds
after the annotated start, inclusive of the two endpoints. Do not assume a
documented recovery time. Assign a single credit for matching any labelled
root at the first matched alarm. Compare current normalized changes against a
candidate-level classifier using the same sensors at several scales. Add
untrained baselines. Use the validation F1 rule above for every method.
Report case counts, strict F1, conditional and all-event root yield. A small
cohort with one timestamp cut is an external stress check. These figures
cannot be interpreted as a reproduction of the original authors' classifier.

## A follow-up diagnostic with known incident timing

The previous runs showed that the transferred model's top service was wrong
on many delay faults. Even with known windows, the true pod's server P90 was
never above the prior six-sample maximum in the 12 Train Ticket network
episodes with an armed monitor. This motivates a different sensor. The next
experiment is exploratory. We have inspected the trace schema and its clock
coverage, not the results of this trace method.

Nezha includes 303 selected minute files, three per injection. **Their very
availability reveals incident timing.** Never feed the files or their presence
to a detector. Use exact text injection times here. Compare ranks on the same
partially covered window from 60 seconds before to 120 seconds after the start.
Tabulate all 101 events and the previously designated later days separately.
Use all candidate pods and uniform tie credit. No search over individual names.

For every cross-pod edge with a single child at the caller span, measure
the nonnegative difference between its elapsed time and the child's elapsed
time. Compare the median residual after injection with the median beforehand.
Require three samples in each period and weight support up to 20 calls per
side. Fit a nonnegative constant extra cost on the incident edges of each
possible single faulty endpoint. Use the square root of the reduction in
weighted squared error for ranking. The remaining edges have zero predicted
shift. A leaf with only one observed edge can be ambiguous. Contrast inbound
and outbound residual-only assignment, and the unadjusted span time shift of
individual operations. This held-window diagnostic can test localization,
never detection, repair benefit, causal identifiability or deployment safety.
