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

## Fresh measurements

All 2,624 isolated launches completed in the specified order.
The trial took 4,766 s on one logical CPU. Test identities,
outputs and the global guards passed. Each row below uses
160 blocks. The last column is the smallest count across
all required hits and valid misses of the frozen switch.
The PV hit at both limits implies its hit at execution alone.
A miss at execution alone implies a miss at both.

|Package|Phase|P job|P collection|P execution|PV both|P misses execution|V misses execution|Minimum|
|---|---|---:|---:|---:|---:|---:|---:|---:|
|flake8-import-order|Confirm|64|64|56|37|104|155|37|
|flake8-import-order|Assess|59|59|58|57|102|153|57|
|keyrings-alt|Confirm|16|16|3|33|157|159|16|
|keyrings-alt|Assess|38|38|6|54|154|158|38|

**Neither switch passed.** The cutoffs were 93 then 81.
Neither constant action passed on both panels either. Adding
execution to P's job check removed 8 then 1 hits on the first
package, 13 then 32 on the second. On keyrings-alt the larger
action met the job target on 91 assessment blocks but met both
limits on only 54. A difference between goals can be real in
these observations without justifying a particular switch.

### Stability

Replacing each limit with 1.5 times its local prior median
changed only one of the six final verdicts. For keyrings-alt
the fixed PV rule now passed with minimum counts 104 and 85.
Even with this adjustment the switch failed at 56 and 75.
The frozen limits were 474.8 and 264.6 ms. In confirmation
they would have been 724.2 and 452.3 ms with local calibration,
then 610.4 and 375.5 ms in assessment. On flake8-import-order
the corresponding pairs were (567.3,981.5), (652.8,1094.3)
and (549.0,953.4) ms. All verdicts there remained negative.

|Package|Phase|PV hits with both limits by blocks of 40|Lag-one correlation of installed totals|Shared CPU periods throttled / observed|
|---|---|---|---:|---:|
|flake8-import-order|Confirm|7, 6, 8, 16|0.633|13,303/14,171|
|flake8-import-order|Assess|14, 12, 15, 16|0.515|10,629/12,582|
|keyrings-alt|Confirm|13, 3, 1, 16|0.526|10,367/11,032|
|keyrings-alt|Assess|9, 14, 25, 6|0.489|8,289/9,782|

The counters cover the whole shared cgroup while each session
is active, including other experiments. They are not estimates
of CPU time lost by pytest. Serial dependence makes the iid
calibration doubtful here. This study supplies evidence against
transporting the earlier descriptive switch to fresh conditions.
There is no claim that a negative verdict proves no speedup.

~~~sh
python scripts/downstream_study.py --out results/downstream --root results --verify
python -m pytest tests/test_downstream.py
~~~

For a fresh campaign set up the [original package environments](fedora.md).
Use one free CPU. The second command reads the new measurements and
the archived qualification and guard records.

~~~sh
taskset -c 1 python scripts/sandbox_series.py scripts/downstream_trial.py
python scripts/downstream_study.py
~~~

