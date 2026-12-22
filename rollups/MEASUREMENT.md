# How interrupted measurements are treated

Supplement to the [reproduction guide](REPRODUCE.md). Times are UTC.
Each measurement belongs to a specific input, version, command and
protocol. See the individual plans for the unit of resumption.
Unfinished attempts do not add observations. There is no resampling
based on the size or direction of a change.

## 21 December 2026, around 18:05

A computing session ended, stopping live processes. The workspace,
compiler archives, assigned CPUs and stored results were retained. The
next session reported the same CPU model, memory limit and logical CPUs. We did not infer continuity of physical hardware. Only
dedicated temporary working directories of interrupted processes were
cleared. We retained completed records. The resumed jobs use the same
scripts, paths and inputs.

* The regular CI repetition had 113 completed original records and
  112 with version controls. For #164187, role A, one controlled
  repetition had completed but the record was incomplete. The entire
  controlled triplicate was restarted from a new extraction. The
  original triplicate remained available and fixed the archive hashes.
* The separate choice experiment checkpoints after each repetition.
  For #161208, parent, cell 453, two repetitions were retained. The
  third used fresh preparation after re-extracting the pinned archives
  and checking the stored command, input and tool identity.
* The partition experiment had seven complete compiler records and
  both mono-item lists for the parent. No complete instrumented count
  for that parent had been recorded yet.
* In the parser experiment four versions were fully profiled. On Peek,
  75 initial runs, the syntax check and the six link measurements had
  been logged but the result file had not been committed to disk.
  We restarted the entire Peek build and measurement, excluding this
  incomplete profile. The independent 992-input probe suite had already
  been stored. Reuse of that suite requires matching binary digests.
  Both had been built and a snapshot preserved for the separate workload
  study. Its repeat build provides a binary identity check.
* The workload transfer experiment had three completed cells on Both.
  The next cell, 318, was restarted from its original position.

The analysis input files contain the retained observations. A new run
does not need to simulate this interruption.

## UI driver and diagnostic output

On the original compiler, the first failing test triggered Rust's
additional plain-text line after the JSON event stream. The initial
reader expected only JSON and did not save the parser-2 batch. We added
support for the failure trailer from `src/tools/compiletest/src/lib.rs`
and repeated the entire 60-source batch. The recorded result includes
the failure. Earlier successful batches were already complete and were
retained. We then added a separately reported execution check for
all 20 inputs marked run-fail. See the [UI plan](repair/ui/PLAN.md).

## 21 December 2026, around 19:18

The session was interrupted again. We confirmed that the earlier
processes had stopped before restarting. The same scratch volumes,
affinities and pinned inputs were available. No elapsed-time
comparisons use the interrupted jobs.

* #164187, parent, had a complete original triplicate and two of three
  controlled counts. We retained the first and repeated **all three**
  controlled runs. The partition measurements retained three complete
  counts on the parent and repeated the unfinished fourth run. The
  image compilation for #164609 had yet to return its first count.
* Both had a complete build and a sealed installation. Its main
  profile had logged all 75 initial counts, the syntax comparison,
  six link counts and 13 of 18 library counts. The profile had not
  been saved. We repeated all of it using the frozen installation,
  first verifying its hashes against the sealed package. The build
  object for this installation records the announcement of the build
  and the start of its first profile as outer time bounds. The precise
  build completion time was lost. These times are not outcomes.
* The separate measurements on Whole restarted cell 302 at repetition
  one, discarding the first repetition from the incomplete triplicate.
  The Replacement build resumed from its existing Cargo artifacts.
* The UI harness repeated the incomplete second imports batch. The
  third revealed six files under an upstream `compiletest-ignore-dir`
  marker. We verified the marker and the collector source, corrected
  the expected roster and repeated this batch with the same inputs.
  See [the follow-up](repair/ui/PLAN.md) for the paired check of
  standard library paths.

## 22 December 2026, around 00:12

After a further interruption we checked that the processes had stopped
before reusing their dedicated working directories. Committed versions,
inputs and CPU assignments remained unchanged. The following two
measurements had one completed count in an unsaved triplicate. For
audit purposes we give the discarded value as well as all three
retained counts in process order.

| Workload and version | Discarded | Retained |
|---|---:|---|
| #163661, unflagged comparator, original settings | 2,353,211,896 | 2,353,195,922 / 2,353,179,947 / 2,353,177,948 |
| #165760, cell 125, parent | 101,902,130 | 101,853,022 / 101,849,763 / 101,910,139 |

