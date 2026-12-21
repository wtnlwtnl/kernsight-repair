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
