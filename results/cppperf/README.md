# Timing vectors from CppPerf

Source from Tommy Ho, Khashayar Etemadi and Zhendong Su.
[CppPerf, Zenodo 20097425](https://doi.org/10.5281/zenodo.20097425)
is distributed under [Apache License 2.0](LICENSE).
Publication at [ASE 2026](https://doi.org/10.1145/3832783.3834606).

**Modified extract.** The gzip file contains one JSON record for
each source dataset JSON. Times are converted to integer nanoseconds.
Each row retains repository and version identities, source filename
and file digest, number of files changed, suite and label timing
arrays, and selected reported flags. Test entries are arrays of
name, reported improvement flag, old times, new times. Suite arrays
use the same old then new order, including the first observation
that the analysis discards. No project source, test command, patch
or build script is included. The roster, inference, bounds and
study summaries are our own. See [the protocol](../../docs/cppperf.md).
