# Replaying published performance changes

This supplementary test transfers a fixed paired verification rule to code changes
from real repositories. It cannot measure automatic patch generation. It is a
function-level adaptation, not an execution of the GSO leaderboard harness.

We identified eight cases in the [GSO index](https://huggingface.co/datasets/gso-bench/gso/tree/c2e4f1a58427cccd15e0e542f136bd204fb19284)
with a local CPU workload and a Python routine that can be extracted without
building a C/C++ extension per revision. This is a purposive sample. The list,
first-parent SHAs and file hashes were fixed before timing. No cases will be
removed based on speedup. Use the same installed libraries for the unmodified
routine bodies, no file-level initialization, decorators or process-global patches.
Report compatibility bindings and distinguish an unsuitable / failed replay from
a correct but unhelpful edit. Original repositories retain their own licences.

For each revision pair use distinct reproducible inputs on the performance path.
The decision sees ten randomized timing pairs. A second independent set of ten
pairs checks repeatability. Mark output changes, abstentions, time savings and
whether a fresh sample agrees. An unchanged-code A/A control for the same
operation probes false acceptance. The absolute health target for these isolated
edits is derived from separate reference calls to the slow version. This measures
patch screening, separately from incident detection and end-to-end recovery.
Do not count calls, repetitions or two runs of one PR as independent patches.
