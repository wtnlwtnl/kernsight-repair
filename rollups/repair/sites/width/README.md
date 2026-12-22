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
python -S src/reader_effects.py --measured "$out/width" --scale "$out/data" --output "$out/tables-width"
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
