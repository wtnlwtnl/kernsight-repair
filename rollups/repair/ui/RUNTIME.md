# Execution check for positive test cases

21 December 2026 UTC, before using `--run auto` for any positive directive.
By this point we have seen both sets of compile-only outcomes without
the library link, the linked outcomes on Whole, some linked batches on
Joint and the original execution checks for expected runtime failures.
The compiler snapshots, test driver and test set remain fixed. This is
an exploratory response to a limitation of compile-only comparisons.

## Selection and outcome

From the same 2,110 sources, take all files containing a complete line
that, stripped of surrounding whitespace, reads `//@ run-pass`.
Comments mentioning the old directory name do not qualify. The [209 files](run_pass.json) include 104 in macros, 47 in
imports, 32 in parser, 20 in resolve, five in lint and one in
feature-gates. Include the file marked as a known bug and let the driver
interpret flags, ignored cases, auxiliaries, revisions and editions. Keep
the two groups of `run-fail` tests in the [original design](PLAN.md)
separate. No changes to expected outputs.

Use the same exact filters, clean directories, linked standard library
sources and upstream harness as in the second condition. Use `--run auto`
for these inputs. Compare results by file and revision for Whole and
Joint, against each other and against the original linked, no-execution
runs. Preserve all failures and ignored outcomes. The unit is a requested
test revision. A harness pass certifies only its own expectations. Some
directives can suppress execution, so the count of passes cannot be
reported as a count of test executables launched. Do not add this count
to the original 2,148 to estimate coverage.

## Replay

Run only in an environment intended to build and execute the pinned Rust
tests. We checked the directives, runtime-related operations and inputs.
The driver receives an explicit environment without inherited credentials.
It uses a scratch home, offline Cargo and the same test helpers as the
original runs. The archive scorer does not execute Rust code.
Using the environment and tools in the [replay instructions](README.md),
after the original linked comparison, run

```sh
python repair/ui/upstream.py "$out/lab" "$out/builds" "$out/packs" \
    "$ui/target/debug/compiletest" "$ui/pass-scratch" "$ui/run_pass" \
    --labels whole joint --rust-src --positive-controls
python -S src/runtime_pass.py --observed "$ui/run_pass" --linked "$ui/linked" \
    --builds "$out/builds" --output "$ui/tables"
```

To score the archived records alone, use `python -S src/runtime_pass.py`.
It verifies the paired estimates from the linked pass, roster, revisions,
harness, trial code hashes in the manifest, helper and compiler identity.
The collector checks the source code against the hashes during live runs.
## Accounting for the upstream directory marker

As in the original comparison, the driver did not discover the six
files under `imports/issue-26873-multifile/`. All six had a positive
directive. We corrected the offline join to compare its roster against
the discovered subset after observing this count. The collection
already checked the directory marker for each batch. The test list
and the observed outcomes are unchanged. This leaves 203 files and
205 revisions after expanding the two files with `std` and `core`
directives. Both harnesses report 205 passes on these revisions.
The [runtime comparison](results/runtime_selection.csv) matches both
follow-ups to the linked cases by file and revision. It checks that no
revision occurs twice across selections, requires the same two initial
statuses and counts control revisions that failed on both compilers in
the linked pass. A status difference under automatic execution includes
a change from success to ignored, even without a new failure.
