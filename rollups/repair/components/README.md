# Which part of the installation carries a removal effect?

[Protocol](PLAN.md) · [File identity](../../src/component_files.py) ·
[Crossed builds](crossover.py) · [Analysis](../../src/component_results.py)

## What survived the compatibility check?

Only one of the four mixed installations passed both preflights.

| Tools | Target files | rustc status | rustdoc status | Eligible to measure |
|---|---|---:|---:|---|
| W | W without B | 0 | 101 | No |
| W without B | W | 0 | 0 | Yes |
| W without C | W | 101 | 101 | No |
| W | W without C | 1 | 1 | No |

These are [recorded process statuses](installs/). An exit code of
101 occurred with a compiler panic in these runs. The rejection is
about unsupported combinations, not a failure on a regular installation.
We keep both preflight requirements even for workloads that invoke only
rustc. No four-way comparison survives. No effects of swapping either
component are available for C.

On 22 December after the preflight and before any performance measurement
of a mixed installation, we specified how to report partial results.
For each B match with an accepted profile we can go from ww to bw to bb.
This identifies the first tool comparison and the second library comparison
in the table below. Both use the same reference ww. Retain these two
contrasts, their sum and the original total for C. We cannot compare
the two paths through the square or estimate their interaction. Report a
failed invocation separately and do not impute a missing time or count.

## Holding the compiler or library constant

A complete installation has two tools, a driver and 53 files in
`lib/rustlib/`. We keep the tools and driver together. For each measured
installation the original runner computed one SHA-256 digest over the
sorted map from file names to individual file hashes. Reconstructing
that digest lets us check precisely which files differed. The
[inventory of W](../fusion/whole-files.json) and [three other
inventories](installed.json) give the common paths and library choices.
Substituting the three recorded tool and driver hashes in the appropriate
inventory must reproduce each recorded digest exactly.

For each member, `w` indicates the whole rollup W and `d` means that
member is deleted. The first position names the compiler tools and
the second names the target libraries. For B, for example, the two
new combinations are `bw`, which has the compiler from the build
without B and the libraries from W, and `wb`, which has W's tools and
the other libraries. We retain both originally measured installations.
A mixed installation is a diagnostic instrument.

Let ww, dw, wd and dd denote instruction counts on a configuration.
All reported reductions have the same denominator ww in that comparison.

| Quantity | Numerator | Interpretation of a positive value |
| --- | --- | --- |
| `total` | ww − dd | Removal lowered the cost after rebuilding both |
| `tools_w` | ww − dw | Switching tools helped with the libraries of W |
| `tools_d` | wd − dd | Switching tools helped with the libraries after removal |
| `libs_w` | ww − wd | Switching libraries helped with the tools of W |
| `libs_d` | dw − dd | Switching libraries helped with the tools after removal |
| `interaction` | ww − dw − wd + dd | Switching tools helped more with the libraries of W |

The table uses positive values for reductions in basis points (100 per
percent). Both paths through the square sum to the total. For the range
we evaluate all 81 assignments of three readings to four roles when
both hybrids exist, 27 for one available path, and nine for a total alone.
A missing tool or library comparison stays absent from the output. The same
ww is used throughout a given assignment. We retain assignments with
opposite signs and count a reduction exactly on 20 basis points as
meeting the stated threshold. These ranges describe measured repeats.

## What the surviving path shows

On all nine B matches, switching the tools while keeping W's target
files saved at least 0.2% of W. The same was true for the complete
removal. Switching only the libraries in the second step never saved
that much. The contribution of the second step went in the opposite
direction on all six configurations of `issue-58319`. For the initial
incremental check (284) it added 0.463% after the tools had saved
1.426%. On the three `unused-warnings` keys the difference in the
second step stayed within 0.002% in either direction.

These are [paired comparisons](results/effects.csv) at two benchmark
names using the only compatible hybrid. We observed no other path
through the same four combinations. We cannot infer a separate main
effect of the library, and we cannot compare B with C on this outcome.

## Reproducing the check

From `rollups/` use `python -S src/component_results.py` for the
retained commands and observations. The inventory checks include
[Fuse](../fusion/README.md). The compatibility table records separate
exit codes for compilation and documentation of a library using
`Vec<u8>`. Products must be present. In case of rejection, that
combination receives no measurements and the corresponding four-way
comparison is unavailable.

A new run requires the W and deletion packages from
[the transfer exercise](../transfer/README.md) and
[the removal study](../removals/PLAN.md). Use the same paths and exact
frozen packages whose hashes appear in the archived records. Only one
campaign can use the private transfer scratch directory at a time.
Set `lab` to the already prepared transfer workspace. Use a separate
output directory, outside the checkout, and an available CPU.

```sh
export PYTHONPATH=src:case:abi:mechanism:factorial:replication:repair:repair/transfer
out=$(mktemp -d)
taskset -c 2 python repair/components/crossover.py "$lab" "$transfer_packs" \
    "$removal_packs" "$out" --stage preflight
taskset -c 2 python repair/components/crossover.py "$lab" "$transfer_packs" \
    "$removal_packs" "$out"
python -S src/component_results.py --measured "$out" --output "$out/results"
```

The optional preflight can be included in the second invocation by
omitting the first. Retain any failure, including library incompatibility.
Do not use fresh measurements on a second machine with the archived
reference counts to estimate a within-machine effect.
