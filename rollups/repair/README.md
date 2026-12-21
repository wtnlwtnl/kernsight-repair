# A forward edit for the compiler's path diagnostics

[Plan](PLAN.md) · [Candidate](ordered.patch) · [Inlining baseline](inline.patch) ·
[Direct test](differential.rs) · [Input manifest](manifest.json)

These experimental patches apply to the complete source of Rust
[#165760](https://github.com/rust-lang/rust/commit/6f1c7ee0ec0ea64802f4b7a184b63b7efb645b3b).
The context comes from the Rust project, copyright The Rust Project
Contributors, under its [MIT license](RUST-LICENSE-MIT.txt). No patch
has been proposed to or accepted by the Rust project.

## Why the guard is sufficient

The compiler stores many source ranges directly in 64 bits. In this
version the [inline-context encoding](https://github.com/rust-lang/rust/blob/6f1c7ee0ec0ea64802f4b7a184b63b7efb645b3b/compiler/rustc_span/src/span_encoding.rs#L34-L44)
has no parent and carries a start, a length and a syntax context.
[The ordinary join](https://github.com/rust-lang/rust/blob/6f1c7ee0ec0ea64802f4b7a184b63b7efb645b3b/compiler/rustc_span/src/lib.rs#L1182-L1209)
already handles two such ranges in the same context efficiently. It
computes both extrema to support either source order.

Write the two valid ranges as `[a,a+s)` and `[b,b+t)`. The candidate is
specific to the path accumulator. It accepts only two inline ranges with
zero context and `a <= b`. Hence `b+t-a` is nonnegative. If `s <= b+t-a`,
the outer range is exactly `[a,b+t)`, including adjacent, overlapping
and zero-length ranges. The ordinary fast path must use the same two
endpoints. The candidate returns early only if the result fits the
original encoding. Otherwise it calls the original function with both
inputs unchanged. The guard never unpacks a parent-bearing span or
reads span locations through a tracked callback. Non-inline and
macro contexts keep the general implementation. The patch leaves the
number and order of joins unchanged, including joins for separators.

This is a reasoning argument about the checked-out implementation.
It assumes valid ranges as does the existing join. The differential
driver links the actual built library and compares both returned
`Span` values for equality. It covers root contexts with and without
parents, long and short spans, reversals and boundaries. Two additional opaque
syntax marks exercise non-root joins, including a context allocated
after the 16-bit limit. They have no metavariable substitutions. The
compiler's macro diagnostics cover real expansions separately.
See the [bit-vector check](GUARD.md) for the assumptions and controls.

## Reproduction

The [general requirements](../REPRODUCE.md) and
[factorial host instructions](../factorial/README.md) apply. Use an
empty dedicated scratch directory, or the corresponding factorial lab
after its work has finished. The runner prepares the fixed compiler
sources. Each edit is applied in that private copy and restored before
selecting the next one. The code verifies every touched file and the
digest of the full input tree, including the version without D.
The differential driver expects the pinned Cargo build layout. A
different host configuration can require adapting its library search
paths.

```sh
export PYTHONPATH=src:case:abi:mechanism:factorial:replication:repair
temp=$(mktemp -d)
python repair/rebuild.py "$temp/lab" "$temp/observations" --jobs 2 --profile-core 3 \
  --syntax "$temp/syntax" --liveness "$temp/probes"
python src/repair_results.py --observed "$temp/observations" --output "$temp/tables"
```

Run `python src/repair_results.py` from `rollups/` to analyze the
released observations. `behavior.csv` lists the counts and targeted
checks. `diagnostics.csv` compares process status, standard output and
standard error against Whole, replacing only the absolute lab root.
`runs.csv` preserves total instruction counts and self counts of selected
out-of-line function symbols. Inlining can move work between symbols.
Use the total for all cost comparisons. `contrasts.csv` reports the
percent change from Whole, with the most favorable and adverse comparisons
between the run ranges. `summary.csv` counts both directions and
distinguishes complete triplicates from eligibility. A positive number is
an increase in compiler work.

The unmodified diagnostic sources are run directly under a single
invocation, without auxiliary crates, revision flags or a compiletest
harness. For this reason a match on all of them would support consistency
on these invocations only. The 18 standalone modules are parse-only
probes. They were chosen from the pinned benchmark archive by filename
hash before timing the patches. Two versioned directories, ripgrep and
unicode-normalization, have no file in the declared size and path range.
## Second repair and combined check

[Extension plan](PEEK.md) · [Reuse a path lookahead](peek.patch)

The same runner includes the two new versions Peek and Both after
the four original builds. Peek leaves all the path-span joins intact.
Both also takes the R alternative from the original source experiment.
The [extended input list](manifest.json) adds the regular syntax inputs,
the excluded oversized test and the checksums of six crate archives.
It preserves the earlier workload selection, builds, direct driver
and hashes for the four original versions.

For a fresh run keep the two original factorial observation directories
under a common directory called `factorial`, or use the released versions
already in this branch. In addition to the commands above, run

```sh
python src/peek_results.py --observed "$temp/observations" --source factorial --output "$temp/tables"
```

The separate checks produce the following tables.

* `extended_behavior.csv` counts differences from Whole for printed
  syntax and diagnostics. `syntax.csv` gives one row per source and
  version. Status zero, a printed tree, equal output and absence of a
  crash are separate observations. The 856 syntax sources and 101
  diagnostics may overlap. The syntax inputs yielded 713 status-zero
  and 143 other statuses during an invocation check on the bootstrap
  compiler before building any candidates. That run is excluded from the
  study results.
* `symbols.csv` includes the fixed cross-compilation checks. A passing
  check on the six required names does not stand in for all the checks.
* `libraries.csv` compares the metadata compilation of the six exact
  crates with Whole. Each cell is a three-run summary, with failures
  left unscored.
* `requirements.csv` reports each version's required tolerance and
  bottlenecks under the five cost checks. The row also records the four
  behavior checks as one conjunction. `five_inputs.csv` uses the
  original source-built parent, the new Whole build or the existing
  R-111 alternative as reference. Only Hello counts change between
  output modes. R-111 comes from the original 24-state menu, so
  comparisons with it also span different build runs.
* The 25 original inputs are measured first. The additional behavior,
  link-output and six-crate checks follow in the same immutable sysroot.
  The crate order is shuffled separately in each version. All
  observations are under `observations/`.
## Results of the six builds

The key comparisons were specified separately in [PLAN.md](PLAN.md)
and [PEEK.md](PEEK.md). The first four versions isolate a change to
span handling. Peek changes a different part of parsing. Both combines
Peek with upstream replacement #165881. In this table each entry is
100 times the ratio of the two medians, minus 100. Positive numbers
mean **more** compiler instructions. All three columns of path costs
and the 18-file median use the fresh Whole as the denominator. Cost
limits in the last column use the earlier true parent and the five
probes with linked Hello output.

| Build | Path 1 (%) | Path 4 (%) | Path 8 (%) | Median over 18 files (%) | Required tolerance (%) |
|---|---:|---:|---:|---:|---:|
| Whole | 0 | 0 | 0 | 0 | 3.160 |
| Removed | +0.169 | −1.977 | −3.032 | −0.036 | 2.965 |
| Inline | +0.128 | −0.018 | −0.091 | −0.022 | 3.066 |
| Ordered | −0.0002 | −0.233 | −0.348 | −0.007 | 2.970 |
| Peek | +0.384 | −2.013 | −3.194 | +0.038 | 2.965 |
| Both | +0.382 | −2.014 | −3.195 | +0.034 | 0.421 |

On the eight-segment input, the [out-of-line instruction counts](results/symbols_by_depth.csv)
attributed to `Span::to` were 2,496,244 for Whole, zero for Inline,
832,630 for Ordered and 2,496,244 for Peek. There was no variation in
these counts across the three runs. Yet Inline reduced the full count
by only 75,037 instructions and Peek by 2,633,269. Code moving to a
caller can disappear from a profile entry while still executing. A
saving elsewhere can offset a cost while leaving the profile entry
unchanged. This is one reason to test the edited version end to end on
the selected task.

The [per-input table](results/contrasts.csv) keeps the counts and
endpoints. Ordered used fewer instructions on all 18 files, but
its largest reduction there was only 0.0163%. Inline had the larger
median reduction across the files and increased Unused by more than
0.2% relative to Whole. Peek cost more on 17 of 18 files. The largest
increase was 0.1615%. Its benefit on long paths did not extend to
a path consisting of just one segment. Both also cost more on 17 files.
Across the six [metadata compilations](results/libraries.csv) the
largest increase for Both over Whole was 0.0085% after rounding up.
See [the scope summaries](results/summary.csv) and
[the direct guard check](GUARD.md).

Both **failed the specified 0.2% criterion**, including at the
favorable endpoints of the recorded triples. Its two failed probes
were debug Hello (+0.235%) and Unused (+0.421%). The other changes
relative to the parent were +0.087% for optimized Hello, +0.014% for
Docs and −0.136% for the eight-segment input. The [decision table](results/requirements.csv)
shows that it qualified at 0.5% for both output modes, even at the
unfavorable endpoints. Treating that as success at the original cap
would change the question. The subsequent
[field-read change](liveness/PLAN.md) has its own criterion.

In each version 18 of the 101 diagnostic inputs and 715 of the
856 syntax inputs exited successfully. A nonzero exit is expected on
many of these sources. With D removed, the diagnostic digest changed
for `attributes/show_spans_macros.rs`, and the printed syntax digest
changed for `parser/triple-colon.rs`. The other edits reproduced the
observed statuses and digests. There were no crashes under these
checks. The [symbol comparisons](results/symbols.csv) include target
assembly, LLVM IR and object probes. None of these checks establishes
correct behavior on arbitrary programs.

### Collection note

The original process was interrupted while measuring Both. Its
unchanged, separately sealed compiler was still available. We checked
the binary digests and repeated the entire measurement for that build,
including the earlier probes. We did not pool the interrupted runs
or pick a faster triple. Its build interval records the outer bounds
from the build and first profile announcements, as recorded in the
[observation](observations/both.json). Use the individual timing
records to audit measurement order. These records are not a benchmark
of compiler build speed.
