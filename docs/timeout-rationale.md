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
