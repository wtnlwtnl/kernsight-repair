# Local startup and exercise cost

Measure three different things separately. Reading a previously
recorded decision exercises the policy. Starting an example also
uses SQLite and real inputs. Running a historical project may require
its own interpreter or compiler and data. This experiment covers
the first two activities only.

## Design before the rewrite

The local receipt reader and order example currently import
array and dataframe libraries to compute 16-row medians, channel
thresholds and two-row projections. Replace this path with the
standard library, sharing the existing pilot, voting, pruning and
explanation code. Keep the numerical contract and the upstream
research functions unchanged. The old version is
`f119b64b6419379fc712c621c0280279477ba2b9`. Test every saved local
receipt and compare the two alarms on additional integer traces.
Keep the scripts that perform the experiments separate from their
comparison.

1. Use one Linux CPU, the same CPython 3.12 environment and fresh
   interpreters. Compare the old package in a clean copy against
   running the new package in a clean copy with the site directory
   disabled. In a third arm use the new standalone ZIP with `-I -S`.
   Disable bytecode writes, use no existing bytecode, set numerical
   library threads to one. Time full commands from the parent and
   use wait4 on each child to record CPU time and peak individual RSS.
2. Read `examples/lab/receipt.json` with all stages and an explanation.
   Read `ordered.json` with returns protected. Compare the resulting
   JSON with the corresponding old answer. For the third task run
   a fresh local `lab --prune --protect returns` at the default seed.
   Persist the output in a new file and replay it in the current
   version. Repeatability refers to replaying a record. Independent
   live timings can produce different answers.
3. Use the six possible orders of the three implementations twice
   for each task. Shuffle the 36 blocks and run all three variants
   in a block consecutively. Seed 426701. Include startup and all
   failures. Do not drop the first run. Report medians and extrema,
   including disagreement on live decisions. Neither wall times
   under concurrent CPU load nor these controls estimate the effect
   on another machine. The timing of a ZIP includes decompression.
4. As a separate census on a single core, measure one fresh
   isolated invocation of the standard-library recount on 1,128
   trials and one redraw of the eight main figures and two tables
   with the project's Python dependencies. These do not execute the
   upstream programs or retrain any model. No GPU is used.

## Observations on the shared machine

We ran the commands once on CPython 3.12.14, Linux on an AMD EPYC
9V74, with affinity to CPU 1. Other work used this machine and this
CPU. Every child exited successfully. Entries are medians over 12 new
processes, followed for elapsed time by the observed range. A process
uses the usual site packages in the old version, `-S` on the new
sources and `-I -S` on the standalone archive. The distributions
describe these invocation methods. They do not isolate any library's
individual import cost.

|Task|Invocation|Wall ms (min to max)|CPU ms|Peak MiB|
|---|---|---:|---:|---:|
|Explain saved choice|Old|1460 (939–1768)|851|100.8|
||Standard|253 (203–504)|154|15.4|
||ZIP|252 (225–325)|151|15.0|
|Read ordered choice|Old|1293 (942–1711)|768|100.6|
||Standard|273 (226–323)|157|15.4|
||ZIP|221 (186–297)|137|15.0|
|New SQLite run|Old|2364 (1837–3302)|1404|119.1|
||Standard|1343 (678–1810)|751|36.1|
||ZIP|1234 (713–2003)|714|34.7|

In the two read-only comparisons all 24 blocks yielded identical
answers across the three methods. Separately the scalar and array
alarm paths matched exactly on 1,024 short traces of 2 to 64 stages,
including ties, silence, threshold cases and sustained shifts. The
check compares the consumed prefix, reference limits, projections,
rank and first signal. Timing inputs here are positive integers.
The scalar path uses an accurate sum of reference medians. At the
extreme of the admitted range, a total of medians exceeding
2^52 nanoseconds need not round like an array reduction.
This test is evidence on the recorded and generated inputs.

The new SQLite trials produced different answers in **eight** of
12 blocks. Every such block included an alarm before the 25th
observation, when the old snapshot was still active. There were
three early stops for each implementation. Of nine later alarms
per implementation, two of the old runs supported only the
all-deadlines anchor, which does not cover the returns-only question.
The other seven old and all nine later alarms of each new method
produced the pair. Each of the 25 issued pairs passed the additional
disposable check. Every run restored the binding and agreed with
replay of its own measurements. The disagreement count compares
status and recommendation, with no conditioning on a timely alarm.

The median sum of recorded monitoring and intervention query times
was 398, 429 and 423 ms respectively, including early stops. This
omits building the data and extra checks. Shorter command time
does not demonstrate faster SQL. The implementation changes primarily
affect startup and dependencies. Host scheduling and cache conditions
could affect both the measurements and the number of calls made.

The isolated recount took 5.79 s elapsed and 3.67 s CPU at 17.9 MiB.
The redraw took 7.39 s elapsed and 4.69 s CPU at 166.8 MiB. These
are single invocations with their inputs present. Dependency setup,
downloading raw data, training and compilation are outside the times.

## Reproduction

The [archive](../results/lab-cost/) retains all 110 process records
and the 36 live receipts. On Linux or macOS with a standard CPython
installation, check the schedule, numerical summaries and every
live replay without the old checkout or lab dependencies.

~~~sh
python -I -S scripts/lab_cost.py --out results/lab-cost --verify
python -I -S scripts/lab_pack.py --verify
~~~

To time the comparison, use the full repository including the baseline
commit, the research environment described in [the full guide](reproduce.md),
a writable temporary directory and Linux. Replace 1 with a free CPU.
A fresh result path must not already exist.

~~~sh
taskset -c 1 python scripts/lab_cost.py --out runs/my-lab-cost
python -m pytest tests/test_portable_lab.py
~~~

Relevant source revisions are 68a0cfe (protocol), 7f5fee4 (commands and
measurements) and 81b800d (direct numerical checks). The three-variant
experiment concerns one example only.

The [selectable detectors](rank-alarm.md) were added later. For
the identical ZIP and startup measurements use revision 7f5fee4.
The current example can still replay the original records.
