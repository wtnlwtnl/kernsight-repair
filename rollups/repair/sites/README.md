# When a generated method reads hundreds of fields

[Development question and fixed tests](PLAN.md) · [Patch against #166613](inline.patch) ·
[Untimed verification build](verify.patch) · [Test manifest and source hashes](inputs.json)

The change is to two data structures in the Rust compiler.
The [existing indexed optimization](../indexed/README.md) records
which definitions the compiler has already traversed. Our edits
here concern which sites should appear in a diagnostic. A single
`#[derive(Clone)]` on a wide tuple can associate one generated
method with many fields. Keeping a separate allocated set and an
allocated vector for each such field is a candidate cost.

## Semantics that the edit must preserve

For a given field distinguish **no recorded use**, **a nonempty set
of trivial sites**, and **ordinary use**. An ordinary use clears any
sites and dominates all further uses. Each snapshot exposes the current
site set in Rust's order of definition-path hashes. The two snapshots
can have different contents. An optimization based on the total number
of sites in a program or a presumption that there can be only one
reader of a field could lose a diagnostic.

The [collector change](collect.patch) represents a singleton by its
site ID. A second reference from that same site leaves the singleton
unchanged. A distinct site promotes it to a hash set containing both.
Thereafter the original insertion rule applies. The base state is
empty, so these cases preserve the represented set by induction over
the insertions. The cases for ordinary use and subsequent trivial uses
of a live field are unchanged. A clone preserves the representation.
The singleton needs no sorting. Sets with two or more sites take
the original sort path. This reasoning assumes the same input visits
and the usual uniqueness of definition-path hashes.

The [snapshot change](store.patch) keeps an ordered list of length one
inside the vector object. Longer lists can still allocate. Both
vector implementations compute Rust's stable hash over the element
slice in this revision. That is a requirement on the snapshot, even
if printed messages look identical. The combined [Inline](inline.patch)
uses both edits. The name refers to storing an ID in the containing
object, unrelated to function inlining.

## Evidence and counting

* The separate checker retains a copy of the earlier map. On each
  snapshot it checks equal domain size and verifies that every old
  field has the identical ordered list of sites on the new side.
  The output counts singletons, larger entries and field-site pairs.
  If a field occurs in both snapshots it is counted twice. A run with
  no snapshots supplies no equality evidence.
* The 15 [generated tests](../../src/site_inputs.py) vary tuple width
  and number of derives. The remaining fixtures repeat a field within
  a trivial reader, then vary the number of readers and optionally add
  an ordinary read. Check actual diagnostics, including warnings from
  a successful build. The full UI comparison reuses the baseline in
  [the scan study](../indexed/README.md).
* Let W, C, S and I be costs of the reference, Collect, Store and Inline,
  in instructions. Savings are W minus the respective variant. The
  departure from the sum of separate savings is C + S − W − I. Each
  possible assignment uses the **same** W throughout, including in
  the denominator for relative differences. The analysis enumerates
  all 81 assignments of measured repeats. These are bounds within
  the observed data. The 13 configurations use only three programs.
* Rust code and patch context are subject to the
  [upstream license](../RUST-LICENSE-MIT.txt). This work does not
  count the optimization of visited definitions as our contribution.

## Reproduction

From `rollups/` run `python -S src/site_results.py` for the retained
measurements. A fresh trial requires the [four-member study](../../powerset/README.md)
on #166613 and the [paired trials](../indexed/README.md). Use the
same paths and settings as the paired trials. Use the fresh subset
run as the baseline, keeping its `builds` and `observations` under
`$series`. Keep the released data separate. Choose available cores.

```sh
export KSR_ROLLUP=166613
export PYTHONPATH=src:case:abi:mechanism:factorial:replication:repair:powerset:repair/indexed
python repair/sites/lock_sites.py "$archives"
python repair/sites/compare.py "$lab" "$builds" "$packs" "$indexed" "$out" \
  --earlier-suite "$earlier" --cores 1 2 4
python -S src/site_results.py --measured "$out" --indexed "$indexed" --series "$series" \
  --output "$out/results"
```

The driver restores the original files and verifies the digest of
the whole source tree after building. The three timed compilers and
the checking compiler use separate hashed packages. Do not run the
build in a working checkout. The `--phase` option allows `build`,
`tests`, `check` and `profile` in that order.
