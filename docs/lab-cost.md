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
