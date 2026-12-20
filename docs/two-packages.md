# Can the two downstream pair proposals be replicated?

## Selection and prior information

This follow-up uses all and only downstream packages whose pilot
nominated two edits in the [32-package study](fedora.md). The sample
is keyrings-alt and flake8-import-order. Neither passed the 12/16
confirmation then. On the last 20 blocks of keyrings-alt, P met the
job target 11 times but met both stage limits only nine times.
PV reached 17 on both. On flake8-import-order, P had ten all-stage
hits and PV seven. We know these outcomes. They suggest a rule
worth testing on fresh measurements. This does not reopen either
original decision or turn those assessment inputs into new evidence.

## A new hypothesis

On each package fix the following four choices, in bit-mask order
(no local deadline, collection, execution, both).

|Protected|Choice|Positive evidence required|
|---|---|---|
|Job only|P|P hits|
|Collection|P|P hits|
|Execution|PV|PV hits and each of P and V misses|
|Both stages|PV|PV hits and each of P and V misses|

Here P reuses paths while checking live membership and V checks
prefixes for symlinks before using an absolute key. Preserve the
installation and exact job and stage limits of the first study.
Keep the original over 20% savings requirement. Retain the original
test identities, global lookup, manager retention and live-file guards,
including directory link changes. Never use a wrong result as a miss.
Do not use static D, repair other files or change these choices.

## Collect new evidence

* On one pinned CPU, alternate the packages in 320 blocks. For each
  block shuffle the order of packages and independently shuffle the
  four bindings (installed, P, V and PV) within each. Use Python
  3.12 and a common Random(94782023) stream. Precede the first
  and the 161st block with 16 previous-version invocations per
  package. Shuffle the two package names per prior round using the
  same stream. All processes start afresh in the original sandbox.
  Retain the 90-second ceiling and hash seed of the original study.
  The prior measurements diagnose drift and cannot set primary limits.
* Primary outcome per package is the above complete rule, requiring
  all listed conditions on the first 160 blocks at 93 votes each
  and then on the last 160 at 81 each. The exact upper tail at
  93 of 160 fair flips is 0.023884 rounded. Under independent and
  identically distributed rows within each confirmation with frozen
  targets, the union bound across both packages is below 0.05.
  A completed but incorrect action invalidates that action. An
  invalid control or incomplete block rules out that panel. Never
  substitute a session. A restart may continue at an unstarted
  launch with identical setup. Report interrupted attempts.
* Also show separate contrasts and the same four choices judged
  at stage limits 1.5 times the medians of each fresh set of
  previous-version invocations. Consider P alone and PV alone on
  all masks at both sets of limits. Recompute the
  hits lost or gained by adding execution to the bare job test
  for P as raw paired counts with the actual denominators. These
  are diagnostic comparisons only. Inspect trends by chronological
  group of 40, reporting temporal dependence and host throttling
  when available. Use neither comparison to replace the primary.
* This is a within-machine replication on repeated requests for a
  single pytest regression. The trials can document instability
  and rejected hypotheses. The package versions, hardware,
  tests and settings limit generalization. This is not a new
  blind trial of candidate selection, diagnosis or detection.
