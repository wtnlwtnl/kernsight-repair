# Public discussion metadata

These are secondary checks. None of these fields are input to probe ordering.
They cannot establish ground truth about a defect, or the fraction of changes
that needed a revert. The compact files contain IDs and derived indicators.
They omit participant names and discussion text.

* `labels.csv` indexes non-bot comments on the original merge thread, from
  merge up to the common cutoff, containing an explicit Rustbot command
  adding `perf-regression-triaged`. We retain the command's co-occurrence
  with the literal words `noise` and `rust-timer` and any direct references
  to members in the same comment. A link may refer to an improvement, to a
  discussion or even to a rejected explanation. There is no automatic claim
  of agreement with a diagnosis. Construct links as
  `https://github.com/rust-lang/rust/pull/{event}#issuecomment-{comment}`.
* `weekly.csv` joins explicit “Merged as part of rollup” member headings
  in 20 public weekly logs dated 3 August to 13 December 2026. The first
  joined report is dated 11 October. Earlier reports often discuss a
  bundle under its own number. A heading can include changes judged to
  be noise in the prose. The section is a reporting category. Original
  links have the form
  `https://github.com/rust-lang/rustc-perf/blob/{rev}/triage/2026/{report}.md#L{line}`.
* `revert_candidates.csv` records links to earlier members in the titles
  or bodies of 38 merged Rust PRs returned by title search for “revert”
  from 1 August through 20 December 2026. `explicit` is a narrow text
  pattern, including the conventional “Rollup merge of” title. Quoted
  references and unrelated links are possible. Follow the candidate PR
  to check its rationale. Two of the candidates directly reverting a named
  member landed on their own. The other identified changes are themselves
  members of subsequent rollups. Unmentioned, differently titled, partial
  or later reversals will be missed.
* The IDs in [the diagnostic case](../case/PLAN.md) and [the ABI
  follow-up](../abi/PLAN.md) were checked in their original threads.
  A subsequent perf comparison must have the expected versions and
  its own parent. In particular, the trial version of #165881 differs
  from the member of #166059.

## Reading beyond the heading

The [exploratory join](ANALYSIS.md) was made after the #165760 case
was known. Of the 73 complete panels, 45 have at least one weekly
member heading. There are 18 positive gaps among these 45. In 12 of
those 18, at least one other member in a regression or mixed section
can add coverage beyond the best single member. This count holds for
all choices among best ties. Excluding #165760 gives 11 of 17. Six of
the 18 appear under the stricter regression-only criterion with a
member contributing additional coverage. See the [complete cross-tabulation](../results/mention_summary.csv)
and [event details](../results/mentions.csv).

[Reading notes](attention.csv) cover every one of the 23 distinct possible
additional members in those sections, with line numbers into the same
pinned revision as `weekly.csv`. These short interpretations come from
reading the adjacent prose. There was no second coder or adjudication.
Do not use them as training labels. Some headings are routine or automated
and reports can call an ostensibly regressing member harmless.

