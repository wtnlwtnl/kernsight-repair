# Complete local panels on a fixed budget

[Design](PLAN.md) · [Eligibility on both windows](inventory.csv) ·
[All selected keys](keys.csv) · [CI revisions and order](versions.csv) ·
[Hashes of benchmark trees](inputs.json)

The question here is whether additional matches can appear on a fresh
machine in a group selected without looking for member results. The
[other experiment](../PLAN.md) selects one contrast in each of the
31 known positive panels. The intersection contains one rollup, #163111.
The collections are separate. This check fixes the flagged configurations
from the service and measures the parent, whole batch and **all** changes
in isolation on each configuration. It does not test new keys or
add missing local results to the service denominator. A number in
`service_matches` is a PR, not a local judgment. When `coverage` is
`absent` the blank means unknown. When it is `complete` the blank
means that none of the observed PRs matched.

## Findings

At 0.2%, 15 of the 27 increases recurred on the local whole rollup.
Four of the nine rollups retained at least two. Of these four, only
#163111 showed additional matches using medians. Its one extra
match held for all choices of repeats. #162742 could gain up to
two in the same check. Neither rollup was missing service data.

In the six panels without service comparisons, only two retained at
least two increases. At 0.2% the best single member and the union
tied throughout those six, including all choices of repeats.
At 0.1%, one of the six showed a gain on medians. These are
measurements on affordable panels, with a different machine,
under a specified margin. They do not resolve the missing original data.

## Deriving the range

Write one row per member and one column per service key. For each
possible observed parent cost on a key, consider two scenarios.

* If any whole-merge repeat falls short of the margin over that
  parent, a column of zeros is possible.
* If any whole-merge repeat passes, label each member as a match
  for all repeats, a match for no repeat, or free to take either
  value. All combinations of the free entries are possible for
  this particular parent and whole-merge decision.

Remove duplicate column types. Take the Cartesian product of the
types across keys, preserving the coupling *within* keys. Apply
the [sharp bounds](../../src/bounds.py) to each such matrix and
take the smallest lower and largest upper bound. Every choice of one
observation per cell is represented. Conversely, any permissible
matrix is realized by the corresponding parent and whole-merge choices
and a qualifying or disqualifying run of each member as needed.
This proves attainability for the stated choice set. For example,
if two members always cost the same on a key, uncertainty in the
parent alone cannot make just one of them pass. An independent
per-entry flip could break that constraint.

The range allows repeat choices to differ between keys. It measures
sensitivity within the recorded runs, with no assumption about the
probability of more extreme values on another run. The [tests](../../tests/test_small_panels.py)
also enumerate actual counts on small generated panels, including
a case in which only the middle parent observation supports a gain.

## Overlap with one earlier contrast

After obtaining the panel for #163111 and before finishing #162742,
we added a descriptive alignment for the one key common to this sample
and the selected-contrast study. This comparison was prompted by
the result. On #163111 both the original service and the full local
panel show an additional match. The individual PR chosen in the first
study does not account for that local gain.

The `small_overlap` table joins every version on the check of
`include-blob`, key 243. Five rows have an earlier run as well. We
require agreement of compiler and package identities, source input,
captured arguments and tool settings on these rows. Positions, CPU
assignments, absolute paths and observations can differ. Shifts are
in basis points against P within each run. At least 0.2% is required for
the primary local comparison. The service uses its original threshold.

| Individual change | Service | Local, selected versions | Local, all versions |
|---|---:|---:|---:|
| [#163083](https://github.com/rust-lang/rust/pull/163083), previously selected | +0.143% | +0.003% | +0.005% |
| [#163108](https://github.com/rust-lang/rust/pull/163108), also a service match | +0.441% | Unmeasured | +0.442% |

Both showed an increase under the original service rule. Only
#163108 cleared 0.2% in either the service data or the complete
local panel. On two documentation configurations [#163107](https://github.com/rust-lang/rust/pull/163107)
remained the leading member. In the local panel, this member does
not pass the threshold on the check. Testing the previously selected
addition alone would miss the other member reproducing the increase.

## Recalculation

From the study root run

```sh
python -S src/small_inputs.py
python -S src/small_panels.py
```

The first command checks both frozen archives and recreates the
roster and one-pass budget. The second checks identities, archive
digests, input digests, worker count, profile, captured arguments,
scenario setup and all three positive counts per triplicate. The
output tables under `replication/results` are `small_costs.csv`,
`small_keys.csv` `small_panels.csv`, `small_totals.csv` and `small_overlap.csv`. The `distinct` rows only
revisit the rollup containing both solver labels. Substitute them
for #167679's `all` rows to avoid including that pair twice.

## Optional new runs

Use the [Linux setup](../../REPRODUCE.md). Choose an allowed CPU in
place of 0 and an absolute path to a trusted compiler for the locked
fetch step. Use dedicated empty scratch directories outside this tree.
Run only in a disposable environment where public compiler artifacts
and benchmark builds may execute.

```sh
export PYTHONPATH=src:case:replication:confirmation
taskset -c 0 python replication/small_runner.py "$lab" "$out" \
  --prefetch "$rustc" --prepare-only
taskset -c 0 python replication/small_runner.py "$lab" "$out"
python -S src/small_panels.py --observed "$out" --output "$recomputed"
```

By default the runner verifies downloaded CI archives against the
original records. The initial collection used `--record`. One can
repeat individual events with `--events` followed by rollup numbers.
The program resumes complete files and validated per-key progress in
the same output directory. Recheck availability of upstream binaries
before committing to rerunning the study. A changed compiler is not
an interchangeable replacement.
