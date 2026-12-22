# One deletion at a time on the actual small workloads

[Question and selection](PLAN.md) · [Target list](../transfer/menu.csv) ·
[Calculation](../../src/removal_results.py) · [Unit tests](../../tests/test_removal_results.py)

The archived match is measured on P plus one member. The local
measurement is on W minus the same member. That change of background
is deliberate. We also retain the distinction between a local W-relative
drop in instructions and the recovery of a cost limit against P.
A and B overlap on four keys, A and D on one. These five keys do not
enter the comparison of single matches. For a fixed key we do not
count separate removals as independent observations.

## What changed at 0.2%?

On eight configurations A missed, another member matched alone. Deleting
that member saved at least 0.2% of W on seven. Deleting A did so on
none. Six of the eight gained that much even over the best of the
three other deletions. Both comparisons hold across all observed
repeat combinations. Raising the threshold to 0.5% leaves only two
of eight with a qualifying saving from the matching deletion.

| Matched member | Configurations missed by A | At least 0.2% saved by deleting the match |
|---|---:|---:|
| B (#164217) | 5 | 5 |
| C (#165569) | 1 | 0 |
| D (#165047) | 2 | 2 |

Conversely, deleting A saved at least 0.2% on all 15 A-only matches.
Across 124 deletion and workload pairs, 32 of the 33 matches and three
of the other 91 pairs saved this much on medians. Two of the latter
passed on every pairing of repeats. The same configuration can appear
with several members. All 31 configurations share the same merge.

The fifth implementation, R-010, met the limit over the parent on
29 of 31 configurations but gives up the two behaviors associated
with B and D. These [comparisons](results/comparison.csv) and
[totals](results/summary.csv) are based on complete installations.
We also [checked](../components/README.md) whether changing only the
compiler or only its target library could explain some differences.
The [profile comparison](../transfer/PROFILE.md) gives a simple
alternative to the rule based on matches.

## Reproduction

Run `python -S src/removal_results.py` from `rollups/` on the frozen
observations. The release uses the parent and Whole data from the
[transfer panel](../transfer/README.md). Cross-checks require a
common leaf command digest per configuration, the same instrumentation
version and the pinned toolchain and input hashes across both panels.

For fresh measurements, retain the environment, files and paths from
the [transfer commands](../transfer/README.md) and complete those
commands first. Allow room for five more compressed sysroots. Keep the
working directories unchanged. The CPU number is an example. Do not
start multiple measurements in the same scratch location.

On 21 December UTC before the first build of this extension, we set
the build order shown here. The first two removals leave the library
sources unchanged, so the UI comparisons can finish with the original
library linked. Finish those comparisons before constructing `chosen`.
This sequence also puts the change to `rustc_span` last to avoid rebuilding
its dependents twice. The measurement order, versions, build options and
workload schedule remain as planned.

```sh
drop=$(mktemp -d)
python repair/transfer/snapshots.py "$out/lab" "$drop/builds" "$drop/packs" \
  --build drop-a drop-d chosen drop-b drop-c --jobs 2
taskset -c 0 python repair/transfer/measure_keys.py \
  "$out/test" "$drop/builds" "$drop/packs" "$drop/raw" \
  --labels drop-b drop-a drop-c drop-d chosen
python -S src/removal_results.py --observed "$drop/raw" --builds "$drop/builds" \
  --transfer-builds "$out/builds" --transfer-observed "$out/raw" --output "$drop/tables"
```

## Reading the tables

* `compilers.csv` and `counts.csv` follow the same schema as in the
  [transfer panel](../transfer/README.md). The four removal labels are
  `drop-a` through `drop-d`. Label `chosen` denotes R-010.
* `effects.csv` holds every version and key. `over_w_bp` and `over_p_bp`
  are the relative cost changes in basis points based on the medians,
  including in rows describing a range check. `lower_bp` and `upper_bp`
  are the W-relative endpoints in the current mode. A drop (rise) reaches
  the margin in the favorable (unfavorable) direction. `neither` includes
  changes that are too small or uncertain. For a P-relative cost check
  equality passes. Under `range`, every comparison across the observed
  repetitions must agree for a directional claim. A recovery requires
  W definitely over budget and the changed version definitely within
  budget. `new_miss` requires the converse. The released tests check
  the extrema against all 27 possible triples on generated inputs.
* `summary.csv` aggregates these decisions by member and match status.
  Relation `both` combines match and other. The totals for `all` omit
  R-010. For example, a configuration contributes four times to the
  124-pair total and only once to a given member's row. Identical
  configurations can occur at different limits without any new data.
* `singletons.csv` compares each unique match with A where different and
  with the cheapest other single deletion. A positive lead is a saving
  divided by W. The named competitor and lead sizes use medians.
  `beats_all` requires the margin against all three competitors and
  `beaten` requires at least one to win by that margin. These two checks
  use **every** alternative even in range mode, where the strongest
  competitor could change. `comparison.csv` gives the corresponding
  counts for the eight additional keys and the 15 A-only keys.

## Check the thresholds without the analysis code

From the study root, run `python -I -S src/workload_audit.py --cell 10`.
A second implementation reads the instruction archive, reconstructs
the 31 keys and the identities of the matches, and prints the three
process counts for each version on that key in ascending order.
It then uses fractions and enumerates observed pairs and triples to
check the decisions for every selected key, both reading rules and
all four tolerances. The rank comparison uses the same whole-build
denominator for both removals. The check reuses the original measurements.
It neither reruns the compiler nor tests new configurations.
