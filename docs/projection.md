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
