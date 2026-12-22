# Do the same alerts recur with the distributed compilers?

22 December 2026 UTC. Exploratory check prompted by four direction
reversals on the local source builds for #164224. All service results
and the source results for #162859 and #164224 are known. Source builds
for #166613 have started. We previously measured the selected key
from #162859 with some of the CI compilers in a different exercise.
This will use fresh processes and the suite snapshots from the
three source studies. The 22 keys reuse existing rollups. No new
independent events enter the prevalence estimate.

## Design

* For the same three four-member rollups, take **every** service
  instruction increase on the original list. Keep 14 keys for #162859
  and four each for #164224 and #166613. Omit the four decreases
  protected for a different decision. No substitution or cost filter.
* For each key compare the published parent P, rollup W and all four
  PRs individually on the same parent against the corresponding
  source states 0000, 1111 and the four singleton masks. For the source
  comparison use the first full build in the cube, reserving its
  duplicate as a drift check. Match identities through the archived
  first parents, PR titles and revisions. The source studies apply
  inspected patches locally. Do not assume binary equivalence.
* Fetch rustc and rust-std from Rust CI, verify reported identities and
  save package digests. Within an event start with `pwabcd`, shuffle
  with Python 3.13 `random.Random(f"bridge-{event}")` and run the
  selected keys in menu order within revision. Use the same archived
  suite, Cargo, lockfiles, one front-end worker, version overrides,
  incremental preparations, final compiler commands and Cachegrind
  as the source study. Save three fresh measurements per cell
  (6 × 22 = 132 triplicates). Compare normalized commands after
  replacing the job directory. Retain differences such as dependency
  hashes in the raw log. Separate any commands differing beyond paths.
  Record any inaccessible versions or incompatible keys explicitly.

## Outcomes

1. Relative change W/P in basis points, median and full cross-repeat
   range, on each key. Count strict positive, negative and tied median
   directions by event for each environment and tabulate aligned
   directions across local environments. For negative results show if
   even max W is below min P. The focal check is how many of four
   reversals on #164224 recur with official CI packages.
2. Repeat for P plus each PR versus P. Use strict positive, at least
   0.2%, and strictly greater than the archived largest unflagged delta
   divided by the archived parent count on that key. Only the service
   data are classified by the service itself. Use both medians and the
   least favorable contrasts across runs (min numerator, max parent)
   for positive decisions. For each event and threshold count keys
   matched by the best PR, the union, and the difference, both on
   the fixed panel and after requiring W to pass in the same setting.
   A panel with no qualifying keys has no coverage rate.
3. Report service matches lost, retained and newly appearing at the
   transferred service cutoff. Keep the service, official local and
   rebuilt local panels distinct. CI packaging, local bootstrap,
   libraries, profiles and code layout can change together. Agreement
   does not identify a mechanism. Disagreement does not identify
   which difference caused it or whether the original alert was wrong.
