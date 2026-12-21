# Same inputs on the parent, rollup and all 24 member compilers

[Design fixed before measuring](PLAN.md) · [Input generators](inputs.py) · [Per-process records](observations/) · [Counts](../results/mechanism_runs.csv) · [Contrasts](../results/mechanism_effects.csv)

For each of 26 official compilers we measured six inputs three times in
fresh Cachegrind processes (468 measurements). On each input compute the
median. For a contrast subtract the cost of the simpler input, then take
the difference from the same contrast on the parent. This separates a
change in the extra work for the modified input from a general change
in compiler startup. For itoa the comparison is a direct count difference.

| Contrast | Prespecified member | Net instructions | Rollup net | Largest net among the other 23 |
|---|---:|---:|---:|---:|
| Eight segments vs one | #165047 | 2,081,016 | 2,081,055 | 16,462 |
| Four segments vs one | #165047 | 883,735 | 883,358 | 335 |
| Derive Clone and Debug vs neither | #164217 | 309,854 | 318,271 | 27,056 |

For the first row the baseline contrast is 32,483,433 instructions.
The 6.41% increase concerns this difference, not the cost of building the
compiler. For the third row the baseline is 55,874,646 and the increase
is 0.55%. The smallest contrasts computed from the extrema of the three
process counts are 2,080,979 and 287,281 respectively, larger than every
other member's corresponding upper extreme. These extrema are diagnostic
ranges, without sampling guarantees.

Each path source has 4,096 references and is padded to the same byte
length as the longest. Parsing alone is measured. A separate compilation
emits the same 16,384-byte sequence of constants across all 78 combinations
of path input and compiler. This checks that the value stayed fixed.

On itoa 1.0.15, #164217 also has the largest median increase, 86,448
instructions or 0.070%. Its range across extrema (79,467 to 110,640)
overlaps the next member's (38,031 to 82,544). Changes in the compiler
that make derived implementations more expensive can affect other
inputs too. The ranking on a selected test does not establish the cause
of any specific flag in the historical service report.

Run from `rollups/` with Python 3.11+.

```sh
python src/local.py --part mechanism
# Optional fresh Linux run with network access and the pinned binaries
PYTHONPATH=src:case python mechanism/run_panel.py /path/to/scratch/cache /path/to/scratch/panel
```

The runner validates the downloaded compiler archives against the recorded
hashes and stages one at a time. The full CPU and network experiment is
optional for recounting the published results.
