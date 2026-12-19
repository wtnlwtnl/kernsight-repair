# When time moves between stages

This protocol is fixed before measuring any of these constructed pipelines.
It follows the [matched test](minimal.md), before seeing outcomes from the
mixed releases and new natural case series. The earlier timing studies put
independent routines in series. Here the output of the first stage is the
input to the second. Changing the first can move substantial work into or
out of the second. The goal is to test a rollback rule, without assuming
that a faster job must have accelerated every restored stage.

Each workload has two producers and two consumers. Each combination is
executable. Each measured call constructs a fresh request and discards all
state, including database handles. No artificial time penalty or sleep.
Only the complete logical output is compared. Intermediate representations
may differ. The workloads are designed probes of interactions and boundary
behavior. They are not mined bugs.

| Family | Producer versions | Consumer versions | Short / long requests |
|---|---|---|---|
| Range counts | Keep 2,048 values or sort them | Individual range scans with binary search if sorted, or a vectorized comparison | 2 / 32 ranges |
| Order totals | Populate an in-memory SQLite table of 2,048 orders, without or with an index | Per-key scalar queries or batched grouping | 2 / 48 keys |
| JSON summaries | Pass strings or parse 512 records with ten fields | One pass per requested column or row-wise fused totals | 1 / 9 fields |
| Adjacency | Pass 2,048 edges or build adjacency lists | Per-vertex lookup or one traversal for the requested vertices | 1 / 32 vertices |
| Compressed access | Compress 32 KiB of bytes as a single unit or in 2 KiB chunks | Decompress for each read or share decompressions across the batch | 1 / 24 offsets |
| Token counts | Normalize 2,048 tokens into a sequence or counts | Repeated lookup or one frequency table per batch | 1 / 32 queries |

## Design

Enumerate all four initial two-bit versions. A mixed deployment toggles both
bits. A control deploys distinct callable bindings with the same versions.
Use three request regimes, always short, always long, and a fresh fair coin
between the two per request. Each workload is a single job with one request
per phase. The number of internal queries is unmetered. The latter mixture
therefore challenges stable-reference assumptions. Within each of 72
family/version/regime groups, run four independent repetitions of the mixed
release and one unchanged control, 288 and 72 in total. Randomize the full
schedule with seed 539127. Do not exclude a release for getting faster,
failing to produce an alert or not admitting a useful intervention.

Collect three warmup calls, then all calls from the previous version until
a switch at a uniformly drawn index in [20,28], then 12 new calls. The
primary decision uses the fixed combined first-alarm clock and projected
ranking. A premature alarm cannot recover. Use the previous version on each
of the two slots in turn and together. More work by one stage can save
work downstream. **The declared objective is the job-level contract** with
strictly greater than 20% reduction and the absolute bound given by the
sum of the two warm limits. For sensitivity impose both individual limits
in the decision and assess against the same declared job-level objective.
Use the same 10 screen, 10 confirmation and 20 untouched requests. Archive all
four randomized versions even on abstentions and controls. Use the joint
decision for the physical dispatch switch, with the installed binding in
the confirmation arm. Replay comparators on the same observations. Abstain
or undo on failed checks with no next proposal.

## Boundary behavior

Matching ordinary outputs need not protect the newly installed behavior.
After performance confirmation check a separate, untimed boundary request
against the deployed version. Use even data and odd range endpoints in
ordinary requests, then exercise equality at the upper bound. The two range
consumers use different endpoint conventions. Exercise an edge from a
vertex to itself, excluded from ordinary graphs. The indexed graph producer
drops self-edges. Use a Unicode expansion of the German sharp s for token
counts after ordinary ASCII workloads. The producer versions differ on
lowercasing versus case folding. The other three families receive an
additional ordinary input. The installed convention is the oracle even in
the reverse direction. Boundary cases are intentionally constructed, not a
prevalence estimate. Withhold these outputs until after selection. Require
the same final veto for every policy. A method cannot use a boundary failure
to choose an alternate arm.

Report opportunities independently of the decision and how many are missed
by early or absent alarms. For all methods count switches, performance
confirmations, later vetoes, retained feasible and minimal actions, failures
on untouched requests and operational execution budget. Compare job-only to
stage-specific decisions and report retained outcomes that move time from
one stage into the other. For both measures report the recipe, family,
regime and controls separately. Describe empirical nonmonotonicity when an
assessed singleton meets the target but the pair does not, and substitutes
when both singletons meet it. Use output and majority timing feasibility
on the 20 requests, with and without the independent boundary veto. Do
not use either for decision making. No independent-project interpretation
of repetitions or causal interpretation of individual alarm scores.

## Results

[Complete records](../results/pipelines/pipelines.jsonl.gz),
[original policies](../results/pipelines/pipelines.json),
[split designs](../results/pipelines/pilot.json),
[nested policies](../results/pipelines/grades.json) and
[matched comparisons](../results/pipelines/family.json).

Of 288 changes, 212 had an eligible first alert and 35 a premature
alert. An assessment based on ordinary requests alone found a timing
opportunity in 122. Adding the boundary request reduced that to 78.
Of these 78, 22 never had an eligible alert. In 40 the pair failed while
some singleton qualified. In 15 both singletons qualified. Only three
needed the pair. The corresponding counts before the behavior check
were 45, 42 and 26. These categories overlap. On the 72 shams,
there were 15 premature and four post-switch alerts, no opportunities
and no retained actions under the sized nested rule.

The physical 9/10 joint screen and audit with the job objective retained
39 actions after 28 vetoes. Of these, 37 were minimal and two late.
Imposing stage limits during that decision yielded 14 minimal and one
late action against the same **job** objective. Screening on component
health can reject reasonable stage tradeoffs.

The sized nested replay nominated 110, confirmed 82 and lost 37 to
the separate behavior panel. All 45 retained actions were singletons.
The simultaneous control confirmed 83 and lost 38. The two methods kept
actions in exactly the same 45 episodes, including the same 42 with a
minimal outcome and the same three late. The split design required
6,308 execution observations versus 15,264. This comparison concerns
observation counts on recorded complete blocks. The median policy
retained 45 minimal, one excessive and seven late actions.

|Family / 48|Eligible trigger|Opportunity|Nested confirmation|Vetoes|Minimal|Late|
|---|---:|---:|---:|---:|---:|---:|
|Compressed access|17|21|14|0|14|0|
|Adjacency|42|5|17|14|3|0|
|JSON summaries|36|6|3|0|3|0|
|Order totals|30|17|7|0|6|1|
|Range counts|41|21|25|15|10|0|
|Token counts|46|8|16|8|6|2|

Boundary cases are constructed to challenge reuse. The veto rate must
not be interpreted as the prevalence of behavioral regression in software.
The absence of retained pairs also limits this benchmark's ability to
discriminate between stronger necessity statements.
