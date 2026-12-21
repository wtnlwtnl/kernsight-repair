# What the broader instruction match bought in Rust #165244

[Reason for selection and comparison plan](PLAN.md) · [Fixed consumer](consumer/) ·
[Original observations](observations/) · [Per-library data](../results/metadata_bytes.csv) ·
[Summaries](../results/metadata_changes.csv)

## Verify offline

From `rollups/` with Python 3.11 or newer, run

```sh
python -S src/metadata_results.py
```

Each observation names the exact compiler, two download digests, the
Cargo binary, graph, flags, features, output names, sizes and hashes.
The scorer checks their internal consistency against the archived PR
panel, the consumer project and the shuffled run order. It computes
100 × (measured bytes / parent bytes − 1) on each library and mode.
Summaries keep the original four library names and the six additional
ones separate. A negative number denotes a smaller file. Ranges are
over libraries. Each round has one build per mode and compiler.

## Repeat with the original software

Use an isolated x86-64 Linux environment with a C linker, HTTPS access,
an executable volume and roughly 1 GiB of scratch space. Review the
sources first. Cargo can run build scripts from dependencies. This step
downloads the Cargo version in `factorial/resources.json`, CI artifacts
and packages from the locked graph. These external resources may expire.
Each CI package must match the original SHA-256. Fetching dependencies
precedes measurement. The two builds per compiler use `--offline` and
fresh directories. Do not reuse a scratch directory containing other work.

```sh
temp=$(mktemp -d)
cpu=$(python -c 'import os; print(min(os.sched_getaffinity(0)))')
PYTHONPATH=src:case:replication taskset -c "$cpu" python metadata/measure_bytes.py \
  "$temp/lab" "$temp/observations"
python -S src/metadata_results.py --observed "$temp/observations" --output "$temp/tables"
python -S src/metadata_repeat.py --repeat "$temp/observations" --output "$temp/paired"
```

A setup attempt looking only in `target/*/deps` failed to locate the
expected metadata in this Cargo version. No products from that attempt
enter the comparison. The released runner requires each unique file
under the active target tree to be named in a fresh Cargo artifact
message. It also checks the final library and the build-finished marker.
Absolute build paths can affect compiler output. The comparison concerns
lengths, with digests to distinguish byte equality from equal size.

## Results in the original directory

All ten dependencies produced nonempty metadata and the consumer compiled
on all nine versions in both modes. All 20 sizes decreased for the
isolated #164484 and all 20 decreased for the complete rollup. Median
reductions for the four libraries named in the PR were 28.95% (check)
and 20.62% (release) on the isolated version. For the six other
libraries the corresponding reductions were 12.02% and 11.11%.
The whole-rollup medians were 28.92%, 20.55%, 12.02% and 11.15% in the
same order. No other member reduced the median by 10% in any group.

For the isolated #163359, the check builds yielded 0 smaller, 8 tied
and 2 larger metadata files. The release builds yielded 1 smaller, 3
tied and 6 larger. Every absolute shift on this PR was under 0.24%.
The four compilers shared with the [repetitions](../replication/README.md)
use identical archive hashes, compiler identifiers and Cargo version
strings in both settings. Those measurements use a different workload.
A smaller file here cannot establish a time or memory benefit or safety
of reverting either change. The weekly report gives the maintainer
interpretation and our measurements address the size claim only.
## A second directory

After seeing the first set of results we ran the documented procedure
again in a different empty directory, keeping the original software
and order. All 180 files changed digest and increased by 3 to 403 bytes.
In every library, profile and non-parent compiler pairing (160 pairs),
the **difference in bytes relative to that round's parent** was identical.
The largest absolute movement of a relative change was 0.00807 percentage
points. Each of the four median comparisons with a 10% threshold retains
its decision on each compiler. Directory, build time, scheduling and
other run conditions can differ. We did not isolate the cause of the
offset. These are paired comparisons on the same host.

The [second set of records](repeat/) can be scored against the first
with `python -S src/metadata_repeat.py`. The
[paired file table](../results/metadata_repeat.csv) contains both changes
in bytes and their difference. The
[second summary](../results/metadata_repeat_groups.csv) gives the
same four groups per version. A new run need not reproduce the absolute
length or rounded percentage in either location.
