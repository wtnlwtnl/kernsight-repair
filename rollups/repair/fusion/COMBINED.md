# A single diff from the Rust rollup to the measured Fuse compiler

[Patch](from-165760.patch) · [before and after digests](from-165760.json) · [verification](compose.py) · [Rust MIT terms](../RUST-LICENSE-MIT.txt)

The starting point is [Rust #165760 at 6f1c7ee](https://github.com/rust-lang/rust/tree/6f1c7ee0ec0ea64802f4b7a184b63b7efb645b3b). The patch changes six compiler files directly on the merged source. It yields the source measured as [Fuse](builds/fuse.json). It does not include the slow comparison code in [check.patch](check.patch), the experiment harness, bootstrap settings or edits to the tests. Applying it on top of Joint would repeat changes.

## What to review

| Final path within `compiler/` | Reason |
| --- | --- |
| `rustc_codegen_ssa/src/back/symbol_export.rs` | Use the upstream alternative for the Windows symbol repair. |
| `rustc_parse/src/parser/mod.rs` and `rustc_parse/src/parser/path.rs` | Pass a lookahead result between the two decisions about a path separator. |
| `rustc_passes/src/dead.rs` | Preserve the field-read diagnostic while distinguishing an unconditional visit from one whose result depends on context. |
| `rustc_codegen_ssa/src/base.rs` and `rustc_codegen_ssa/src/back/linker.rs` | Prepare exports and linker entries together when both are needed. |

The first change comes from reversing the compiler part of [#165458](https://github.com/rust-lang/rust/commit/ceb2a180e363ac2effac67b53cc18e35bd9935f0) and applying the compiler part of [#165881](https://github.com/rust-lang/rust/commit/c69841becc93c6ca137be13141b0a39a5bf30765). One context line of the second diff needs adapting to the older tree. The [original patcher](../../factorial/trees.py) checks that added and removed lines remain unchanged. Several paths in the two commits cancel out. The other changes are [Peek](../peek.patch), [Split](../liveness/split.patch) and [the shared traversal](fuse.patch). [#166264](https://github.com/rust-lang/rust/pull/166264) also optimizes the dead-code scan upstream. See the [later-version comparison](../indexed/README.md).

## Verify without compiling Rust

Run from `rollups/`. The first operation works on the review copy alone. With a matching copy of Rust, the second operation checks the six original and final digests using Git to apply and reverse the patch in a temporary directory. It does not edit the checkout.

~~~sh
python -I -S repair/fusion/compose.py --check
python -I -S repair/fusion/compose.py --tree /path/to/rust-6f1c7ee
~~~

For a source-level reconstruction without a checkout, supply the four original inputs `src.tgz`, `backtrace.tgz`, `A.diff` and `R.diff` listed in [resources.json](../../factorial/resources.json). The command below permits downloading absent inputs. Omit `--fetch-missing` for an offline check. This mode uses Git, Python and the requests package.

~~~sh
python -I repair/fusion/compose.py --archives ../rollup-sources --fetch-missing
~~~

We used the archived inputs and compared 5,611 file digests at each stage with the recorded source fingerprints. The scope matches the original build experiment. It covers the compiler, libraries including backtrace, rustdoc, root Cargo files, stage zero specification and version file. This check also rebuilds the combined diff, compares it with the released bytes, and applies and reverses it independently. The file digests concern raw bytes with LF line endings. They do not imply reproducible binaries.

## Trying it on another disposable tree

In a separate clean checkout of revision `6f1c7ee0ec0ea64802f4b7a184b63b7efb645b3b`, run `git apply --check /path/to/from-165760.patch` before applying the patch. For comparable measurements follow the [build and probe procedure](README.md). A compiler built with different bootstrap or optimization settings can give different results.

This is an experimental combination for a historical revision. Checking the patch alone says nothing about correctness or speed. The [upstream cases](UI.md) compare status against Joint, including common failures, and the performance tests depend on output type. The symbol checks are not an execution test on Windows. We have not submitted this combined patch upstream.
