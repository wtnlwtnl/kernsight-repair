# Does a failure on any one change predict the combination?

Exploratory supplement recorded 21 December 2026 UTC. We have seen the
original archive, the [opposite directions](../results/opposition_summary.csv),
the 24 source combinations in #165760 and some CI repetitions. The
published opposite-direction table already implies 211 increases with
no individual match, 298 non-flagged cells and 169 decreases with a
member increase. We have not yet run any subset measurement on the
three [four-member families](PLAN.md). Use those three to test what the
union of isolated failures implies off the observed endpoints.

## Interpretation

A natural rule predicts a failure on an input on subset S exactly if
any change in S fails on that input in isolation. This is a deliberately
simple model of a binary test outcome. It is motivated by batch testing
and the simulation of failures on specific tests after changes with
known regression labels. See Sect. VI.B of
[Sayedsalehi et al.](https://arxiv.org/abs/2604.00222) and the handling
of `regressors_by_sig` in `analysis/batch_testing/batch_strats.py`,
lines 1343–1369 of their [replication archive](https://doi.org/10.5281/zenodo.19355932).
That simulation also tracks previous test availability, discovery and
job scheduling. We do not reproduce a Mozilla policy or equate a Rust
flag with a confirmed bug. The hypothesis tested here belongs to this
study.

Under this rule a combination clears every target if and only if
it contains no individually failing change. Removing **all** members
that fail any target is then the unique minimum withdrawal. This differs
from displaying a minimum number of members to show every attainable
match. Two members that both fail the same key need one display but two
withdrawals. A key with no individual failure cannot fail on the whole
under this rule.

## Archive

Use every x86-64 key on the whole build in each of the 73 complete
positive-target panels. Tabulate both kinds of disagreement between
the whole and the logical OR of individual flags. Require common keys
on every variant for the main matrix. Also give bounds on disagreement
when any unavailable member result can be either sign. Keep observed
decreases separate. Summarize by key and by rollup. Repeat with 0.2%
and 0.5% floors applied on top of the service rule in both comparisons.
These are agreements between measurements. No label is ground truth
about a defect or an intervention.

## Rebuilds

For each of the three studies use all the original rising configurations.
Use the measured local medians, the original four tolerances around P,
the transferred limits, and the conservative comparison in
[the existing decision rules](../DECISIONS.md). Keep the 0.2% comparison
primary. Use the observed local measurements of P and each addition
alone. Before reading any interior outcomes, predict every combination
with two or three members and the full merge. Report each discrepancy
by direction, including apparent successes on all keys together that
hide individual disagreements. Evaluate the proposed unique minimum
against all observed minima and report if the whole itself already
meets the target. If the whole is already known to pass, leave it in
place. Otherwise test that proposed withdrawal even if the predicted
minimum is empty. Report whether it passes, including a check over the
observed ranges. No functional acceptance follows. These comparisons
require no new compilation and the three cases are the only units.

## Availability after scoring

The initial calculation found common measurements on just 14,100 of
52,478 whole-build configurations. Before interpreting that comparison,
check which member benchmarks were requested. We read the triage code
and examples for #165760, #162046 and #165244. The bot publishes a list
of benchmark names. Collect the list only for a member linked to a
specific rollup summary in [the existing audit](../context/DISPLAY.md).
Count keys by whether every member had a known list and whether all,
some or none of those lists contain the benchmark. A result from an
individual PR instead of the rollup thread may have no corresponding
list. Treat its scope as unknown. Check the later period separately.
No claim that a request identifies exactly which jobs ran.

## What the archive says

The Rust project's [selection code](https://github.com/rust-lang/rustc-perf/blob/ee091931ffa5a28947ea277053ad1545aaadad9e/site/src/github/triage.rs#L72-L116)
takes benchmark names from significant changes in either direction
and newly failing benchmarks. A [command handler](https://github.com/rust-lang/rustc-perf/blob/ee091931ffa5a28947ea277053ad1545aaadad9e/site/src/request_handlers/github.rs#L351-L434)
displays those names and passes them to the queue for the selected PRs.
The code describes one revision. To check what was actually announced
we also joined the [name lists](../context/lists.csv) back to the
specific result comments used in the summary replay. The join uses the
comment identifier, member number and digest of the original section.

Among 73 panels, 71 have lists for all members. Within each of those
panels all the lists agree. In the two others, at least one summary
came from an individual member PR. Among 52,478 x86-64 whole-merge keys
in all 73 panels we observe every member on just 14,100. Of 13,292 keys
with a benchmark listed for every member, 13,264 have common measurements,
including all 1,239 original rising flags in those 71 panels. Of 37,858
keys with an unlisted benchmark, none has common measurements. With
unknown scope, 836 of 1,328 keys are common, including all 31 other
rising flags. For instance [#165760](https://github.com/rust-lang/rust/pull/165760#issuecomment-6788189650)
lists 43 benchmarks. All 594 keys from those names have common support.
The other 137 do not. In the next week all 831 keys whose benchmark is
listed have common support, versus none of the other 2,817. See
[the totals](../results/lists_summary.csv) and
[panel results](../results/lists_panel.csv). This is selection at the
level of benchmark names even though comparison is by configuration.

Consider the [2 × 2 comparison](../results/binary_summary.csv) between
an increase on the whole build and the existence of an isolated increase,
conditional on common measurements. A decrease counts as no increase.

| Flag on W | At least one isolated flag up | No isolated flag up |
|---|---:|---:|
| Increase | 1,059 | 211 |
| No increase | 467 | 12,363 |

Among the 467 disagreements in the second row, W has no flag for 298
and a decrease for 169. The 678 disagreements are spread over 55 of
73 rollups. With a 0.2% floor there are 595 disagreements in 52 rollups,
and with 0.5% there are 222 in 25. These comparisons keep the original
73 panels and the common keys. On all 52,478 whole-build keys the number
of disagreements could be 678 to 39,056 if missing member flags can vary
freely. We cannot estimate the precision of the rule over the full suite
by ignoring this selection.

[Per-rollup table](../results/binary_batch.csv) ·
[Source](../src/binary_batch.py) · [Tests](../tests/test_binary_batch.py)
