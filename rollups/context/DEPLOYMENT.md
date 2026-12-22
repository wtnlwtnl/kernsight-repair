# Where can a summary reader give an answer?

21 December 2026 UTC. This check follows the [complete-panel reader
experiment](READER.md) and the missing-data analysis. We know which
panels have gaps and the bounds from every known cell. We have not yet
tabulated the thread reader on the incomplete panels.

## All flagged events

Keep all 177 flagged main events and all 12 in the next week, including
events where a member result has never been announced. Start at the
whole-merge report. Run the same binary, exact amount and union
decisions as in the complete-panel experiment. Use roster ties. Count
each event once per question. Do not call the live service. Captures
are snapshots, including edits made by the time of retrieval.

Record these outcomes separately.

1. If a thread lacks a usable unrolled roster table, the current
   implementation cannot start. Record this failure too, even when
   the mathematical answer follows from the number of flags alone.
2. Replay the existing reader up to its first request for an unavailable
   or incompatible comparison. A missing record is a gap in the
   collection. In particular the audit of unannounced revisions
   cannot rule out coverage for every other PR.
3. Compare to two conservative alternatives. In both, mask counts on
   every member lacking support on any target. In the first, stop at
   the same first failed request. In the second, open all remaining
   members with full support, retaining unavailable rows as wholly
   unknown. These alternatives use a support manifest unavailable to
   the public reader. They show the limits of that additional
   information. Compare both to what the archived measurements imply
   when keeping every individual observed cell.

Treat any empirical certificate from summaries alone as conditional.
Check for a disclosed count without support and distinguish it from a
verified upper bound. Check all returned answers against the full
range of completions compatible with the archive. Report unresolved
questions, no-table events, the first blocked request, and decisions
on a single flag separately. Avoid pooling measurement traffic across
different questions or treating a known zero gain as a known matching
member.

## A fresh use of the public tool

As a small, separate operational check, after the UTC day ends retrieve
all Rust rollups merged on 21 December 2026 using the same two title
searches as the study. No search for this day has yet been made here.
We are specifying a holdout by retrieval date, **not** claiming the
plan predates all merges. Run the public binary decision, allowing up
to the roster size in detail requests. Record the time of retrieval,
including a no-flag, missing, stale, pending or otherwise unusable
outcome. If a decision is reached, check it against all available
individual comparisons from that thread, reporting gaps. Do not
discard unsuccessful starts, add these cases to the earlier cohorts,
or treat a handful of merges as evidence of an improvement in accuracy.
Make no changes or comments upstream.
## Replay results

