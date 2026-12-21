# Targeted parser differential checks

21 December 2026 UTC. When adding this check, the unmodified build is
being profiled and a second compiler has finished building. We know the
patches and the motivation for the span change. The generated files
below have not been run. We want a check that calls the cached branches
and stresses error recovery. The 856 UI files were selected by the
presence of a separator alone, and could miss a changed parse. No
performance target changes.

* Generate a Cartesian product over six positions (expression, type,
  import, pattern, bound, macro argument parsed as a path), three
  prefixes, one to four consecutive colons and twelve continuations
  including empty input, import couplers, generics and punctuation.
  Use printed unexpanded syntax trees, a separate edition-2021 compiler
  invocation per string, including both valid and invalid strings. In
  the macro-token position do not infer expansion from a printed tree.
* For a separate expansion check, a macro emits `a::b::c`. Vary each of
  the five tokens between a macro-body literal and an invocation token.
  Also vary the order of the invocation tokens, keeping the expansion
  in path order. Check a correct use and an intentional type mismatch
  for each. Inspect status, diagnostics and primary error positions in
  metadata-only compilation. A position change for the removed version
  would show that this suite can detect a loss of behavior. Keep the
  duplicate expansions arising from different macro patterns.
* Schedule the six original versions. Compare to the unmodified rollup.
  Check compiler digests against the measured versions. Count process
  failures and internal errors independently of equality. Compare the
  stdout and stderr byte digests, preserving differences. Report parse
  success and error counts separately, without adding this generated
  set to the number of real inputs. Keep this separate from tests of
  the later dead-code optimization, which does not edit the parser.

This is a finite regression check of a few localized edits, with no
claim to cover all grammar rules or macro hygiene.

## Repeating and interpreting the check

See [the finite input generator](../src/syntax_inputs.py) and
[the runner](syntax.py). There are 864 unexpanded syntax inputs and
128 expansion checks (116 distinct source files). The macro product
has duplicates when fewer than two tokens are supplied by the caller.
The unexpanded set contains 144 token-tree cases. Acceptance by this
invocation says nothing about expanding the macro.

We started this check after starting the six-build process. The first five checks
used the frozen compiler for the corresponding version during
profiling, on another CPU. For Both we used the same frozen snapshot
after the repeated cost measurements. See the [collection note](README.md#collection-note). The analysis compares the binaries and the
generated source digests before evaluating the recorded differences.
No timing result is taken from this generator. To collect it as part of
a new six-version rebuild, supply `--syntax "$temp/syntax"` to
`repair/rebuild.py`. It runs on the same snapshot after profiling that
version. Do not use this option with `--extension`. Alternatively, for
any one of the frozen snapshots, use the environment described in the
[reproduction guide](../REPRODUCE.md) and run

```sh
python repair/syntax.py "$lab" "$temp/syntax" whole --compiler "$path_to_whole_snapshot"
```

The remaining labels are `removed`, `inline`, `ordered`, `peek` and
`both`. To check all six together, use

```sh
python -S src/syntax_results.py --probes "$temp/syntax" --observed "$temp/observations" --output "$temp/tables"
```

A difference in a diagnostic, even if the error status is unchanged,
is a change in behavior. We preserve both sets of primary locations for
macro cases. Hash equality is checked on the complete output bytes.
## Outcomes

* On all six compilers, 224 of the 864 direct parses exited with zero
  and 640 with one. None crashed. Their status and output digests
  agreed with Whole in each comparison.
* The macro cases produced 64 successes and 64 expected rejections
  on every compiler. The 64 rejections comprise 58 distinct source
  texts. Removing D changed the reported primary span on **22 distinct
  sources**, with no status change. For instance, in
  `macro-00011-0-1` the start on line 3 moved from column 48 to 40.
  The end stayed at column 54. No other build changed any of the
  observed status or output fields.
* This synthetic check differs from the separate 856-file syntax
  comparison. See [all groups](results/generated_syntax.csv) and
  [the changed cases](results/generated_differences.csv). The
  `distinct_` columns and the last two source counts before `success`
  use generated input bytes, so a second route to an identical program
  does not count as another changed source.
