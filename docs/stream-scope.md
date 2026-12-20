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
