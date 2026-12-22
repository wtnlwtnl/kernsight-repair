# Can two link preparations share a traversal?

22 December 2026 UTC. This is an exploratory extension of
[the source edits](../liveness/README.md). We have seen the counts for
Joint, the 31 transfer configurations and the first three deletions.
The Debug Hello executable still exceeds the parent by 0.229% in Joint.
We have inspected both the source and compiler arguments. The new
change below has not yet been implemented or measured. Keep the
[original decision experiment](../../DECISIONS.md) and
[native timing comparison](../native/PLAN.md) fixed.

## Prediction from the code

In `CrateInfo::new`, a call obtaining the symbols to export and a
second call obtaining symbols to keep at link time can traverse the
same static dependencies. A symbol passing the export filter also
passes the link filter when the link list is needed. Its linker name
is already in the export record. Patch the compiler to share that
walk and reuse the computed name. Keep link-only symbols, platform
aliases, allocator symbols, metadata, overrides and LTO exceptions.
The walk already existed before #165458. This edit could compensate
for a cost elsewhere, or could specifically reduce the cost of the
additional work per symbol. These are different explanations.

## Code and output checks

* Apply one design to three backgrounds. The primary candidate,
  **Fuse**, adds the traversal change to Joint. Also apply it to W
  and to Z-111 (W without #165458). Compare to each matching
  background. Do not remove #165458 from the proposed candidate.
* Record the actual patch, source trees, bootstrapping settings and
  binaries. Use the original path, bootstrapping tools and library.
  Check the four witnesses, including the six assembly names in the
  spelling witness. Report the controls' expected failures separately.
* Check the export and link lists directly. Use a separate untimed
  compiler with both implementations and compare both ordered outputs
  in the same compilation. Include executable, library and LTO cases
  where supported. Count visits and shared names. Check for unexpected
  differences in behavior before making any recommendation. Never
  include this instrumented version in performance comparisons.

## Fixed performance comparisons

1. Use the existing five costs with executable output on the two Hello
   inputs. Report the object form too. Keep three fresh processes
   and the original 0.2% limit on increases from P. All five and all
   four behavior checks must pass for a solution to that specific
   problem. Show medians and least favorable extrema. Compare the
   change relative to the matching background for each variant.
   In particular, a saving on Z-111 alone cannot be ascribed to
   #165458. Keep the negative cases.
2. Profile Fuse on all 31 earlier [transfer keys](../transfer/menu.csv).
   Compare with the archived local P, W and Joint under the same
   commands. We expect the savings to be concentrated on binaries
   asking for link output. Stratify by actual compiler arguments
   (`rustc`, `--crate-type bin` and `link` in `--emit`, versus all other
   invocations). This classification is observable without the new
   counts. A request alone need not exercise the shared path.
3. Attempt **all 27 remaining configurations** that passed the same
   service instruction budget but were set aside as `other_leader`.
   Measure P, W, Joint and Fuse on these under the same harness.
   This completes the cheap part of the menu. These keys were not
   in the 31-key local experiment. We know their archive labels and
   costs. They reuse benchmark families, including Hello. All are
   matches to A alone. They do not constitute a new random sample,
   a second rollup or a test independent of benchmark selection.
   Record any unsupported inputs or failures without replacements.
4. For each panel keep the primary outcomes separate. Count reductions
   of at least 0.2% from Joint and increases of the same size, recovery
   of the limit relative to P and any new violation. Repeat descriptively
   at 0.1%, 0.5% and 1%. Compare across repeat ranges. Publish the
   counts per input. Do not pool instruction counts as a speedup.

The W and Z-111 controls address the mechanism on the diagnostic
inputs. They are not planned for an additional transfer experiment
with the new patch. The choice to keep working on the failed diagnostic
was made after seeing its result. There is no fresh confirmation of
the five-item criterion, and this check cannot endorse upstream use.