The #164609 image task retained the completed whole and parent
comparisons. No run of the review choice R had finished. The
#162859 build retained the packaged whole. Compilation of `0111`
resumed. Neither a stale task directory for R nor one for the
`1111` measurement of cell 525 could be reused. We cleared the two
abandoned directories. The latter comparison went to the retry queue
after the other builds. Neither supplied a reading to the analysis.

## 22 December 2026, around 03:03

The session ended while four experiments were in progress. The new
session reported the same type of CPU (AMD EPYC 9V74 under KVM), five
logical CPUs, a four-CPU control-group quota and 16 GiB memory. We
checked for surviving processes before retiring the interrupted work
directories. The two archived measurements of #164609, S, cell 239,
were retained. We started only its third measurement again. In the
#165760 removal experiment (`drop-a`, 318) there was no completed
run in the unfinished profile.

All 17 binaries for #162859 and 102 complete triplicates were on disk.
No run on `1101`, key 352, had been completed. We discarded one run
each on two incomplete triplicates and reran those tasks in full.

| #162859 task | Discarded | Retained in execution order |
|---|---:|---|
| `0001`, 436 | 11,461,449,657 | 11,461,448,766 / 11,461,448,439 / 11,461,448,136 |
| `0000`, 646 | 1,529,743,744 | 1,529,743,502 / 1,529,743,411 / 1,529,743,992 |

We divided the outstanding tasks by key to avoid idle workers waiting
for a common build path. This changed the order between tasks and CPU
assignments, while preserving every case, binary, measurement command
and within-task order. Each measured process was pinned to one CPU.
The [tests-only study](replication/tests_only/README.md) had finished.
The component exchange had not begun.

## How much of the workload experiment would I have to repeat?

The ordinary offline replay performs **zero compiler executions**.
For fresh measurements, distinguish the command that records the cost
of an individual input from building the compiler, preparing the input,
downloading archives and running an analysis. The study uses the
count of user-mode instructions as its primary local outcome. An
instrumented compiler invocation can be orders of magnitude slower
than the same command without instrumentation.

[Cost accounting](src/workload_cost.py) covers the experiments that
profile the final rustc or rustdoc command using the same runner with
second-resolution timestamps. The output in `replication/results/workload_cost.csv`
collects one row per exercise. The components row includes only
combinations that passed the native compatibility check. Compiler
errors during that check have no instruction count and add no run.
Use `python -S src/workload_cost.py`
from the study root. It reads the retained measurements without
re-executing their commands.

* `events` counts rollups. `event_keys` counts distinct (rollup, workload
  key) pairs. `triples` counts assignments to a version and condition.
  `runs` counts completed measured invocations, three per assignment.
  The same event, input or binary may occur in several rows. The
  combined row deduplicates events and keys, retaining the repeated
  measurements. The `installation` row includes a same-host check
  of the public runner. In the `indexed` row the event identifies the compiler
  source background (#166613), including for inputs selected on the
  earlier batch. Only the 62 new triplicates enter that row. The other
  16 used in the comparison are already counted in `quartet_3`.
  The profiles are not independent samples.
* `profile_s` sums the elapsed intervals between starting and returning
  from the profiler, with timestamps rounded to seconds by the recorder.
  `covered_s` takes their union. Intervals for concurrently active jobs
  count once in the latter. `median_s` and `max_s` are per process.
  None of these report CPU time or the time a user would take to
  compile the same project normally. We use these timestamps to
  describe resource requirements only.
* `prepare_s` sums the recorded interval immediately preceding the
  profiler in each run, including incremental warm-up where applicable.
  It does not include Cargo capture, downloading, staging tools or
  building the compiler. `distinct_ci_bytes` sums compressed sizes of
  distinct CI archives by digest. This describes unique input content.
  Fetches can repeat or use a cache. It excludes the source-build
  packages and other prerequisites.
* The `field_sites` row covers three edits on the same 13 inputs of
  #166613. Its untreated observations are already in earlier rows.
  The `field_revisit` row covers one edit on the earlier #165760
  across 58 inputs. It reuses the Fuse observations for comparison.
  The two `threshold` rows cover the later repeat on three selected
  inputs, including a separate row for the new package of the same Fuse
  installation. These extra counts do not replace any panel value.
  The generated [dependency](repair/scaling/README.md) and
  [field-reader](repair/sites/width/README.md) series are outside
  this ledger, as are the untimed reference checkers. Those series
  have no original service key.
* These rows exclude the factorial probes, diagnostic and mechanism
  checks, native timing blocks, UI suites, failed attempts and discarded
  runs. Each has its own accounting unit. The total should not be used
  as the duration of the entire study.
