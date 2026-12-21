# Recording visits during dead-code analysis

[Plan](PLAN.md) · [Compiler patch](split.patch) · [Frozen inputs](inputs.json) ·
[Transition check](state_check.py) · [Output](state.json)

The edit applies to Rust's [scan of a local definition](https://github.com/rust-lang/rust/blob/6f1c7ee0ec0ea64802f4b7a184b63b7efb645b3b/compiler/rustc_passes/src/dead.rs#L496-L527).
The patch context is used under the [Rust MIT license](../RUST-LICENSE-MIT.txt).
All edits are experimental. No change has been sent upstream.

## The invariant

The scan decides whether enough work has already been done to skip
a definition. The key combines a local definition, a flag `No` or
`Yes` indicating propagation from a lint allowance or expectation,
and an optional site that must be credited for a field read.
A `No` entry at the absent site dominates every later query for the
same definition. The set is never cleared, deleted from or iterated
over for any other purpose. We can therefore track each definition
independently.

Fix one definition. While the old set lacks `(No, None)`, the new
live bit is clear. Its allowed bit equals membership of `(Yes, None)`.
For every concrete site, membership of both flag values in the retained
set agrees with the old set. These statements hold initially.

* Without a site, a `Yes` query tests and sets the allowed bit. It
  skips on exactly the same visits as inserting the old key.
* Without a site, a `No` query sets the live bit and proceeds. The
  old implementation inserted both keys in this case. From then on
  both versions skip every visit for this definition. The state of
  the allowed bit becomes irrelevant.
* With a site, both versions check the same key, inserting the `Yes`
  counterpart for a new `No` visit. Both bits are unchanged.

This proves equality of the skip decisions for arbitrary input traces
under the collection semantics. It assumes that `LocalDefId` supplies a
unique, valid nonnegative index and allocations succeed. It says
nothing about the cost of storing sparse indices or other compiler code.

## Executable checks

[state_check.py](state_check.py) extracts the two method bodies from
the locked source and the result of applying the patch. It embeds them
in small structs holding the relevant fields in [state.rs](state.rs)
and links the stage-0-built index, span and data structures libraries.
The harness calls these methods directly. It does not simulate the rest
of the compiler.

With one definition and two concrete sites plus an absent site, a visit
has six possible forms. The driver enumerated all **36 reachable pairs
of membership states** and tried all **216 outgoing transitions**.
It also compared 200,000 visits using many definitions and indices
around machine-word boundaries and up to 1,048,576. The skip decisions
agreed in these checks. Two deliberately wrong edits were detected in
two visits each. For the first, an allowed visit wrongly blocks a later
ordinary scan (trace 1, 0). For the second, collapsing distinct sites
wrongly blocks an allowed site-specific visit after a site-free one
(trace 1, 3). The codes are defined in `input` in the Rust driver.

## Repeating the measurements

Use the same setup as the [parser experiment](../README.md) in a
dedicated scratch area. The optional `--liveness` flag collects two
more inputs and the 241 differential probes with exactly the same
compiler as the primary comparison for Whole and Both. In the
collection run, [spot.py](spot.py) consumed the very same frozen
compilers. For Whole we ran this check concurrently on another CPU.
For Both we ran it after the repeated measurement on the same CPU.
The combined command below runs those checks sequentially. The second
build command varies the scan representation. It preserves the first
six records. Use matching paths and CPU identifiers for your host.

```sh
export PYTHONPATH=src:case:abi:mechanism:factorial:replication:repair
temp=$(mktemp -d)
python repair/rebuild.py "$temp/lab" "$temp/path" \
  --jobs 2 --profile-core 3 --liveness "$temp/context"
python repair/liveness/state_check.py "$temp/lab" "$temp/state.json"
python repair/rebuild.py "$temp/lab" "$temp/candidates" \
  --jobs 2 --profile-core 3 --liveness "$temp/context" --extension
```

The first command also prepares dependencies for the other two.
The scan check requires the locked, unedited liveness source at its
starting point. The recorded check was made during the Whole build,
after its three supporting libraries had compiled. Different builds
can give different library digests. The source and output checks are
separate from numerical performance comparisons.
## Offline verification and output units

Run `python -S src/liveness_results.py` from `rollups/` for the archived
inputs. To score a fresh run, add `--original "$temp/path" --candidates
"$temp/candidates" --probes "$temp/context" --output "$temp/tables"`.
To supply fresh source measurements for the true parent and replacement
use `--source` with a directory containing `observations` and `linked`
as in [the factorial experiment](../../factorial/README.md). The plain
Python checker independently enumerates the state pairs and both
counterexamples. It checks the release manifest and recomputes the
performance decisions without invoking the compilers. To verify a
new native-state test, compare the `output` field with the archived
[state.json](state.json).

* `paired.csv` gives the 17 inputs per comparison, including two
  separately measured lint conditions. Changes here are new minus
  old as a percentage of the old count. `activation.csv` uses absolute
  savings (old minus new). The contrast is savings under blanket
  suppression minus savings with only the import lint allowed.
* `requirements.csv` uses the earlier five-input policy. The reference
  is the true pre-merge parent, with the two output treatments kept
  separate. `five_inputs.csv` also includes Whole and R-111 as
  comparisons. `libraries.csv` gives changes from Whole.
* `behavior.csv` summarizes the three suites for four pairs.
  `outputs.csv` records the comparisons per file, and `symbols.csv`
  and `extended_behavior.csv` record the additional checks. The field
  suite and the earlier 101-file suite share one source file, listed in
  `inputs.json`. The syntax invocation is different. Never total the
  three row counts as distinct programs.
## Outcome

The [activation test](results/activation.csv) changed only the lint
allowance within each version. Positive savings mean fewer instructions.

| Change | Saved with blanket allowance | Saved with imports alone | Difference | Range of differences |
|---|---:|---:|---:|---:|
| Whole → Split | 7,028,752 | −2,322 | 7,031,074 | 7,031,064 to 7,031,079 |
| Both → Joint | 6,439,181 | 5,774 | 6,433,407 | 6,433,392 to 6,433,412 |

For these two changes the [largest observed median increase](results/paired.csv)
across the other recorded costs was 0.0152% on the derive documentation
input for Joint. The early syntax and diagnostic comparisons and the
241-file field suite showed [no change in outputs](results/behavior.csv)
or crashes. Both new compilers retained the [four witnesses](results/extended_behavior.csv).
See also [Rust's upstream test driver](../ui/README.md).

With executable Hello output, the [primary comparison](results/five_inputs.csv)
for Joint relative to the original parent gave +0.229% (debug Hello),
+0.092% (optimized Hello), −0.047% (unused), +0.029% (derive) and
−0.136% (eight-segment path). The original 0.2% requirement still
failed. The debug case was over even with favorable extremes. The
optimized case also crossed the cap on unfavorable extremes. At 0.5%
every case passed in both comparisons and on the medians. Split alone
still missed the original symbol and path **cost** targets, even
though the corresponding behaviors survived.

While scoring, we corrected the filter on the symbol output table
to use its existing `variant` column. The other tables use `version`.
Both candidate labels are required in each retained table. This
correction did not change the runner or observations.