The plan above is in [93b8218](https://github.com/wtnlwtnl/kernsight-repair/commit/93b8218).
We used the same archived rollup threads, projected them into a
[menu for incomplete events](incomplete_menu.csv) and checked the
[decisions](../results/all_alerts_panels.csv) against all completions
compatible with measured entries. Zero matches in an opened row and
an unreadable comparison have different meanings. A certificate here
means the *answer* is known. It can be negative.

| Question in the 104 incomplete main panels | Thread reader | Counts masked on unsupported rows | All fully supported rows and a valid table | Every observed cell, table optional |
|---|---:|---:|---:|---:|
| Is the gain positive? | 44 | 44 | 47 | 48 |
| What is the exact gain? | 43 | 42 | 47 | 48 |
| Which keys have any match? | 3 | 2 | 9 | 10 |

The thread reader had a usable table for 98 of 104 rollups. It ran
into a blocked request in 54, 55 and 95 cases for the three questions
respectively. Six summary entries across #162487 and #166884 had counts
but lacked measured support for every target. A summary for the measured
keys need not bound a gain on the missing keys. The second column of
results discards all six counts. This changes the priority in #166884
and costs one decision each on the last two questions. None of the
decisions in the first column depended for their *validity* on filling
an unknown observation a particular way. All three decisions about the
union identify actual key sets, not just their size.

All 44 answers for the binary question were negative. Forty followed
from a single flag. For the other four (#161706, #161801, #166532 and
#166884) opening one member sufficed. With the full support manifest
and access to every supported member we can also decide #160339,
#160627 and #161289, on which the reader stopped at its first request.
The remaining identifiable rollup (#164575) lacked a complete table.
Thus, for multiple flags, the public reader decided **four of 64** cases
with gaps. Across the main release, it decided 117 of 177, with 119
successful detail views and 54 blocked requests. There is no assurance
that a blocked request would have failed against a live service.

In the week that followed, three of six incomplete cases were decided
for the first two questions and none for the third. In the complete
panels all three questions were answered correctly, as in the original
[study](READER.md). The [total file](../results/all_alerts.csv) keeps
the windows separate.

## How to verify this part

Run `python -S src/all_alerts.py` from the study root. The two menu
files contain the extracted records, including unsuccessful starts.
The code checks versions against the archives. Field `first_block` is
the attempted member PR, `order` includes that attempt and `opened`
counts only completed detail views. `verified` compares a returned
answer to all completions, `with_all_cells` indicates whether the
archive alone identifies it. In a private checkout with both raw
GitHub caches the extraction command is `python src/all_alerts.py
--capture MAIN LATER --output NEW`. The [tests](../tests/test_all_alerts.py)
also check a hypothetical unsupported zero that would lead to a
decision with no unconditional guarantee.

## Public run after the UTC cutoff

We specified the day in
[93b8218](https://github.com/wtnlwtnl/kernsight-repair/commit/93b8218)
and used the reader at
[fcb9257](https://github.com/wtnlwtnl/kernsight-repair/commit/fcb9257).
At 00:00:14 and 00:00:16 UTC on 22 December, both title searches for
21 December returned the same three rollups. We did not change the
earlier sample or use the 21 December outcomes to tune the order.

| Rust rollup | PRs | Whole result | Member reads to decide | Further lookups for validation |
|---|---:|---|---:|---|
| [#167962](https://github.com/rust-lang/rust/pull/167962) | 3 | No flagged increase | — | None |
| [#167975](https://github.com/rust-lang/rust/pull/167975) | 14 | Two flagged increases | 1 | 6 returned, 7 unavailable |
| [#167996](https://github.com/rust-lang/rust/pull/167996) | 5 | No flagged increase | — | None |

The reader opened [#163985](https://github.com/rust-lang/rust/pull/163985)
in the middle rollup and obtained the answer at 00:00:34 UTC. Both targets
were full optimized builds of nalgebra 0.33.0, one using the old solver.
The [bot summary](https://github.com/rust-lang/rust/pull/167975#issuecomment-7925620233)
had one primary and one secondary change. The detail matched **both**.
No other member could add another flagged key. This argument needs
no assumptions about the seven absent summaries. This PR was also
first in the roster, so there is no advantage over roster order here.

Only then did the audit request the remaining thirteen comparisons.
The six with a reported zero had no match. Seven with absent summaries
returned HTTP 500 even after retries. Those fourteen member–key cells
remain unknown. Every completion has gain zero. One observed row is a
minimum certificate in this case, since before it was opened the
missing rows alone could have had disjoint matches or no matches.
The last request in the three-event check ended at 00:03:03 UTC.
Counts above are distinct lookups after caching. They exclude retries,
title searches and four common requests per rollup (three to GitHub
and one for the whole measurement). No increase leaves no question
for the reader. We do not count this as a successful decision.

The [small public record](reader_live/day.json) contains retrieval times,
successful response digests, logical request order, a projection of the
target rows and the check after stopping. Error entries record the
final HTTP status. It excludes commenters' text, login names and raw
network replies. A second pass over the private replies produced the
same JSON bytes. To run the [offline check](../src/field_check.py),
from `rollups/` use

```sh
python -S src/field_check.py
```

This replays the decision from the projected measurements, compares
the requested versions with the order recorded before validation,
then recomputes the attainable bounds without using the summaries.
See [the output table](../results/field_day.csv). It cannot authenticate
the source responses or recover absent rows. To repeat the acquisition
at a **new** snapshot use
`python src/field_reader.py NEW_CACHE NEW_FILE.json` with the collection
dependencies, followed by `python src/field_reader.py NEW_CACHE REPLAY.json --offline`.
Keep new observations separate. The search index and measurements can
change.

## Indexing lag

The initial lookups were close to midnight. At 06:00:03 and 06:00:05 UTC
on 22 December we repeated [only the two title searches](reader_live/index.json)
for the previous UTC day, as planned. Both returned exactly the same three
IDs as the first pass. The response digests differed between snapshots.
This checks the event frame, not the stability of individual comments or
measurements. It cannot rule out missed PRs outside the search pattern.
The operational results use the first snapshot only.

To repeat the two queries with a new empty cache, add `--titles` to the
collection command above. The offline check compares the original and
later lists and reports both additions and removals.
