# Measuring whole panels when service probes are absent

22 December 2026 UTC. Exploratory design recorded before running this
panel. The archive, existing local exercises and the list of affordable
cases are known. We inspected cutoffs of 25 and 40 billion instructions
and picked 25 to fit a small machine. The list includes #163111, already
sampled in the [positive-event exercise](../cases.csv). This is neither
a random sample nor a held-out prevalence study.

## Inclusion

Use all rollups in the main and next-week snapshots with at least two
flagged x86-64 instruction increases. A single flag cannot exhibit
coverage beyond a single member. Include every such rollup with

    (number of members + 2) × sum of service parent counts on those flags ≤ 25,000,000,000.

Do not require a service member measurement, a known positive result,
or a local increase. The budget estimates one pass over members,
whole rollup W and parent P. It excludes setup, repeats and downloads.
It selects unusually cheap tasks. The nine qualifying rollups are
#162362, #162742, #162775, #163017, #163111, #166551, #167320, #167442
and #167679. Three have complete service panels and six lack matched
service observations on the flags. All have verified Git revisions.
Attempt all 27 flagged keys, 77 event–version pairs and 242 cells.
Report any missing cells separately and retain failures. No replacement.
Do not use these numbers to fill missing values in the archive.

## Procedure

Run each CI revision on **all** selected keys for that rollup. Reuse
the [controlled confirmation harness](../../confirmation/bench.py).
Use the common locked benchmark suite and the later pinned triage
snapshot `ee091931ffa5a28947ea277053ad1545aaadad9e` for the missing
`deeply-nested-multi-old-solver`. It and `deeply-nested-multi` have
identical package and Rust source bytes and specify the same compiler
flag in these snapshots. Keep both labels for correspondence, also
discard later cell 321 to check this duplication. Do not count them
as independent evidence. Use one front-end worker, fixed paths, both
version controls, offline Cargo and three fresh Cachegrind processes
per cell. Shuffle versions within rollup with Python's Random seeded
by the string `small-<rollup number>`, starting from P, W, then roster
order. Stage each version once where possible. Preserve completed runs
on retry. Record source, commands, compiler identities and input hashes.

## Descriptive checks

* Primary. On the fixed service keys report how many local W medians
  exceed P by at least 0.2%. A local match also requires the member's
  own median to exceed P by at least 0.2% on that key. Report the best
  member count, union count and their difference G. A key failing W
  contributes zero to all three. Flag panels with fewer than two
  retained W increases. Split by availability in the service, show
  each rollup, and keep the service's own flag rule distinct.
* Repeat using strict direction alone, 0.1% and 0.5%, with percentages
  inclusive and calculated from integer counts. Show the possible
  range of G across choices of one of the three observations in each
  cell, using the **same** P and W for all members of a key. These are
  sensitivity ranges over observed values, not confidence intervals.
  Simply making all tests stricter can increase G.
* Check the fully observed subset against the service under its usual
  rule. These checks can diagnose loss of the original signal or the
  presence of several local matches. They cannot recover what Rust's
  service would have reported, prove absence of a mechanism or
  validate a recommended deletion.
