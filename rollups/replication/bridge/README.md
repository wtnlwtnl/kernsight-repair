# Official CI binaries paired to the full-subset source experiments

The [design](PLAN.md) fixes the alert lists, original version roles
and comparison rules. Each cell compares the service with **two**
local experiments. The [source study](../../powerset/README.md)
and its [two controls](../../controls/PLAN.md) build from source.
The additional runs here use Rust's own prebuilt CI packages.

## Recheck the archived runs

From `rollups/` with Python 3.13, the subset inputs and this archive,
run the block below. No network, Rust or additional packages are
needed. First run the main offline check to audit the source builds
and reconstruct the menus as well.

```sh
for event in 162859 164224 166613
do
  KSR_ROLLUP=$event python3 -S src/bridge_results.py
done
```

Each event has four [tables](results).

* `ci` contains the six triplicates per key, mapped to source masks,
  with command hashes after replacing the local job path. An aligned
  command still operates on different toolchains and dependencies.
* `effects` gives median shifts relative to the corresponding P and
  bounds over all repeat combinations, in basis points. The service
  contributes one reported count per revision and key. These bounds
  describe the recorded runs only.
* `signs` separates rollup/parent from the four individual additions.
  Counts are paired within key and revision. The `both` columns
  refer to the same two local conditions regardless of row.
* `panels` holds best single and union counts. The excess is in
  configurations. For `require_w=1` only keys still passing the
  rollup criterion can contribute a member match. Original, retained,
  lost and new count PR–key pairs relative to the original service
  flags. The denominator for a coverage rate is `used`. A zero
  denominator is undefined.

## Comparing identities across both local builds

After regenerating the tables for all three rollups, run
`python -S src/bridge_pool.py`. The [comparison](../../src/bridge_pool.py)
checks each margin independently against the three panel files.
This additional summary was designed after seeing the first two
rollups. We retained the original classification rules.

* A `rollup` identity is a pair of rollup and configuration.
* An `addition` identity also includes the identity of one PR.
  The four positions on one rollup are distinct from the four
  positions on another, even when their workload identifiers match.
* A `joint` match requires both the addition and that rollup to
  meet the local criterion for the same configuration.
* The reference always uses the observed service alerts. For
  `cutoff`, `positive` and `20bp` only the **local** classifications
  vary. The two local methods can retain the same number of service
  alerts and agree on none of the matched PRs. Check `both_retain`,
  `neither_retains` and `shared_new` separately.

## Measure from scratch

Use a pinned x86-64 Linux CPU with the [CI replay](../README.md)
prerequisites, an installed Rust compiler for Cargo fetch, a private
empty scratch path per event and available CI packages. No compiler
build is required. The usual precautions for compiling third-party
source and dependencies apply. Prefer an isolated disposable machine.

```sh
export PYTHONPATH=src:case:abi:mechanism:factorial:replication:powerset:confirmation
export KSR_ROLLUP=164224
taskset -c "$CPU" python3 replication/bridge/run.py "$LAB" "$OUT" --prefetch "$RUSTC"
python3 -S src/bridge_results.py --measured "$OUT" --output "$ANALYSIS"
```

Set `CPU` to an available CPU number, `RUSTC` to an absolute compiler
path and `LAB`, `OUT` and `ANALYSIS` to separate paths outside this tree.
Repeat with `162859` and `166613` and fresh paths. `--prepare-only`
is available for checking the suite and fetching dependencies. The
normal mode verifies archive hashes against the release. `--record`
was used for first acquisition. No new build should replace a
missing historical package in this comparison.
