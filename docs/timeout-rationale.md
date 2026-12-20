# What do timeout edits say about the problem?

## Design before classifying public records

The [workflow census](workflow-history.md) found 867 matched jobs
with a nested timeout edit and an unchanged literal job timeout.
These cover 102 repositories, 202 repository-revision pairs
and 196 distinct hashes. One project accounts for 480 job pairs.
The workflow census used file contents, without commit descriptions.
That analysis remains frozen. The extra question here is what
developers actually mention in the corresponding **public GitHub
record**. We already know the census, the project names and four
examples from that work. We checked the presence of a message field
on the cited fuels-wallet commit. We have not applied the following
screen to the census.

* Use every distinct SHA once. Take the lexically first
  owner/project linked to that SHA. Upon retrieval failure try
  other listed repositories for exactly the same SHA. Retry
  transient errors. Retain failures in the denominator. Check
  the returned SHA. No new search for examples or substitutions.
  Separately report at repository level over all linked projects,
  and at job level to show the impact of concentrated histories.
  For the latter two counts a shared hash provides the same
  text evidence in every occurrence.
* Process only the public message text for this separate screen.
  Strip standard sign-off and identity trailers. Do not archive the
  message, personal information, patches, author fields or issue
  threads. Store indicators, SHA, repository, retrieval status
  and a SHA-256 digest of normalized text. An independent reader
  can check against the linked records. No code from those
  repositories is executed. This study does not change the
  source workflow archive, hashes, match rules or examples.
* Freeze literal English indicators for timeout, stall,
  elapsed-time performance, instability, failure, explicit time
  amounts and references to a step in
  [the extractor](../scripts/timeout_terms.cjs).
  Check both the first line and the entire description. The primary
  count is a timeout mention with at least one of stall, performance
  or instability, in the same record. Also count all seven groups
  separately in either text scope, their overlap and the direction
  of the edited limits. Mixed directions are a separate category.
  Recount using only the records with a positive schema check.
  The unit is a revision. No independence or prevalence model is used.
* Lexical co-occurrence cannot establish intent. For a contextual
  check review all primary hits when there are at most 40. Otherwise
  use the first 40 in SHA order. For a negative control review the
  first ten remaining available records, also in SHA order. Record
  whether an explicit connection is present and a short paraphrase
  of the technical grounds when it is. Distinguish a long but
  progressing or slower run, an apparent stall, an intermittent
  failure, other motivations and insufficient evidence. Allow
  multiple grounds. Include records that contradict a simple
  performance explanation. No second independent annotation is
  claimed. Any inability to inspect selected text is missing evidence.
* Neither this exercise nor the timing data can establish that
  a maintainer would accept the proposed rollback, change a
  protected deadline after an experiment, or value two distinct
  rollback policies. A job pair isolated in a workflow file does
  not imply that this was the only change in the commit.

## Results on 20 December 2026

We retrieved 195 of 196 descriptions. The GitHub commit endpoint
returned 404 for `department-of-veterans-affairs/vets-website` at
`c38ae05c98c055364b0adeb6b7d24ac857e96272`. A missing description
is never coded negative. The numbers in the last three columns
count the observable units satisfying each condition. For projects,
two terms have to occur on the same revision.

| Scope | All | Available | Timeout anywhere | Joint in title | Joint anywhere |
|---|---:|---:|---:|---:|---:|
| Revision | 196 | 195 | 119 | 8 | 26 |
| Project | 102 | 101 | 71 | 6 | 20 |
| Job pair | 867 | 866 | 254 | 27 | 61 |
| Schema pass, revision | 173 | 172 | 107 | 8 | 23 |
| Schema pass, project | 93 | 92 | 64 | 6 | 17 |
| Schema pass, job pair | 705 | 704 | 219 | 25 | 48 |

Of the 195 available descriptions, 14 mentioned a possible stall,
21 performance and 12 instability. These groups overlap. Of 119
mentions of timeouts, 93 matched none of the three groups.
The joint screen matched 13 of 56 additions, 11 of 111 increases,
one of 14 decreases, none of eight removals and one of six accessible
mixed edits. The missing description concerns another mixed case.

### Reading in context

We examined the selected descriptions or the relevant passages
of lengthy ones. The [36 notes](../results/timeout-framing/context.json)
are single-pass interpretations. For a long run we required a need
for extra time or a slowdown, beyond mentioning a usual duration
to size a safeguard. A stall includes runaway work. An intermittent
failure includes occasional errors or timeouts, beyond just a
variable runtime or the frequency of hangs. Other explicit grounds
include matching another setting, resource capacity or differences
between environments. Unclear means no explicit connection seen
in the reviewed text.

| Cases | At least one reason | Long run | Stall | Intermittent | Other | Unclear |
|---|---:|---:|---:|---:|---:|---:|
| 26 joint matches | 23 | 8 | 12 | 4 | 3 | 3 |
| 10 other descriptions in SHA order | 1 | 0 | 0 | 0 | 1 | 9 |

These tags can overlap. Three illustrative cases link different
intentions to the exact file-level transitions. They were chosen
after screening.

* [curl, 22 October 2024](https://github.com/curl/curl/commit/c33174d42fc8a4a0625b46f1d09f5e79eb2abbf1)
  reported a change in Windows test time from roughly four to ten
  minutes after an image update. The step limit rose from 10 to 12
  minutes inside a job with a 55-minute limit.
* [flox, 14 August 2024](https://github.com/flox/flox/commit/7ae8ea1bcdfadbd6898c64517194e3311d6412bf)
  describes why a test that usually takes under ten minutes gets a
  separate 30-minute limit. It can hang and the job needs time left
  to collect diagnostic information. The two matched jobs retained
  limits of 90 and 120 minutes.
* [cocotb, 22 July 2024](https://github.com/cocotb/cocotb/commit/eb1e9236ece3d95a3852ee2ae5b7712bd74b780f)
  contains three kinds of edit inside a single 60-minute job
  definition. A Windows build gets a five-minute limit, a Windows
  test loses a 20-minute limit and a Linux test goes from 30 to 40.
  The Windows build could hang and some Linux tests narrowly missed
  their limit. These steps can be conditional across platforms.
  A common definition does not imply one execution observed all three.

The two timeout layers can therefore have distinct technical
purposes. These examples give no information about the frequency
of rollback decisions. A timeout for a stall, a wait for a
dependency and a slow but completing test present different tasks.
The timing procedure in the paper requires completed measurements.
Keyword matching misses paraphrases and languages, and can connect
unrelated edits. For example, a record that discusses faster iOS
builds and missing Windows timeouts does not say the latter changed
because of a slowdown. The small negative comparison cannot estimate
the screen's sensitivity.

## Reconstruction

Run `python scripts/timeout_framing.py --verify` from the repository
root. This re-links the archived observations, checks the audit
selection, recounts every unit and verifies the derived aggregates.
To check the extraction independently, take a full SHA and its
repository from [the indicator file](../results/timeout-framing/indicators.json).
With that repository's history available locally and Node.js installed,
supply the original commit message to the matching projection check.

~~~sh
sha=c33174d42fc8a4a0625b46f1d09f5e79eb2abbf1
git -C /path/to/curl show -s --format=%B "$sha" | node scripts/timeout_message.cjs "$sha"
~~~

The digest covers the normalized whole message, with line endings
standardized, common identity trailers removed and outer whitespace
trimmed. Automated verification checks the numerical summaries and
selection. It cannot verify interpretive judgments independently.
See the [attribution](../results/timeout-framing/NOTICE.md).