The clearest disagreement is [#165151](https://github.com/rust-lang/rust/pull/165151#issuecomment-6601391060).
The [2 November report](https://github.com/rust-lang/rustc-perf/blob/ee091931ffa5a28947ea277053ad1545aaadad9e/triage/2026/2026-11-02.md#L243-L245)
attributes six probes to noise in the common parent. They overlap on
four configurations of html5ever, including results on the tests-only
#165020. The best member, #164766, matches 14 of 26. The full union
covers 21. In addition to the four html5ever configurations, the extra
seven include three tuple-stress matches from #165072. The header for
#164766 points to [a proposed optimization](https://github.com/rust-lang/rust/pull/165395#issuecomment-6604794771)
whose reported trial showed no relevant change. That proposal closed
without merging. The reported noise interpretation is specific to six
members. It cannot be applied wholesale to the other changes.
## How much of the increase did the later change offset?

A flagged decrease and a return to the previous level are distinct
outcomes. The [size check](RECOVERY.md) compares the ratios at
the two boundaries on the log scale. In #165760 the reversal offsets
at least half of the bundle's log increase on 77/81 initial matches of
the reverted change and 0/54 additional matches. Of the 77, 74 also
pass the service's decrease criterion. Only 20/81 offset the whole
increase. Relative to the isolated increase, the figures are 81/81
and 38/81. Intervening changes can move the reference level, so this
does not imply a return to the original count. On #162487, all 347
matches have at least half of the bundle increase offset, but so do
six of the eleven measured nonmatches.

See [the individual exact comparisons](../results/recovery.csv) and
[summary](../results/recovery_summary.csv). `observed` includes every
pair with the required counts. `low_drift` requires the subsequent parent
to be within 0.2% of the original bundle on that key. `missing` counts
unavailable comparisons before this restriction. Run `python -S src/actions.py`
from the study root to recalculate both sets of tables.
## Reference values shared across candidates

All 74 measured controls from 47 rollups differ from their first
parent only at the `tests` entry of the Git root tree. We independently
reconstruct the 121 tree objects from the [archived directory
entries](roots.json.gz). Equality outside the tests subtree says
nothing about compiler build metadata. See [the analysis plan](REFERENCES.md).

* Of 8,527 available x86-64 comparisons on these controls, 70 flagged
  increases and 87 flagged decreases. Four builds contributed 19
  increases above 0.5%. In #166507 three tests-only changes each
  increased the counts on the same six `next-solver-stress` keys by
  0.62–0.63%. Eleven of the 12 isolated builds showed flagged increases
  on these six keys. The whole rollup showed none. The
  [triage report](https://github.com/rust-lang/rustc-perf/blob/ee091931ffa5a28947ea277053ad1545aaadad9e/triage/2026/2026-11-30.md#L311-L324)
  mentions suspected noise in this workload for a **different** PR
  in the same rollup. All three controls have the same match set.
  They are redundant. Only four of the 24 rotations of three controls
  in eight rollups have a nonempty set of flagged increases. None of
  those four gives positive additional coverage.
* Restrict to 38 complete events with controls and remove all controls
  from the candidate set. Keep the original 598 alerted keys. Across
  the observed choices of reference per key, the number of events with
  additional coverage is 14–17 if only the members change reference, or
  12–17 if the whole also changes reference. The mean gain is
  6.77–9.61 or 5.94–9.49 percentage points, respectively. Arbitrarily
  resolving each disagreement across PRs separately raises either
  upper count to 20 and the upper mean to 15.48 points. This permits
  mutually incompatible reference values on one key.
* #165151 can lose all seven additional keys. The
  [weekly report](https://github.com/rust-lang/rustc-perf/blob/ee091931ffa5a28947ea277053ad1545aaadad9e/triage/2026/2026-11-02.md#L243-L245)
  attributed six probes to noise at a shared base. For #165760 the
  number of additional keys stays between 52 and 61 if the whole
  comparison is retained, or 49 and 61 if it is repeated relative
  to the selected anchor. The original number was 54.

Recompute with `python -S src/reference_models.py`. Recollect the trees
with `python src/reference_trees.py --cache /path/to/private/cache
--output /path/to/new/roots.json.gz` using the token arrangement
in [the reproduction guide](../REPRODUCE.md). The offline audit requires
no credentials. The tests independently enumerate attainable vectors of
per-member losses on all 76 observed panels and use synthetic chains
to check the general formula.

| Tables in `results/` | Meaning |
|---|---|
| `verified_controls` | Git identifiers, root tree identities and the changed root entry |
| `control_flags`, `control_cells` | Counts for every control and per-key details on either-sign flags |
| `control_rotations` | One pseudo-whole at a time, with complete controls and common baselines |
| `reference_trials` | One fixed build for all configurations. `P` uses the original reference |
| `reference_ranges` | Attained count bounds for a fixed build or a separate anchor on each key |
| `reference_summary` | Means of rollup fractions and counts. `lost`, `gained` and `changed` compare to the original panel before dropping controls |
