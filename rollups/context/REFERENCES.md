# Each key has one common reference, even in a sensitivity analysis

21 December 2026 UTC, exploratory. The published cohort, threshold
checks, PR diff statistics, original controls based on a tests-only
label and single alternative reference are known. There are 74
measured unrolled builds in the original window satisfying the
path-plus-diffstat filter. In eight rollups there are three, in eleven
there are two and in 28 there is one. We have not looked up the root
trees for this test or scored the reference ranges. We have seen partial
local CI repetitions.

## Controls and checks

* For all these unrolled versions and each of their corresponding first
  parents, compare the immediate entries of the Git root tree. Require
  the subtrees or files outside `tests/` to have the same path, object
  identifier, mode and type, and a changed `tests` subtree. Report
  discrepancies. A test change can affect build metadata or layout,
  and even identical code can be compiled differently. Call these
  alternative reference measurements, never independent replicates or
  known non-effects.
* Count increasing flags across all of their recorded x86 instruction
  configurations, and again on the originally flagged keys. For rollups
  with at least three such builds, rotate each through the role of W.
  On common keys with identical base counts ask if the remaining
  controls together cover more of this pseudo-W's increases than any
  one of them. Summarize by original rollup. Keep zero-alert choices
  separate. This is a small diagnostic, without a false alarm estimate
  for the project.

## Keep the original question and change the reference

Use complete rollups with at least one verified control and one
remaining candidate. Remove **all** the verified controls from the
members being ranked. Keep the original flagged whole-merge keys D and
the original thresholds on each comparison throughout. Never add new
keys. Consider the original parent count P and each verified control
count Q as alternative reference values for the same key. Try:

1. Split. Keep W compared with P as originally selected, then test
   every remaining member against Q. This removes the mechanical reuse
   of a single parent count across selection and diagnosis.
2. Shared. Compare both W and the remaining members against Q, and
   require both increases on the key. If W no longer qualifies, it has
   no match. It remains in the denominator for comparability.
3. For each method, inspect P alone, then each alternative alone as a
   single build across all keys. Also require a match under every choice,
   or allow a match under any choice. Single out the first alternative
   in roster order. Report gains averaged over events, never over
   all possible reference assignments. Give both event counts and
   agreement with the original decision.

## Range when one can choose a different reference on each key

Consider completions that pick one of these observed reference values
independently on each key, always sharing it across candidates for
that key. In each version of the exercise, the set S of matching
members on a key can only shrink when the reference count increases.
This follows from the positive sign test and the fixed relative
magnitude rule. The additional number G equals

    min over members i of the number of keys with S nonempty and i outside S.

* To minimize G, fix i. A key costs one exactly when the smallest match
  set is nonempty and the largest does not contain i. Otherwise one
  extreme can either remove all matches or include i. Choose the
  cheapest i. The choices witnessing the minimum can vary by key.
* To maximize G, on each key take its smallest **nonempty** set if
  one exists. This weakly maximizes every member's loss on that key,
  so the choices also maximize their minimum after summing over keys.
  A key with only empty sets contributes zero.

Verify both endpoints against exhaustive enumeration on small inputs.
Report how many events must, can or cannot have a positive gap and
the attained bounds on mean normalized gain. Contrast with allowing
each ambiguous member flag to be filled arbitrarily. Where all the
possible sets for a key are empty, retain only that possibility.
These are algebraic sensitivity ranges over recorded values. Nothing
here asserts that noise in new runs is bounded by them.
