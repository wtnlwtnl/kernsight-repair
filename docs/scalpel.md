# What counts as a rollback in practice?

Si, Ma, Wu and Chen study performance regressions in open-source
servers, selecting tests that reach changed code and confirming
slowdowns by native execution. The
[ATC 2026 abstract](https://doi.org/10.1145/3828523.3857106)
reports 98 regressions in 11 projects. Their experiments detect
performance changes and find previously unknown regressions.
Our tests assume a known workload and interventions that can be
replayed. We do not run their path exploration or compare our
recovery counts to their detector recall.

We inspected the [released study workbook](https://doi.org/10.5281/zenodo.23265238)
and checked that the GitHub copy matches the Zenodo file byte
for byte. It contains **97 distinct nonempty row IDs** on one
worksheet. We cannot explain the difference from the abstract.
All counts below refer to the file. We count entries in the
authors' fields, without recoding the records.

|Rows|Projects|Test cases marked present|One relevant commit|Two or more|Missing commit count|
|---|---:|---:|---:|---:|---:|
|All 97|11|53|88|8|1|
|15 marked “Roll back code”|6|10|14|1|0|

The distinction matters for scope. One commit can contain multiple
edits, and a rollback in this classification can be a forward
change. For example, in the two CPython rows in the second group,
[PR 92357](https://github.com/python/cpython/pull/92357) restores
an initialization flag and [PR 8020](https://github.com/python/cpython/pull/8020)
restores buffering with lists in two routines and changes the byte
separator in another. Neither observation implies that the routines
should always be repaired together. The workbook does not measure
demand for a conditional decision, nor does it give the prevalence
of independently reversible changes in production.

Recount [the aggregate](../results/scalpel.json) from the 24,482-byte
[workbook](https://github.com/JinzeSi/Scalpel-AE/blob/dc0a2688e92f41d6133e649f632eda701bfea911/replication%20package/%281%29analysis_results/analysis_results.xlsx).
The script checks the hash, reads the worksheet XML, omits individual
summaries and does not execute code from the archive.

~~~sh
python scripts/scalpel_context.py --fetch --out results/scalpel.json --verify
~~~
