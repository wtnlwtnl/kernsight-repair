# Two reads per field

[Reason for this experiment](../WIDTH.md) · [Programs](../../../src/reader_shapes.py) ·
[Build and measure](readers.py) · [Analysis](../../../src/reader_effects.py)

The function bodies in the **One** and **Two** programs differ only
in the distribution of field names across reads. The functions have
the same number of statements. The names even occur the same number
of times over the two functions. The single-reader case with four
fields would use `0 1 0 1` in one function and `2 3 2 3` in the other.
The two-reader case would use `0 1 2 3` in each. The actual sizes are
8, 64, 256 and 614. A third control has the same statements as One,
without the internal attribute.

A syntax trial with a much earlier bootstrap compiler from August
rejected the first program because that version only allowed the
internal attribute on traits. The unedited #165760 compiler accepted
all twelve inputs, producing warnings for the marked programs only.
Their diagnostic lengths depend on how many functions read a field.
No instructions from these trials were counted and no input changed.
Only #167996 is used for the measurements. All inputs and both patches
were fixed before the trial on that source.

## Reproduce

Run `python -S src/reader_effects.py` in `rollups/` to verify the saved
observations. To collect new observations first follow
[the build instructions for #167996](../../scaling/README.md#rebuilding).
Keep the isolated laboratory, unmodified installation and the build
record in `$out/data`. Use the same CPU list as for that build. The
script restores both symbol-scan sources in that temporary tree,
checks the full source identity, then builds Inline and the snapshot
checker using the same two patches as on #166613. It restores the
source files again before measurements. Only the base compiler is
shared between studies. No scan changes enter the measurements here.

```sh
export PYTHONPATH=src:case:abi:mechanism:factorial:replication:repair:repair/transfer:repair/scaling:repair/sites
python repair/sites/width/readers.py "$out/lab" --mode check
python repair/sites/width/readers.py "$out/lab" --earlier "$out/data" --out "$out/width" --cpus 0 1 2
python -S src/reader_effects.py --measured "$out/width" --scale "$out/data" --output "$out/tables-width" --primary-only
```

The driver runs a separate identity check, then uses the same path
and CPU for the two versions across all measurements. Profiler output
goes to a separate file. Diagnostics and exits can thus be compared
even when the compiler emits warnings. A changed status or digest is
reported, not discarded. When either member of a comparison fails,
the cell lacks an instruction contrast.

In `measurements` a positive saving means the edit reduced the total.
The main result in `change` compares the difference in savings for
One and Two at 614 fields to that at 8. In this difference all eight
triples are distinct. Interval subtraction thus gives the exact range
over all 6,561 choices of one run per triple. It does not model builds
or executions beyond those observed.
## Result with warnings enabled

On #167996 the checker reported two snapshots for every input.
Both contained only single-reader entries for One and only
two-reader entries for Two. Both were empty for Ordinary. The
exit statuses and stdout and stderr hashes agree across builds
for each program. The [inspection log](results/inspections.csv)
also shows that the warnings differed **between** programs.
For example, the two 40,831-byte inputs at width 614 produced
28,233 and 33,145 bytes of diagnostic output.

| Fields | One | Two | Ordinary | One minus Two |
|---:|---:|---:|---:|---:|
| 8 | −13,020 | −5,505 | −4,139 | −7,515 |
| 64 | 124,012 | −14,542 | −4,369 | 138,554 |
| 256 | 588,029 | −45,529 | −4,572 | 633,558 |
| 614 | 1,473,497 | −92,732 | −5,745 | 1,566,229 |

These are instructions saved by Inline against each shape's own
unmodified compiler [on medians](results/measurements.csv).
The [change in the difference](results/change.csv) from 8 to 614
was +1,573,744 instructions. Within each version and input all three
repeats gave the same count. Only One at widths 64, 256 and 614
saved 0.2% or more. None of the increases reached 0.2%.
The main comparison supports the prediction in [the plan](../WIDTH.md).
The differing diagnostics motivate a separate check.
## Follow-up with warnings suppressed

On 22 December, after completing the primary experiment, we ran
only the checking compiler with `--cap-lints=allow` on the three
eight-field inputs. This suppressed the warnings while retaining the
same snapshot counts. Before collecting any new instruction counts
we chose to repeat all twelve comparisons with that option, using
the same installations, order, CPU and inputs. Expect the primary
contrast to remain positive. If the counts of sites change or
diagnostics still differ in length we cannot use the result as
a comparison at equal output size. Suppressing warnings may still
leave work to construct them.

Run the following after the original measurement.

```sh
python repair/sites/width/readers.py "$out/lab" --earlier "$out/data" --out "$out/width" --cpus 0 1 2 --mode quiet
python -S src/reader_effects.py --measured "$out/width" --scale "$out/data" --output "$out/tables-width"
```
### Outcome

The checker recorded the same sequence of snapshot counts as before on
[all twelve inputs](results/quiet_inspections.csv). Apart from the checker's
own audit messages, the output and error streams were empty for every
process. The [change in the difference](results/quiet_change.csv) was
+1,567,134 instructions (previously +1,573,744). At 614 fields the
[edit](results/quiet_measurements.csv) saved 1,479,278 on One and added
105,211 on Two. The count at width eight on One changed from a cost
to a saving. The three savings reaching 0.2% were unchanged. The large
difference at 614 fields can thus occur without printing diagnostics.
This check does not separate all work on warnings from site tracking.
