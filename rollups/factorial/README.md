# Varying four members of Rust #165760

[Source plan](PLAN.md) · [Output sensitivity](LINK.md) ·
[Scoring rules](../DECISIONS.md) · [Input locks](resources.json) ·
[Expected source trees](tree_hashes.json)

The roster, commits, affected fixtures and build order are fixed in
[design.py](design.py). With 20 other PRs present, `A-111` is the whole
merge. In the first position A retains #165458, Z removes it, R uses the
alternative from #165881. The last three bits retain or remove B (#164217),
C (#165569) and D (#165047), respectively. The 24 states are compared with
the true pre-merge parent and four isolated additions on that parent.
`Z-000` still includes 20 PRs. `repeat` rebuilds the original whole merge
after the 24 states. This distinguishes source versions from build counts.

## Offline analysis

From `rollups/` run `python src/factorial_results.py`. The script verifies
the version identities, compiled trees, input and executable hashes, the
shuffled workload order, repetitions, structural diagnostics and the
correspondence of object and link results. See [the Windows
tests](../abi/README.md) for the common prelude. Only the predeclared name
checks and additional witnesses determine eligibility. Raw logs preserve
failures. The source changes leave upstream UI expectations external.

In the tables, `pairs` and `ranges` compare presence and absence while
holding the remaining bits fixed. `from_parent` uses the actual parent.
`decisions` gives every minimum and tie. `critical` gives the greatest
excess across the protected inputs per version. `errors` distinguishes
predictions evaluated on the common holdout from data used in the fit.
`prediction` covers the 11 states with at least two removals. None of
these predictions is fitted on the alternative implementation.

## Fresh source experiment

Use an isolated x86-64 Linux environment following the
[general instructions](../REPRODUCE.md). Use actual CPU indices of the
host. With fewer cores reduce the number of build jobs and change the
profile index. A scratch path without spaces avoids quoting problems in
the bootstrap tools. The lab must be empty or a previously initialized
workspace for this same study. Do not pass a source checkout.

```sh
export PYTHONPATH=src:case:abi:mechanism:factorial
temp=$(mktemp -d)
python factorial/run.py "$temp/lab" "$temp/observations" \
  --profile-core 3 --jobs 3 --link-output "$temp/linked"
python src/factorial_results.py --measured "$temp/observations" \
  --linked "$temp/linked" --output "$temp/tables"
```

The runner downloads sources by digest, audits the parent and bundle,
applies the selected isolated changes in a dedicated tree, invokes
`x.py build --stage 1` with [the build flags](boot.toml.in), and profiles
a frozen snapshot while the next build runs. Link mode uses the same
compiler and hello input, changing the output option. On the collection
host, the extra link-mode runs started separately on the same profiling
CPU after the first object comparisons. They use the repeat in place
of the initial whole. The combined command runs both modes in sequence
on each frozen snapshot. Interleaving need not reproduce process order
between modes. Comparisons within a mode are always across versions.

The initial build may require remote dependencies. The stage-0 compiler,
standard library and Cargo archives, a common CI LLVM, the backtrace
submodule, benchmark sources and patches are locked. Version availability,
tool versions, paths and build layout can affect counts. These local
compilers differ from the optimized official CI binaries.
