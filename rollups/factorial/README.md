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

## Measured results

[The observations](observations) and [link measurements](linked) contain
714 instrumented runs, 540 in the original design and 174 in the output
sensitivity. [correspondence.csv](results/correspondence.csv) aligns
the original role of each input with the isolated effect and eight
backgrounds. Transfer is imperfect. The derive documentation example
changes direction between the service and the local isolated build.

For executable output, removing A, B and D gives the unique minimum
at 0.2% across all five tasks. It loses the symbol fix. Requiring the
six i686 names rules out every pure removal. Admitting R makes R-010
the unique minimum, with B and D absent. Only A-111 and R-111 preserve
all four witnesses. Both have an eight-segment cost more than 3% over
the parent. [Critical values](results/critical.csv) and the
[decision explorer](../interventions.html) let a reader change the policy.
These are finite choices. The independently developed [source
edits](../repair/README.md) were not used to compute the table.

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

### Pairing the modes

[paired_mode.csv](results/paired_mode.csv) is an exploratory comparison
of each edit with exactly the same compiled binaries in both output
modes. It replaces the original W object measurement with the one from
the repeat build. We checked each binary digest against the link record.
For a change from a left version to a right version, let L be the ratio
of right to left counts for link and O the ratio for object. The table
reports 10,000 times (L/O − 1) along with the least and greatest such
excess across the observed ranges. In contrast, the object-only decision
experiment uses the first W build throughout, as originally planned.
Each comparison fixes the compiler pair, optimization level and input.
Counts cover compiler work preparing the output. The external linker
runs in another process.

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
