# Checking the search behind the related work

[中文对照与核对范围](../LITERATURE.md) · [Search requests](queries.csv) · [Tagged titles](titles.csv) · [Bibliography](../manuscript/rollups.bib)

A reader should be able to find close work that challenges the paper.
These records preserve **four batches of earlier Crossref queries**
that covered performance regression triage, batching, interventions and
stopping rules. This is a trace of one part of discovery. It is not a
systematic review, a census of software engineering papers or a tally
of full texts read. The questions, search words and number of results
evolved during the work. One query even names a known paper.

| Set | Crossref field | Queries | First results per query | Earliest publication year |
|---|---|---:|---:|---:|
| F | bibliographic | 25 | 60 | 2016 |
| E | title | 20 | 42 | 2015 |
| R | title | 10 | 48 | 2021 |
| X | bibliographic | 6 | 28 | 2019 |

All four sets used 21 December 2026 as the upper date. The exact
requests, dates and per-query digests are in `queries.csv`.
[hits.csv.gz](hits.csv.gz) has 2,988 ranked positions with query, rank,
lower-case DOI, published year and the first title, with markup removed,
HTML entities decoded and spacing collapsed. There are 2,649 different
DOIs, including 54 without titles. Some Crossref records repeat, concern
unrelated disciplines or give different identifiers for different
versions of the same work. Only bibliographic facts are included. The
digests cover the normalized records available here, not the full HTTP
responses. See [Crossref REST API](https://www.crossref.org/documentation/retrieve-metadata/rest-api/).

The [script](discovery.py) uses a short title filter after retrieval
to make inspection easier. The 92 rows in `titles.csv`, of which 60
have publication years from 2022 on, are **leads**. A topic match
can be a false positive. A relevant paper can lack these terms.
The source field records every query and rank. Use the full result
lists for other searches. For instance, a paper that refers to
multiple failing changes can be relevant even without mentioning
performance. Other discovery routes included author manuscripts,
preprint searches and citations in related work. Entries from those
sources need not occur in these 61 lists.

## Checks that influenced the analysis

* [SuperPerforator](https://doi.org/10.1109/AST58925.2023.00010),
  [author version p. 8](https://arxiv.org/pdf/2208.04351#page=8).
  The Ads Manager study adjusted a threshold on earlier diffs, then
  checked it during a later deployment. Its reported reductions apply
  to diffs sent to downstream detectors. In Rust we distinguish ordering
  before CI from opening detail pages after CI. The next week is a
  historical check with less follow-up, without a deployment claim.
* [Architectural models and local deviations](https://doi.org/10.1109/ICSE55347.2025.00026),
  [author version pp. 6 and 9](https://arxiv.org/pdf/2408.08148#page=6).
  Liao et al. inject changes in isolation and check the propagation of
  local performance costs against whole-system tests in TeaStore and
  TrainTicket. Our relevant comparison is that between a narrow probe
  and a compiler invocation from the benchmark suite. The 31 tasks were
  selected by an explicit cost limit and match pattern.
* [Performance bugs in Rust projects](https://doi.org/10.1109/ISSRE66568.2025.00045),
  [indexed abstract](https://api.openalex.org/works/https://doi.org/10.1109/issre66568.2025.00045).
  Cui and Xu report 114 performance bugs from a search of 100 Rust
  projects. Our evidence concerns the cost of the compiler itself.
  Observing an increase in that cost is insufficient to identify a bug.
* [Batch execution of microbenchmarks](https://doi.org/10.1109/ICST62969.2025.10988928),
  [indexed abstract](https://api.openalex.org/works/https://doi.org/10.1109/icst62969.2025.10988928).
  Clustering tests with similar code coverage targets the cost of running
  tests. In a rollup the grouped units are source changes. The question
  here concerns the configurations each change can reproduce.

For the closest competing claims, including the **Mozilla** batching
preprint, the **FONTE** deployment and configuration diagnosis, use
[the comparison](../LITERATURE.md) and Section 2 of the article.
Comparing publications turns on the definitions of a candidate change,
a trigger, the observable information and the outcome measured.

## Follow-up for changes in the target set

A separate search on 22 December 2026 concerned [reuse](../context/REUSE.md).
The [ranked export](dec22.csv) records nine Crossref requests, 181 positions
and 173 distinct DOIs within those lists. This is outside the 61-list
snapshot. We used the field and dates in the export, the first five items
on the title lookup and the first 22 otherwise, selecting DOI, title,
publication date, container, abstract, authors, links and type. The
checksum identifies the response, including metadata that is omitted
from the export. A response cannot be reconstructed from those columns.
Search ranking is noisy. Several matches to the word “triage” are outside
computing. We did not screen these results as a second systematic review.

* [Eiter and Gottlob](https://doi.org/10.1137/S0097539793250299)
  provide background on hypergraph transversals. We used bibliographic
  data and the indexed abstract. No complexity bound for our decisions
  is inferred from their results.
* [Kabir and Meel](https://doi.org/10.4204/eptcs.439.17) give a
  [reduction and equivalence proof](https://arxiv.org/pdf/2507.09194v3#page=3)
  for enumeration via answer set programming. We inspected the encoding,
  Lemma 1, solver comparison and conclusions. The reader needs a single
  feasible witness for a given pair of caps. It can discard witnesses
  dominated in both counts even when each is inclusion-minimal.
* [Al-Bataineh](https://doi.org/10.1109/ASE63991.2025.00320),
  [indexed abstract](https://api.openalex.org/works/https://doi.org/10.1109/ase63991.2025.00320).
  The account of masking and synergy in programs with multiple faults
  suggests alternative interpretations of a missing individual signal.
  We have no individual fault labels for the Rust alerts.

## Follow-up on build variability

The [second 22 December export](builds.csv) contains 13 Crossref lists with
194 rank positions and 177 distinct DOIs. We used the same return fields as
in the reuse search. There are 4, 4 and 6 requested results for the three
title searches and 18 per bibliographic query. Three returned records
lack a title. The retrieval includes irrelevant results, including a literal
bolt, and the title query missed STABILIZER. We located its ASPLOS record
by including the author's name in a separate lookup. Neither ranked export
counts extra identifier and author lookups. The offline checker verifies
the sizes, rank sequence, DOI counts and response identifiers of the two
exports above. Only the earlier 61 requests have the refresh option.

* [Mytkowicz et al.](https://sape.inf.usi.ch/publications/asplos09.html)
  describe measurement bias and randomization. We checked the author
  summary. In [STABILIZER](https://people.cs.umass.edu/~emery/pubs/stabilizer-asplos13.pdf)
  we read how Curtsinger and Berger sample layouts at run time and compare
  optimization levels. Repeating an unmodified binary cannot sample the
  effects of compiling that binary differently.
* [BOLT](https://arxiv.org/pdf/1807.06735) describes post-link
  optimization, including reordering of basic blocks and separating
  hot and cold code. We inspected the ELF and optimization sections.
  Our component comparison records executable section lengths and
  digests. These observations do not determine which optimization
  produced an instruction count difference.
* [Malka et al.](https://upsilon.cc/~zack/research/publications/emse-2026-nix-repro.pdf)
  distinguish successful reconstruction of a historical build from
  equality of its outputs. We checked the authors' version, especially
  Sections 4.1 and 4.5, the comparisons in Sections 6 and 7, and
  the limits of the sampling interval in Section 9.1. A tests-only
  PR and its parent in our data are distinct source revisions. Our
  actual repeat of the same version in each source experiment provides
  a different control.

## Stability of subsumption sets

On 22 December we also recorded [11 ranked queries](containment.csv)
on subsumption, regressions and compilers. We requested the top 22
results per query from Crossref, using the dates in the table and
selecting DOI, title, published, container-title, abstract, author,
link and type. There are 242 ranks and 234 distinct DOIs within this
export. The offline check verifies its structure too.

We checked the abstract of [Kurtz et al.](https://doi.org/10.1109/ICSTW.2014.20)
and the [indexed abstract](https://openalex.org/W7252335872) of
[Zhang and Pastore](https://doi.org/10.1109/TSE.2026.3764386).
The Crossref record for the latter, created on 15 December 2026, gives
pages 1–19 without volume or issue. Our comparison is limited to the
observable criterion in the abstract. We did not assess the full
paper or reproduce its testing protocol. We used a different orientation
of inclusion and a different decision in a [separate replay](../context/PLATEAU.md).

## Rechecking the record

From `rollups/`, the first command is offline and uses the standard
library. The second is optional. It issues 61 public requests to
Crossref with a delay and writes a new directory. An HTTP error stops
the collection. Rankings, titles, indexed dates and DOI availability
may all change. An updated digest cannot replace a historical result
without inspection.

```sh
python -I -S literature/discovery.py
python -I -S literature/discovery.py --refresh ../new-crossref
```
## What was actually cited?

[metadata.csv](metadata.csv) contains the bibliographic fields used to
check the journal manuscript. These are separate from discovery ranks.
The 79 DOI records are from Crossref, which can be queried at
`https://api.crossref.org/works/DOI`. For the remaining entry we used
the [ICML proceedings](https://proceedings.mlr.press/v306/he26y.html).
The year column retains distinct online, print and issued years. The
article uses the 2026 online year and date for
[Shahedi et al.](https://doi.org/10.1007/s10664-026-10936-x), assigned
to volume 32 (2027). We also use the 2026 online date for
[Malka et al.](https://doi.org/10.1007/s10664-026-10924-1), assigned
to volume 32 (2027). Three manuscripts cited as preprints have direct
links in the text.

From `rollups/` run `python -I -S literature/check_citations.py`. The
script checks the exact set of BibTeX keys used, distinct links, title
and family names in order (normalizing punctuation and accents), the
year, journal names and the supplied volume, issue and page fields.
Conference names and given names vary in abbreviation. The script
leaves those to the reader. It does not check the meaning of a citation
or establish that a study was read cover to cover. The optional
`python literature/check_citations.py --pdf manuscript/main.pdf`
requires PyMuPDF and checks for the corresponding clickable links.

Three page fields use a separate source. The CSV preserves what
Crossref returned so the differences remain visible.

* `aga`. The early digital record has 2021 and pages 1–1. The
  [indexed issue record](https://api.semanticscholar.org/graph/v1/paper/DOI:10.1109/TSE.2021.3137929?fields=title,year,journal)
  gives TSE 48, 5102–5119 (2022).
* `cpkit`. The [Journal of Statistical Software entry](https://www.jstatsoft.org/article/view/v058i03)
  gives pages 1–19 in its HTML citation metadata.
* `binseg`. The Crossref record lists the start page 507. The
  [reference in the same JSS paper](https://www.jstatsoft.org/article/view/v058i03/v58i03.pdf)
  and the [changepoint manual](https://cran.r-project.org/web/packages/changepoint/changepoint.pdf)
  give 507–512.
## What is new about the inspection budget?

A question that can already be expressed as a known minimum-cost
cover would require a narrower claim. Two additional sources were
checked on 22 December in response to this concern. The first was
found with the arXiv query `all:"worst-case" AND (all:"adaptive submodular cover" OR all:"worst-case cover" OR all:"query-competitive" OR all:"worst-case adaptive")`.
The second used `all:"explorable uncertainty" AND (all:prediction OR all:predictions OR all:covering OR all:query)`.
We looked up the titles separately on Crossref.

* Yuan and Tang, [Worst-Case Adaptive Submodular Cover](https://doi.org/10.65109/prdk3486),
  pp. 1915–1922. We checked the marginal utility definition and the
  fixed-target problem on pp. 5–6 of the [authors' version](https://arxiv.org/abs/2210.13694v3).
  We used this version because the conference PDF host was unavailable.
  The Crossref record has conflicting event data, including a 2004
  acronym. We use the title, authors, pages and 2023 publication year
  also associated with the [OpenAlex record](https://openalex.org/W7124242207)
  and omit the event edition. The paper's two-row example checks the
  specific utility that indicates whether the answer is known. It
  does not rule out all possible reductions to submodular cover.
* Erlebach et al., [Sorting and Hypergraph Orientation under
  Uncertainty with Predictions](https://doi.org/10.24963/ijcai.2023/619),
  IJCAI 2023. We checked the definition of robustness and the
  results for untrusted predictions in the [proceedings PDF](https://www.ijcai.org/proceedings/2023/0619.pdf).
  A prediction can guide an algorithm whose answer must remain
  correct when advice is wrong. Our bound on the number of excess
  matches restricts the set of possible tables. The counted
  guarantee can fail outside that set.

Both references concern the information model, with different
objectives from performance triage. They are not software engineering
benchmarks or empirical replications.

## Adjacent Rust implementations

On 22 December we also checked whether the practical repairs repeated
an earlier change to the compiler. We searched `rust-lang/rust` PR
titles and bodies (`in:title,body created:<2026-12-21`, first ten hits)
for `"linked_symbols"`, `"exported_symbols"`, `"CrateInfo"`, `"symbol export" perf`,
`"exported symbols" speed` and `"reduce" "exported symbols"`. We read the
linked PR descriptions and relevant diff hunks. The search is selective.
Issue references, alternative spellings, changes with different titles
and appearances only in source can be missed. We make no first-use
claim for any compiler optimization.

| Earlier change | What it addresses | Consequence for our comparison |
|---|---|---|
| [#48219](https://github.com/rust-lang/rust/pull/48219), February 2018 | Conditions the collection of exported symbols on the kind of link-time optimization (LTO). | A comparison must distinguish avoiding a query from reusing the result of two consumers. |
| [#96444](https://github.com/rust-lang/rust/pull/96444), April 2022 | Uses the name decorated for the Windows calling convention when collecting symbols needed by the linker. | A shared scan cannot simply copy each public name into the linker list. |
| [#143013](https://github.com/rust-lang/rust/pull/143013), June 2025 | Splits upstream generic and non-generic symbol queries to reduce decoding during collection of monomorphizations. | Different consumers can require different subsets of a dependency's exports. |
| [#145055](https://github.com/rust-lang/rust/pull/145055), August 2025 | Moves metadata symbol handling and exports the data symbol when required. | An entry can be needed even when the dependency walk supplies no such symbol. |
| [#156243](https://github.com/rust-lang/rust/pull/156243), May 2026 | Moves crate information computation with respect to code generation. | We check actual visits on object and executable outputs and with different LTO settings. |
| [#165881](https://github.com/rust-lang/rust/pull/165881), November 2026 | Corrects the byte count used for MSVC symbol names. | The [combined patch](../repair/fusion/COMBINED.md) incorporates this upstream solution. It remains fixed in the Joint versus Fuse comparison. |
| [#167916](https://github.com/rust-lang/rust/pull/167916) and [#167948](https://github.com/rust-lang/rust/pull/167948), December 2026 | Experiments with incremental rebuilds, including updating the list of exported generics and encoding crate metadata. | The [shared scan](../repair/fusion/fuse.patch) instead asks whether the two ordered lists in the same invocation can be produced together. We have no measurements of the two experimental PRs. |

The same caution applies to revisiting the dead-code lint in
[#166264](https://github.com/rust-lang/rust/pull/166264) and to
the metadata proposal in [#167463](https://github.com/rust-lang/rust/pull/167463).
See the [comparison of visited-state representations](../repair/indexed/PLAN.md)
and [reexport experiment](../repair/reexports/PLAN.md). All of these
links describe engineering work. They are separate from the formal
publication search and are excluded from its citation counts.
## Can another alert archive answer the same question?

**Scope fixed on 22 December 2026 after inspecting both papers, the
available schemas and marginal counts.** We know the number of Mozilla
revisions, the counts by repository and direction, and that the
backfill columns are often empty. This is a secondary portability check.
We have not yet grouped the alerts by reference or examined intersections.

Consider the [Firefox time series study](https://doi.org/10.1145/3680256.3721973).
Can its released **alert table alone** exhibit the pattern for which we
looked in Rust? Use the [versioned data](https://doi.org/10.5281/zenodo.15465568)
and group by repository and reported previous push revision. Call each
different reported end revision in such a group an endpoint. Collect its
set of series identifiers (`signature_id`). Start with regression alerts
only and repeat with both directions pooled to probe the sensitivity of
the screen. Show Autoland separately as well as all repositories with
the grouping kept separate. Report counts of endpoints with two or more
other endpoints, at least one shared series, two or more other endpoints
sharing a series, and incomparable intersections.

For this last test, let the target be any endpoint T. For each other
endpoint i in its group take the intersection of i's series with T's
series. Look for two such sets each containing a series absent from the
other. This is necessary and sufficient for **some** choice of comparison
rows to give positive extra coverage within the observed sets. The pair
alone suffices. Conversely, in a family totally ordered by inclusion
the largest set covers its union. We make no choice of an actual roster.

These are intentionally weak prerequisites. The previous push need
not be a code parent. The original paper describes aggregates over
surrounding revisions. Nothing here establishes builds differing by
one change, or even that any pair of revisions belongs to a batch.
An omitted alert is not evidence that a run was clean. These counts
cannot estimate the Mozilla rate of multiple causes or of additional
coverage. They describe what is visible in an alerts-only export.
### Result and replication

Among [1,857 endpoints](mozilla.csv) with regression alerts, 189
had two or more alternatives for the same repository and previous
revision. Only 38 of the 1,857 shared any series with another endpoint
in their group. **No endpoint shared series with two alternatives.**
This also held for Autoland on its own and after pooling directions.
A separate join of the original table on repository, previous revision
and series, counting distinct alternative end revisions, gave a maximum
of one under each filter. This is a screen for observability only. It
does not bound actual changes in Firefox. The data's backfill counts
cannot substitute for a mapping from isolated changes to their results.

Run `python -I -S literature/portability.py` from the study root. The
[program](portability.py) includes a positive test with incomparable
sets even though a fourth endpoint matches the whole target. A second
test checks nested results, repeated rows, direction and reference.
To audit the extraction, pass `--source path/to/alerts_data.csv`
using [the original file](https://zenodo.org/records/15465568/files/alerts_data.csv).
The program verifies its digest and checks [the derived rows](moz-edges.csv.gz)
before returning any counts.

**Attribution.** Derived from Mohamed Bilel Besbes, Diego Elias Costa,
Suhaib Mujahid, Marco Castelluccio and Gregory Mierzwinski,
[Mozilla performance time series dataset](https://doi.org/10.5281/zenodo.15465568),
`alerts_data.csv`, 2025, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
We retained the repository and direction, assigned consecutive integers
to revisions and signatures in order of appearance, removed the other
columns including all free text and contact information, then sorted the
rows. The derived rows and summary are available under the same license.
