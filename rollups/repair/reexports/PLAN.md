# Can #162859 retain the documentation and the earlier cost?

22 December 2026 UTC. Exploratory work after seeing the
[complete subset grid](../../powerset/README.md) and the source of
[#162543](https://github.com/rust-lang/rust/pull/162543). No new code
has been built for this comparison. Versions in this exercise do not
enter the grid or its decision rules.

## What motivates another implementation?

B and C each match four original alerts. On the four matched to C
no cost intervention is required in the local experiment. Including
those matched to B rules out every subset retaining all three
documentation fragments from Rust issue
[#81893](https://github.com/rust-lang/rust/issues/81893). The three
configurations that exceed the 0.2% cap on the entire batch are
184 and 185 (Hello) and 295 (issue-88862). Only the last has a member
match. Removing B meets all 14 cost limits but loses a fragment.
The first two keys both exercise the compiler's treatment of external
crates even with little local source code.

## Proposed edits

1. **Borrow.** B copies each nonempty reexport chain into the
   resolver arena. Ordinary children are obtained from the long-lived
   query result `tcx.module_children`. Try borrowing those chains for
   the lifetime of the resolver. Ambiguous children arrive through
   another iterator and may be short-lived. Keep the original copy
   for them. Use only safe Rust lifetime checks. Do not drop any
   reexports or change metadata formats.
2. **Tail.** When finishing a local import chain, explicitly skip
   empty external tails and append a nonempty one from its slice.
   Retain element order and allow chains longer than inline storage.
3. **Together.** Apply both changes to W. This is the primary
   test of a new implementation. The separate edits are controls.
   Check the source and commands of all builds and report any changes
   required for compilation. The earlier Rust change #162543 supplied
   the behavior, underlying representation and regression test.
   Related [#167463](https://github.com/rust-lang/rust/pull/167463)
   targets metadata size by filtering exports. We do not evaluate
   that approach or claim the first optimization of reexport handling.

## Measurements, controls and decision

* Use the same workspace path, toolchain, settings and source archive
  as in the subset study. Rebuild W and W without B. Require identical
  driver, library, rustc and rustdoc hashes before reusing previous
  counts for those versions. Preserve three new Cachegrind processes
  per measured version and input. Keep every original configuration,
  including null and contrary results.
* Evaluate Together on all 18 inputs. Also measure Borrow and Tail on
  the three exceeded keys and the other B matches (14, 63 and 70).
  These are six distinct configurations. Compare first against W and
  then against P. The small comparisons can show if only one change
  would suffice on those six. Do not extrapolate them to the other
  inputs. Show any increases as well as reductions.
* Primary performance criterion is the [existing 0.2% cap](../../powerset/PLAN.md)
  on all 14 increases versus P, additionally protecting the four
  improvements versus W. Also show the original 0.1%, 0.5%, 1%
  limits. Give medians and conservative pairings of extrema. Report
  the smallest uniform cap needed, too. No retuning from the observed
  counts. This is an attempt to extend the feasible set after a
  failed deletion decision. It is not an unseen test.
* Check the same rendered item as before, then exercise longer
  dependency chains with distinct fragments and an ordinary type
  and an alias. Compare against W and the deletion control. Exercise
  ambiguous external imports and inspect diagnostics as a separate
  check. Report any case where W does not support the expected behavior.
  No performance result substitutes for these checks. No single test
  establishes correctness for arbitrary Rust programs.
* Keep archiving, checks and public release separate from running
  upstream test code. Record input digests, counts, exit status and
  compact results. Do not commit compiler executables or submit edits
  upstream.
