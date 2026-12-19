# Do we need the pilot at all?

This is an exploratory stress test after the mixed and linked trials,
including their confirmation and monitor outcomes. The mixed workloads
are almost perfectly separable. If diagnosis already gives a good
intervention, an additional experimental search may just waste time.
Substantial downstream effects in the linked workloads should challenge
a forecast based on changing one stage at a time.

## Nominate from the trace

Apply the combined two-reading trigger and the original projection ranking
to the same per-stage and whole-job contracts. Any direct nomination is
made **before** a single counterfactual observation. Each draws on the
two alarm readings and the 16 earlier baseline requests. Use the following
rules in addition to the original three-block pilot.

- First. Take the first projected worker.
- Threshold. Take the workers in the top two whose time per observed call
  exceeded 1.5 times the baseline median on both readings. Default to first.
- Substitute. For each alarm reading estimate a candidate's cost by
  replacing each restored slot's measured duration by the expected warm
  cost at the observed count. Leave all other slots unchanged. Test the
  declared target against each reading. Take the first qualifying candidate
  on **both** readings in the same size and rank order as the pilot. If
  the calculation finds none, abstain.
- Hybrid. Try that forecast and fall back to the ordinary pilot only where
  it found no candidate. Do not fall back after confirmation has started.

The forecast is a heuristic. Only observed executions can support a claim.
No forecasted event contributes a vote. Always require the nested level
two threshold and the original output and behavior checks on measured
arms. Count early or missing alarms against every policy. A veto ends
the experiment.

## What the saved calls buy

Compare two settings. At matched confirmation horizons, use the very
same blocks and thresholds as the sized pilot method. At the original
budget of 80, use all saved executions that the power calculation can
take advantage of. For a direct nominee this allows 30 fresh blocks for
a singleton and 18 for a pair on mixed jobs, 18 for either on linked
jobs. Take the last n blocks of the chronological sequence. The standard
pilot still uses its own prespecified schedule. Run this comparison on
both contracts for mixed jobs and the original job target for linked
ones. Keep the two-stage boundary check. Use the identical 20 withheld
requests, include controls, report paired differences and leave-one-edit
or leave-one-task omissions. No timing is re-measured.

Finally replay the original nested pilot on all 43 earlier mixed monitor
and ranker settings. Evaluate every direct nomination at the fixed and
95th-percentile combined contract and combined CUSUM (95th percentile).
In the last comparison use the full saved budget. The first alarm must
be after deployment to be eligible. A two-reading forecast may therefore
use a pre-deployment reading if the alarm came on the first changed
request. The ranker is blind to the switch location. Report the number
of early alerts, timely alerts, held minimal actions, excessive, late
and invalid actions and required observations. Do not replace the
original detector with a winner from this replay.

## Results and interpretation

[Complete comparisons](../results/monitors/forecast.json). The table
holds the first trigger fixed and gives the direct methods their saved
budget. Each cell contains the number of minimal actions, excessive
actions and misses on the 20-request assessment, then executions.
Controls had no retained actions.

|Nomination|Mixed, per stage (336)|Mixed, job (336)|Linked, job (288)|
|---|---|---|---|
|Pilot|187 / 1 / 2 · 17,060|234 / 0 / 1 · 18,738|42 / 0 / 3 · 6,308|
|First|113 / 0 / 2 · 11,062|217 / 0 / 1 · 14,950|38 / 0 / 5 · 4,636|
|Threshold|199 / 1 / 3 · 15,964|145 / 1 / 0 · 15,024|34 / 0 / 5 · 4,540|
|Substitute|186 / 1 / 3 · 14,808|220 / 1 / 1 · 14,980|32 / 0 / 4 · 4,462|
|Hybrid|197 / 1 / 3 · 16,118|229 / 1 / 1 · 16,085|35 / 0 / 4 · 4,880|

In the mixed jobs, threshold gains 21 minimal actions over the pilot
and loses nine at the local contract. On the job contract it gains
five and loses 94. Repeating with the exact same confirmation blocks
as the pilot still yields 196 local and 144 job-level minimal outcomes.
Leaving out one of the eight historical edits at a time preserves the
two directions, an increase of 5–12 or a decrease of 51–59. At the
95th-percentile CUSUM trigger the local comparison is 186 versus 179
and the job comparison 143 versus 234. The hybrid matches 234 there,
including six different successes in either direction.

The first alarm can be an efficient selector if the rule used to
choose workers is close to the contract. A threshold on individual
health tends to include unnecessary work when only total latency
matters. It is also unreliable if a repair can shift time to another
stage. Linked jobs favor testing, but first alone recovered 38 versus
42 and omitting a workload family could overturn that difference.
These comparisons motivate a new experiment with unseen requests.
