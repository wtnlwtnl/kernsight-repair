# Reducing two upstream CPython repairs

## Selection, known information and scope

We read the [Scalpel analysis workbook](scalpel.md) and inspected
both CPython cases marked “Roll back code”. Both have specific
upstream fixes. Use both. We know the issue threads, the fixes, a
small arithmetic timing example and the historical direction of the
tarfile regression. The reports concern different runtimes and input
conditions. We have inspected version metadata and source distribution
sizes on PyPI. We have not built or benchmarked these repairs.
No case represents a prospective discovery.

The timing task fixes a patch and asks how far it needs to extend.
Count function and file changes separately. Keep setup, archive
creation, sandbox startup and rebuilding out of the internal times.
Keep them in process costs. Use a private Linux process and one CPU,
no network and no system Python modifications. Record failures rather
than switching to another case. The upstream tests are extra behavior
checks. Timing alone cannot establish compatibility or full functional
equivalence.

## ctypes, a single changed line

[Issue 92356](https://github.com/python/cpython/issues/92356)
reports a relatively small increase in function-call overhead.
[PR 92357](https://github.com/python/cpython/pull/92357) restores a
flag after initializing a type table. The patch does not restore
the entire old version of that file.

Use CPython source builds at the last commit before the function
change (2a6ece57), the change (38f331d4), the parent of the fix
(301351c6), and the fix (adcb6a60). Also apply just the code of
the one-line fix to 38f331d4. No PGO. Use one common compiler
and C library. The first two define the primary transition,
with the one-line edit as the only candidate. Measure the actual
parent of the fix and fix separately at assessment. Record any
compatibility limitations. The issue's release comparison used
different versions and compiler settings.

Following the [reporter's example](https://gist.github.com/mdboom/8f84bde1e0e5299c375c68fc845b074d),
build a private function returning its integer argument plus one.
Run one million calls taking 1 to 2 first through an ordinary
CDLL binding with no argtypes and separately through a binding
with declared integer argtypes and restype. Randomize which
is first. Bind outside the timer. Check calls before and after
and a small separate set of negative, zero and positive arguments.
Run test_ctypes in the upstream test harness on all versions and
record actual counts and any changed failures.

## tarfile, two different buffering paths

[Issue 78191](https://github.com/python/cpython/issues/78191)
describes ordinary sequential reads of large members from a gzip
tar stream. The introducing change b506dc32 was a 2007 string
transition. Its parent cannot be substituted in a 2018 runtime.
Use the parent (97ae32c9) and [upstream fix](https://github.com/python/cpython/pull/8020)
(12a08c47), which differ in one library file and a release note.
Use one common interpreter from this source line and verify its
module origin. Treat a switch **from fixed to parent** as a
controlled reintroduction. Do not describe the alarm as an
observation from the original rollout.

Take the changed methods of _Stream in source order. A corrects
the separator on a no-size read. B collects decompressed chunks
in _read. C collects raw chunks in the lower-level reader.
Each edit replaces just that complete method. ABC must equal the
upstream module, the empty mask its exact parent. Do not discard
an edit because it may be inactive. Run the historical test_tarfile
suite separately on all eight. Test the same public stream operation
as in the report, reading a member through extractfile().read().
No archive member is extracted to disk or executed. Read ordinary,
bounded source distributions only.

### A fixed input panel

Use the seven packages listed in the taxonomy of
[Yang et al., FSE 2025](https://doi.org/10.1145/3729374).
Their [archive](https://doi.org/10.5281/zenodo.15249073) supplies
the project list, not timings or software defects for this trial.
For each, take its most recently uploaded non-yanked tar.gz source
distribution with a three-integer version before 30 June 2018
(the issue date), and before 1 December 2026. There are 14 files
between 0.12 and 35.6 MiB. This need not be the most recent
version available as a wheel or zip archive. Keep all 14 as
denominator and identify the repeated code base.

1. **Package inspection.** Read all regular files of the actual
   distribution. For each request run the compressed and raw forms
   of the same tar stream as two stages, in random order.
   The second stage uses an already inflated byte buffer.
   These are two transport paths for an identical package.
   The job sums their costs. Neither the dual transport nor any
   requirement on it comes from the upstream reporters.
2. **Artifact transfer.** As a separate analysis, take every
   distribution of at most 16 MiB. Put the whole, unchanged
   distribution into a standard one-member tar for transport.
   Use its raw and gzip streams as above. This represents a
   different operation, reading a previously packed artifact as a
   unit. The 16 MiB single-member cap is for machine cost.
   It excludes four files based only on known archive sizes.
   Include a sensitivity reading the same member in 64 KiB
   chunks, with no change to the original data or patch.
3. At all bindings compare ordered file names, lengths and full
   content digests to an independent current-runtime reading.
   Do not use recorded failures as evidence of slow timing. Keep
   inputs and user buffers unchanged. Reject oversized or invalid
   entries and report them explicitly. Limit inflated tar size to
   300 MiB and any individual file to 16 MiB.

## Schedule and outcomes

Use separate deterministic streams from seed 802092357 for job,
stage and binding order. For each job do a separate warm call on
each binding, excluding its time. Each counted execution visits one
binding on both stages, using fresh input state. Use 23 reference
requests then 12 installed requests, plus 12 reference controls
using the same first 23. Use the first two-high alarm on any
channel. Calibrate with 16 reference requests. Require a strict
20% saving and 1.5 times reference ceilings. Keep the two observed
stages, their total and all four subsets. Use the same
[component rule](../kernsight/component_rules.py) and the same
nominal budgets as [DBRegress](dbregress.md), including the 80-call
cap and separate valid miss votes. Nominate by edit count then
source order. Do not exploit the known roles of the methods.
Use three pilot, 26 confirmation and 20 new assessment requests,
with all alternatives measured for diagnostics. For a given
action use only its prespecified prefix. Censor process failures.
Use a 120-second timeout for one execution, excluding compilation
and the separate upstream tests. Keep the first timeout and stop
calling that binding for that job.

Report both CPython issues separately. Report all-stage, complete
and fixed decisions, the number supported with a strict subset
of the actual runtime edits, and which assignments vary with
the deadlines. Keep rejected cases. Compare the published patch
on both stages with dropping each part. Distinguish the cost of
the operation from the number of complete patches. Do not add
these controlled workloads to the number of independently
reported regressions or use population error claims on repeated
runs of one file.

## Source and input checks

The [manifest](../manifests/language.json) fixes 23 objects, including
the six upstream trees, three Debian development packages and all
14 source distributions. Use CPython 3.12.14 and zlib on the driver
side. The prepared archive includes digests of the generated gzip
bytes, which may differ across compressor versions.

~~~sh
python scripts/language_data.py --fetch
python -m pytest tests/test_language_data.py
~~~

Both release-note-excluded fix diffs name exactly one runtime file.
In the ctypes case the insertion transforms the parent of the fix
to the repaired C source byte for byte. Its earlier introducing
commit also changes a Windows build file. All eight tarfile modules
are different. Replacing all three methods produces the exact
upstream module. No other library file changes in that pair.

All 14 distributions passed the input checks. A separate interpreter
in seekable mode read 33,078 regular file entries and 624,175,425 bytes
of contents in 673,280,000 bytes of uncompressed tar streams.
An entry means one path at a position in the stream. We do not
deduplicate paths or contents across packages. The workload manifest
uses the raw distribution filename as the single member name in the
whole and chunked transport trials. Original package code is never run.


### Building and reading

Use a Debian 13 x86-64 system with GCC, development files for
OpenSSL and zlib, make and bubblewrap. Build with the pinned private
headers and the installed shared libraries. The helper binds an
unprivileged private root. It also checks that the resolved runtime
and native modules belong to the chosen build. No local installation
or profile-guided optimization is used.

~~~sh
taskset -c 0 python scripts/language_build.py
~~~

[The timing worker](../scripts/language_child.py) starts with ready
input buffers. Times include opening and walking the tar stream,
materializing each file's bytes (including joining any chunks), and
closing. Check the digest after stopping the clock. The worker never
interprets the paths as filesystem names. Before timings, current
runtime checks on a small generated regular file validate both
transport encodings and both read granularities against a separate
reader. The arithmetic example checks all seven arguments before
and after the timed calls.


### Count physical executions once

There are 35 paired jobs on two upstream issues. Each of the 34
tar jobs has eight physical modules. ABC serves as the reference and
the full action. Use each such launch once, even when two labels
refer to it. The ctypes job has five distinct builds. For that issue
also compare the later upstream fix with its own parent in the same
assessment block. Those two builds are not used to choose a repair
or set deadlines at the introducing change.

A complete plan has 447 calls per tar job and 210 in the arithmetic
job, including warmups. For every stage order use a separate seeded
permutation of the bindings. If a timeout censors a binding its
remaining slots stay in the record. Never substitute elapsed time
at the limit. Each stage carries its observed result count and
digest. A mismatch removes the execution from both sides of the
vote. Independent reanalysis checks every entry against the
planned order, source files and expected values before scoring.

~~~sh
taskset -c 0 python scripts/language_trial.py
python scripts/language_study.py
python -m pytest tests/test_language_data.py tests/test_language_trial.py
~~~

To continue after external interruption, keep the previous runtime
and CPU affinity, and add `--resume` only to the trial command.


### Test accounting

For the upstream suites, invoke the source tree's `test` module
in verbose mode for one suite at a time with the correct library
already checked in the process. Use a 600-second limit on each
suite. Keep the exit code and complete combined output. Compare
mask identities to the parent tarfile module, the early C edit
to the introducing revision, and the eventual merge to its own
parent. Track explicit success lines separately from the unittest
summary, the latter including skips. Keep baseline errors, a
changed pass set, incomplete execution and a new failure distinct.
No tests are included in timing scores.

~~~sh
taskset -c 0 python scripts/language_tests.py
~~~

### Interpreter compatibility log

At commit e1781cd all six builds exited successfully and loaded
the benchmark modules. The original `test_tarfile` runner failed
to start for every mask. The 2018 runtime had no math module.
The compiler reported a private `sinpi` conflicting with today's
C library in Modules/mathmodule.c. CPython's build classifies that
extension as optional, and then dropped _asyncio too. The original
[build manifest, logs and verdicts](../results/language/compat-v1/)
are retained. No timings had been collected.

Rebuild all six interpreters. For the 2018 build only, require
exactly four occurrences of `sinpi(` and rename this file-local
helper and its three calls to `ks_local_sinpi(`. Require both
math and _asyncio to load from that build in addition to the
original checks. All eight variants use this one interpreter.
This is a host compatibility edit outside the measured module.
Keep the library hashes, test suites, comparison and speed
requirements unchanged. Re-run both full suite panels.

A single import check on the rebuilt parent then reached
NumericOwnerTest, which calls getpwuid(0) and getgrgid(0) during
collection. This gave a KeyError in an empty namespace. Provide
read-only synthetic passwd and group entries for root and the
test user only inside the tarfile test namespace. No host accounts,
additional capabilities or edits to the tests. The diagnostic rerun
then completed with 445 passes and eight skips. Discard this probe
and use a new full panel on every mask. No account mounts are used
in the timing harness.
## Results and limits

All 15,408 launches completed. The scheduled run took 12,478 wall
seconds on one assigned CPU. The eight tar versions all preserved
the same 445 explicit passing test identifiers with eight skips.
The three early ctypes builds had 405 explicit passes and 84 skip
lines each. The two later builds had 406 and 86 respectively.
These are counts of parsed results, not run totals minus skips.
No suite reported a new failure against its paired comparison.
No timed response failed the input or result checks.

|Operation|Jobs|Early|Silent|Timely|Unchanged alarms|Proposals|Supported / issued|
|---|---:|---:|---:|---:|---:|---:|---:|
|ctypes calls|1|0|0|1|0|1|0 / 0|
|Package contents|14|1|8|5|1|4|1 / 1|
|Whole artifact|10|1|2|7|4|7|1 / 1|
|64 KiB chunks|10|1|7|2|2|1|0 / 0|

The two returned anchors supported all four deadline selections.
Both were constant. They cost 76 calls each after the alarm.

* Inspecting SciPy 2018, edit C alone met the target on 20 of 26
  confirmation inputs and 18 of 20 assessment inputs. The median
  installed-to-proposed job time ratio was 1.62. On the same 20
  assessment requests, AC also met all limits 15 times and ABC
  18 times.
* On Seaborn 2026 as a single member, BC hit on 11 of 13. Both
  singletons missed 13 times. BC hit on 16 of 20 fresh requests,
  with a median ratio of 8.27. ABC hit 19 times. Switching to
  64 KiB reads did not retain a supported claim. Omitting A
  changes an unmeasured call path. The timing results cannot
  justify doing so for the library as a whole.

One proposed switch on pandas 2018 would have used C without the
gzip-stage limit, BC with it. At all limits BC had 11 hits of 13
but C had only two misses, well below the required ten.
The proposal failed before reassessment. It cannot be counted
as evidence of a successful change in patch scope.

In ctypes the one-line repair hit only 12 of 26 on confirmation
and eight of 20 on assessment. Against its own later parent the
upstream patch had a median time ratio of 0.814, but only ten of
twenty pairs exceeded the 20% required saving. These results
concern the chosen workload, compiler and host. They do not
dispute a modest speedup or its value.

The separate [threshold replay](scale.md) retained two supported
reports with the lower alarm floor and original recovery target,
and none when changing the recovery scale to 5%. Keeping the
original ceilings and alarm while relaxing only the strict
saving to 1/21 yielded one ctypes, three package and one whole
report. This is a sensitivity check after other threshold studies,
not a change to the release criterion.

~~~sh
python scripts/language_tests.py --out results/language --verify
python scripts/language_study.py --out results/language --verify
python scripts/scale_study.py --panel language --root results --out results/scale --verify
python scripts/scale_study.py --panel language --root results --out results/scale-parts --parts --verify
~~~

See [study.json](../results/language/study.json) for each of the
35 schedules and the complete subset assessment tables, and
[the raw measurements](../results/language/launches.jsonl.gz)
for variant order, checks, raw stage times and process durations.
An additional [size-free read probe](stream-scope.md) found that
**neither** returned patch preserved the private method's behavior
in ABC. Both preserved all public fixture results. We therefore
report timing support separately from retention of this fix.
