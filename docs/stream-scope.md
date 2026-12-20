# Does reducing the patch retain a different kind of change?

The [tarfile trial](language.md) kept C and BC on two jobs.
Both omit A. We saw the upstream code, the trial outcomes and
the unchanged suite pass lists before planning this additional
check. The [nested archive experiment](gems.md), which always
keeps A, has already begun. No measurements from this check
enter either experiment.

The 2018 `_Stream.read` docstring specifies a read to EOF if no
size is passed. Its class explicitly says it is intended only
for internal use. A changes a text separator to a binary one.
We predict that a nonempty size-free read of the private stream
will raise a TypeError on all four variants without A, including
the old version. An empty read at EOF might return text instead
of bytes. This is a possible **omission from a specified patch**.
It would be misleading to call it a newly introduced public
regression.

Run every one of the eight bindings from the prior build in its
own isolated process. Use generated tars containing a single
file of 0, 1, 512, 10,239, 10,240, 10,241 and 81,927 bytes.
Use raw, gzip, bzip2 and xz, with the usual 10,240-byte buffer.
Compare the fixture bytes, positions and binary return types for

* `tarfile.open` in explicit stream mode, followed by
  `extractfile(...).read()` on the file object
* direct `_Stream.read(size)` with a positive size covering the tar
* direct `_Stream.read()` on the same nonempty archive stream
* a 17-byte read followed by a size-free read of the remaining bytes
* an exact full read followed by a size-free read at EOF.

Use fresh readers and check full stream contents including tar
padding for the private calls. Keep exceptions and wrong types
as outcomes. Count calls in the public workload to the private
method with and without a supplied size, using interpreter
profiling outside all timing experiments. Source test identifiers,
pass sets and timing decisions remain frozen. Check how many
previously supported partial proposals preserve every fixture
outcome of ABC. Adding a missing edit on the assessment panel
is a diagnostic, not a change to a confirmed recommendation.
## Observations on the 28 fixtures per binding

All eight versions completed the public and explicit-size
examples correctly. On each binding the 28 public examples made
76 calls to the internal method, **all with a size**. The method
of filling a member file and the method on the underlying stream
are different. Calling the first with no arguments does not imply
that it calls the second in the same way.

|A present?|Bindings|Private read to end|Private tail|Private EOF|
|---|---:|---|---|---|
|No|4|28 TypeError|28 TypeError|28 text values|
|Yes|4|28 correct|28 correct|28 correct|

Counts in the final three columns are **per binding**. Both
previously supported reduced patches reproduce the earlier private
behavior and differ from ABC. If preserving this internal contract
is a requirement, reject both proposals. Do not attribute either
problem to an observed public caller. In the old timing assessment
AC hit on 15/20 in the SciPy job and ABC on 19/20 in the Seaborn
job with all deadlines. The old confirmations cannot authorize
these substitutions. The [new experiment](gems.md) fixes A in
advance and compares only the other two edits.

### Reproduction and compatibility

The first preparation failed because gzip.compress in the old
build lacks the mtime argument. The driver now uses GzipFile.
A second run failed the cross-version fixture hash. The two tar
writers represented device identifiers of regular files with
different zero fields. We specify the 2018 octal representation
and compute the corresponding header checksum in both versions.
The first two attempts are charged in the cost ledger. Only
the successful full panel enters the table.

~~~sh
python scripts/stream_scope.py --out results/stream-scope --language results/language --verify
python -m pytest tests/test_stream_scope.py
# Repeat on the local interpreter builds after the CPython study
python scripts/sandbox_series.py scripts/stream_scope.py --language runs/language
~~~

[Raw outputs](../results/stream-scope/cases.json.gz) include
fixture hashes and per-question outcomes. The [summary](../results/stream-scope/study.json)
also checks the original timed selections and reassessment counts.
