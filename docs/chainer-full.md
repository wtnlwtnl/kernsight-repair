# How far does the small-example repair transfer on the full command?

This second protocol is a response to a **known timeout**. It does
not replace or expand the shorter [trial](chainer.md). The parent
completed setup for 55,133 items in the unmodified Chainer 5.2.0
test tree. The regression commit did not finish within the fixed
450-second preflight budget, so that trial moved to a smaller
scope. We know that 42,660 items appear in the first such group.
Its installed check is still running. There are no measurements
of any proposed edits on Chainer yet.

## Why do another measurement?

A nested test group may respond differently to a repair than the
whole project. Full timing also tells us how severe the regression
is here. With an expensive command we can afford a small, explicit
transfer check on **all** the items. We already know which edit
the earlier generated unittest experiment recommended. Do not use
the eventual smaller-scope result to choose a patch. Do not change
the 450-second rule or reclaim the timed-out launch.

## Design fixed before full-length runs

Use the exact sandbox, source tree, binaries, command and validation
logic of the [shorter trial](chainer.md). One CPU throughout this
study. Launch the program afresh with a common Python hash seed
within each block, varying across blocks. Generate independent
permutations from seed 426604824.

1. Estimate reference limits on the previous version with 16
   separate launches as in the original design. Never use the
   feasibility runs, previous examples, or any installed measurements
   in these limits.
2. In **five** matched blocks, randomly permute all four bindings
   of the regression revision. Record all of them regardless of
   performance. Check whether **E alone**, which was retained on
   the [generated unittest example](fixture-index.md), meets the
   job and both stage goals on all five and retains all measured
   behavior. In particular require ordered fixture names, setup
   and teardown outcomes and item identity. Apply the earlier
   285-test and plugin checks to these same source digests.
3. As diagnostics record all times, job-only and individual
   deadlines, all valid miss and recovery counts for D, E and DE,
   and time around pytest.main. Check identical results for the
   unedited command against the reference excluding fixture names
   across the historical break. Distinguish the time to collect
   items from the time to complete setup-only processing. An
   appearance of all-five success for an unselected competitor is
   a descriptive check only. Do not promote a backup on failure.
4. Bound a single process at 3,600 seconds. Record censoring,
   without replacing missing times by the cutoff or crediting any
   hit or miss that requires them. A timed-out version is not
   launched again. Finish the other versions. Require all 16
   references and all five complete installed/E pairs to support
   the primary comparison. Stop on invalid parent or installed
   observations. Resume after external interruption from complete
   launches using the same schedule, programs and environment.

This small secondary panel does not measure a new detector, ranker
or pilot. No new data-dependent choice or formal population inference
is made here. Repeated setup runs can be serially dependent, even
when their order is randomized, and use the same upstream tests.
The total elapsed time and peak process memory include preflight
overheads where indicated. No test bodies are executed.

## Full suite results

The primary transfer check **failed**. E reduced the median of the
two-phase sum from 702.30 to 118.91 seconds. It met the relative
20% saving in every comparison but exceeded the 93.27 s job limit
in all five. Collection alone took 76.02 to 95.32 s under E,
above the 49.11 s collection limit. Its setup and teardown phase
always fit within 44.15 s. All 36 launches completed with identical
sets and order of 55,133 items, 55,133 successful setups and 55,133
successful teardowns. Each edit also preserved the observed ordered
fixture names of the installation. None of the Chainer test bodies ran.

|Revision|Runs|Collection|Setup and teardown|Sum|Around pytest.main|All targets|
|---|---:|---:|---:|---:|---:|---:|
|Prior|16|32.74|29.44|61.79|63.13|Reference|
|Installed|5|669.56|32.74|702.30|703.72|0/5|
|D|5|578.71|34.04|611.19|612.74|0/5|
|E, selected earlier|5|84.16|34.76|118.91|120.26|0/5|
|DE|5|34.12|36.29|71.12|72.60|5/5|

Times are seconds. Take medians separately on each quantity.
The total limit is 1.5 times the **sum of the two reference
medians**. The score uses the first two phases, and the time around
pytest.main is a diagnostic. Even the job limit alone separates
DE from both single edits on all five blocks. The pairing does
not change with the protected set here. The earlier small workload
favored E alone. This change of scope is an observation about
workload transfer and does not rescue the original transfer test.

The comparison consumed 8,834 seconds of summed process elapsed
time including launch overheads. Peak reported memory for one
measured child was 558,352 KiB. Container boundaries can prevent
parent resource statistics in the cost ledger from including those
children. Use the per-launch records for memory.

The [measurements](../results/full-setup/launches.jsonl) and
[analysis](../results/full-setup/study.json) can be rechecked
without downloading the runtime.

~~~sh
python scripts/full_setup.py --out results/full-setup --index results/index --verify
~~~

For fresh measurements prepare the [historical runtime](chainer.md).
Use `taskset -c 2 python scripts/full_setup.py` on a host with
that CPU or substitute another single available CPU. Specify
`--env`, `--data` and `--archive` when using other paths.
