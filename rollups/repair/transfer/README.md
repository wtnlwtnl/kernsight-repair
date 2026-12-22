# Replaying original workloads on the edited compiler

[Selection and commitments](PLAN.md) · [Complete menu](menu.csv) ·
[Workload digests](inputs.json) · [Offline calculation](../../src/transfer_results.py)

The experiment is conditional on one merge and 31 selected x86-64 keys.
All three keys with a match to #165047 are present. Fourteen of the 15
single matches to #165458 use the optimized unchanged incremental
configuration. One uses an incremental print patch. The four selection
groups are disjoint. The views by A, B, C and D reuse overlapping keys.
For example, cell 211 has matches to both D and A. None of the groups
is a random sample of service events.

## What carried over to the 31 service inputs?

We completed all 465 scheduled process measurements. The driver,
compiler, rustdoc and installed library digests for P, W and R-111
matched the earlier builds. Both and Joint reused sealed packages
from the repair runs. The [measurements](observations/) use the
same final compiler arguments within each key.

At the primary 0.2% cap these were the [outcomes](results/summary.csv).
A median pass uses the median of three counts on each side. A range
pass holds across all pairings. The last three columns use medians.
A step saving is at least 0.2% of the preceding version in the table.

| Version | Pass / 31 | Range pass | Recovered out of 26 misses on W | Over 0.2% above W | Step saving |
|---|---:|---:|---:|---:|---:|
| W | 5 | 5 | 0 | 0 | — |
| R-111 | 19 | 19 | 14 | 0 | 21 |
| Both | 20 | 18 | 15 | 0 | 0 |
| Joint | 22 | 21 | 17 | 0 | 3 |

* Replacing A saved at least 0.2% of W on all 20 configurations
  matching A, none of the eight with only other matches and one of
  the three with no match (302). These classifications held across
  runs. Among the 20 matching A, 13 regained the cap over P.
* Adding Peek to the replacement did not reach a saving of 0.2% on
  any key on medians. All three D matches involved `html5ever`.
  Their costs fell by 0.015–0.017% relative to the replacement. The
  single new pass on medians, `token-stream-stress` (522), did not
  survive all pairings. Joint lost it again.
* Adding Split to Both saved at least 0.2% on the three
  `unused-warnings` tasks (604, 608, 614). All three regained the
  cap, even across the observed ranges. The benchmark was used to
  develop Split. The other six B matches, all on `issue-58319`, still
  missed the cap. Joint exceeded the parent by 0.989% on key 283.
* No version met the 0.2% cap throughout. Joint passed 24/31 at
  0.5% on medians and 31/31 at 1%, also 31/31 at 1% across the
  ranges. These counts concern the workloads selected for this
  experiment. They are not success rates for Rust or for distinct bugs.

From `rollups/`, `python -I -S src/workload_audit.py --transfer-only --cell 10`
prints example readings. It also [checks](../../src/workload_audit.py)
all 992 workload decisions by testing the actual pairs of observations
using fractions.

## Reproduction

Work inside `rollups/`. Use the [factorial requirements](../../factorial/README.md)
with a scratch volume large enough for those builds, five compressed
compiler snapshots, a separate extracted compiler and fresh Cargo products.
These commands fetch and compile external code. Use an isolated environment
with no personal credentials and replace CPU 0 with an available affinity.
Avoid untrusted sources. The analysis commands below need no Rust installation.

```sh
export PYTHONPATH=src:case:abi:mechanism:factorial:replication:repair:repair/transfer
out=$(mktemp -d)
python repair/transfer/snapshots.py "$out/lab" "$out/builds" "$out/packs" \
  --build both joint whole replacement parent --jobs 2
python repair/transfer/measure_keys.py "$out/test" "$out/builds" "$out/packs" \
  "$out/raw" --prepare "$out/lab"
taskset -c 0 python repair/transfer/measure_keys.py \
  "$out/test" "$out/builds" "$out/packs" "$out/raw"
python -S src/transfer_results.py --observed "$out/raw" --builds "$out/builds" \
  --output "$out/tables"
```

