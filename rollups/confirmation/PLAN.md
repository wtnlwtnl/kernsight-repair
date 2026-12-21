# Measuring choices when a service comparison is missing

21 December 2026 UTC. This follow-up was designed after the
[review analysis](../tries/README.md) and the [later week](../later/README.md).
We know those archival outcomes and some initial results of the
[CI repetition](../replication/PLAN.md). We checked binary availability
for both first choices in #167563 and one in #167769. None of these new
four-way measurements has been run. This is a local experiment, separate
from the service estimand. It must never overwrite missing cells.

* Compare the first PR in review-overlap order (R) with the first in
  path order (S). Select every decision in the main window where the
  paired one-query difference has **nonzero width** and every changed
  first choice in the later week, including the observed tie. This
  gives #161208, #164609, #167414, #167563 and #167769. Preserve the
  two windows separately.
* Retain every originally flagged key, including those without an earlier
  match in review. Four versions per event are P, W, P+R and P+S at the
  archived Git identifiers. No substitute changes or inputs. Use the
  same pinned rustc-perf snapshot, matching benchmark, profile, scenario,
  single front-end thread and controlled version strings as in the
  CI repetition. For patched incremental workloads also run the
  preceding unchanged step. Capture the leaf, then measure three new
  compiler or documentation processes per cell per version in
  Cachegrind. Use the median and check repeat ranges. Keep the PR
  revision fixed but allow the review parent to differ as before.
* Attempt the two later events first. Of the three earlier events,
  #167414 and #161208 each require fewer than 10 billion service
  instructions per key. #164609 requires about 200 billion on its only
  key (image, optimized compilation). Put that key last with a separate
  resource decision. Report an incomplete case if the required tools,
  benchmark support, space or time are unavailable. Never treat a
  missing measurement as a nonmatch. Flag benchmark options or outputs
  that cannot be faithfully replayed.
* For each key report W, R and S relative to P. At a local increase
  threshold of 0.2% require both W and the member to reach that threshold
  on the same key. Report the fraction of the original key set satisfying
  this for R and S separately and the difference. Repeat for strict
  positive direction, 0.1% and 0.5%, and require that the minimum across
  three processes still clears the threshold over the maximum of P for
  the separated-ranges check. Give the raw R versus S contrast as well.
  No re-ranking from the local results. Do not infer a service flag,
  fill the bounds, estimate the average benefit on a population, or
  infer an independent defect from a successful local match.
