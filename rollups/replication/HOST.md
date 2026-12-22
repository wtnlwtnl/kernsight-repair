# A small reproducible comparison on another Linux machine

This optional check uses one input in Rust rollup #165760. The offline
path is suitable for the review copy. It reads five existing measurements
and verifies their digests, revisions, roles, order and arguments. It
does not download or run Rust. From `rollups/` run

```sh
python3 -I -S replication/check_host.py
```

## What is being compared?

On the `issue-58319` full check (cell 283), the archive's best single
member A (#165458) missed a match made by B (#164217). C (#163992) is
an unflagged comparator. P is the shared parent. W is the merged batch.
The program checks whether B exceeds A, B exceeds P and W exceeds P by
at least 0.2% on this input. The last test asks whether B also exceeds
C by this amount. The program reports the changes in basis points.
One basis point is 0.01%.

The `median` line compares medians of three fresh compilations. The
`range` line uses the smallest numerator and largest denominator seen
on each contrast. At the recorded host all four decisions were positive
under both summaries. This is a cheap example chosen after inspecting
the data. A successful repeat on the same host checks an execution path.
It does not supply an additional machine, an independent batch or a
replication of the full article.

Pass `--five` to include all five examples in the [B versus C
analysis](comparators.csv) with parent instruction counts of at most
200 million on the archived service. This selection is for convenience.
For example, on #162907, 70,443,743 versus 70,303,145 instructions
gives 19.9988 basis points. Rounding to 20 before comparing would
incorrectly count a success.

## Measure on another host

Use an isolated Linux x86-64 environment without personal credentials.
The research environment used Debian 13, glibc, `dpkg-deb`, Python 3.11
or newer, `requests`, an executable temporary directory and a CPU
supported by the pinned Valgrind. No local Rust installation is needed.
The cases do not require external benchmark dependencies. The original
compiler downloads may expire. Keep failures visible.

With the repository or the review ZIP extracted, set your working
directory to `rollups/`. Pick a fresh output path outside the checkout.
For example, on Linux use the following commands. They download
pinned compilers, tools and benchmark inputs, then execute the
controlled experiment on one logical CPU.

```sh
out=$(mktemp -d)
python3 -I replication/check_host.py --measure "$out"
python3 -I -S replication/check_host.py --read "$out"
printf '%s\n' "$out"
```

Use the Python interpreter from an environment with `requests` installed
for the download step. Add `--five` to both invocations for the five-task
comparison. The CI files alone total about 636 MiB for the default
example or 3,185 MiB for five. They are downloaded and unpacked one
installation at a time. Allow 3 GiB of temporary space. Use
`--scratch /path/to/executable/volume` if `/tmp` is mounted `noexec`.
Use `--cpu N` to select an allowed logical CPU. There is no download
for the `--read` command. A new measurement requires a new output
directory.

## What to keep

The output contains `system.json` (no machine name), the observations
including commands and SHA-256 digests, and `contrasts.csv`. Inspect
`system.json` before sharing it. No files are uploaded by the program.
Keep all five role files, including any mixed or adverse results. If a
role cannot be measured, save the failed command and error and report
an incomplete attempt. A different command, input or binary should be
investigated before comparing costs. A single additional computer can
test portability of this example. The [paper's larger comparison](README.md)
still concerns one local measurement environment.

## Runner validation on the original guest

On 22 December we exercised the released command from an empty work
directory, including fresh retrieval of all five CI toolchains. The
[five resulting records](installation/observations/) and the
[system summary](installation/system.json) are separate from the
[original observations](controlled/). Run the following to verify them
together.

```sh
python3 -I -S replication/check_host.py --read replication/installation/observations
```

| B versus A | Median difference in basis points | Smallest difference across all repeat pairs |
|---|---:|---:|
| Original | 87.1428 | 85.1520 |
| Installation check | 87.7070 | 85.0909 |

The comparison passes all four contrasts in both runs. This check
accounts for 15 extra instrumented processes in the resource ledger.
We use only the original measurements in the study estimates.