Use `--archive` on the preparation step to supply an existing copy of the
pinned perf tarball. The preparation checks the benchmark and Cargo hashes,
fetches locked dependencies and verifies the Cargo options.
The measurement step works offline. The Cargo capture uses the root
package name with its version. The benchmark `token-stream-stress` also
requires its binary target. An interrupted run can resume by key. A
specific `--labels` list is optional. Never run concurrent measurements
in the same temporary directory. The release reuses two snapshots
captured with `--seal` during the corresponding repair runs. A fresh
reproduction builds all five as above. The archive contains digests and
observations, with no compiler binaries, Cargo home, environments or
copied third-party projects.

To recompute the selection into a new location run
`python -S src/transfer_inputs.py --output "$out/menu.csv"`.
Run `python -S src/transfer_results.py` to recompute the tables from the
released observations. The scripts independently validate the selection
when run through `reproduce.py`. The edit order follows the labels below.

|Label|State|Compared with for the step|
|---|---|---|
|parent|True parent P|Reference|
|whole|All 24 members W|P|
|replacement|R-111, replace A on W|W|
|both|Keep R, add lookahead reuse|R-111|
|joint|Keep both edits, add the liveness change|Both|

## Reading the results

* `compilers.csv` compares compiler components with those of the
  [first source experiment](../../factorial/README.md) or the
  [diagnostic checks](../README.md). A shared copy must match.
  A fresh compiler in a different path may have a different digest.
* `counts.csv` records the command hash and range of three observations
  per key and version. The scorer verifies the Cargo arguments and leaf
  command are identical across versions after normalizing the lab name.
* `effects.csv` reports changes in basis points. Positive values mean
  more instructions. `archive_bp` compares W with P in the service.
  All other comparisons are within the new experiment. `parent_bp`,
  `whole_bp` and `previous_bp` use P, W and the preceding step as the
  denominator, respectively. Caps include the boundary and are tested
  using integers. Two passes over a key at different caps are the same
  measurement.
* `summary.csv` separates passes from the recovery of W misses and
  reports newly introduced misses. `adverse` compares a candidate with
  W directly. The two kinds of harm can differ. The `range` calculation
  uses each candidate's largest count and the reference's smallest,
  preserving an exact self-comparison. A W miss in this view can mean
  only that W fails to guarantee the limit. `definite_miss_w` instead
  requires even W's smallest count to exceed the limit against P's
  largest. `definite_recovery` additionally requires the candidate's
  largest count to pass against P's smallest. Ranges are a stress test
  of three observed runs. They have no confidence level.

## Checking savings separately from recovery

The [plan](PLAN.md) calls for comparing each edit with its predecessor.
After collecting Whole, Both and the replacement and before completing
Joint and the parent, we added columns for the **size of the drop**
using the same margins as the [single removals](../removals/PLAN.md).
These are descriptive, secondary comparisons. For example, a change from
10,000 to 9,980 instructions qualifies as a drop of at least 0.2%.
That new cost can still fail the separate 0.2% cap relative to the
original parent.

In `effects.csv`, `step_drop` counts a reduction of at least the stated
margin versus `previous` using the indicated mode. `step_possible` uses
the most favorable pair from the three runs on each version. This pair
is fixed across modes. `step_min_bp` gives its percentage change in
basis points. The summary records the best and worst changes over
workloads for that mode and the best using favorable pairs. The groups
A through D can overlap. The four categories `leader`, `overlap`,
`additional` and `unmatched` form a partition.

### Separating the contribution of the two experimental edits

After inspecting all 31 outcomes we added a direct diagnostic
[Joint vs R-111](results/combined.csv). This compares the two
experimental edits together to the upstream replacement alone.
Use this file to check whether an improvement already occurred before
either edit. `change_bp` uses both medians and `low_bp` and `high_bp`
are the extremes. A drop or rise is inclusive at the specified margin.
A gain requires R-111 to miss the cap over P and Joint to pass.
A loss reverses those roles. In range mode both classifications must
hold for every pairing.

At 0.2%, the only three median gains are 604, 608 and 614. These
are precisely the three instances of `unused-warnings`. They are the
only drops of that magnitude. One cost rose by at least 0.2% on
medians (key 282, `issue-46449`, +0.281%). It rose even across
runs but the smallest rise was only 0.035%. Both versions passed
the cap against the parent. Looking only at the counts of passes
misses this change. We did not measure every subset of the three
edits on these tasks. These comparisons do not separate all their
interactions.
