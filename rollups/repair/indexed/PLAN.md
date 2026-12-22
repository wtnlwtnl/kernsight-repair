# Comparing two representations of the visited state

22 December 2026 UTC. This is an exploratory follow-up. We know
the outcomes on Joint, the earlier tests and edits, and the history
and menu of [the small rollups](../../powerset/README.md). We
inspected the four changes to reconstruct #166613. Its third change
optimizes the same scan as Split. We have since read the [pull request
text](https://github.com/rust-lang/rust/pull/166264). Both the PR and
its implementation predate this study. We make no priority claim for
separating the common and site-specific cases.

## A direct comparison to a real fix

In #165760, B (#164217) matches 35 of 158 increases, including
four shared with A. A later change, #166264, uses an indexed vector
plus a map to store the strongest context. The PR specifically
mentions `unused-warnings` and `issue-58319` as examples with very
different occupancies. They are also the two workloads in the nine
budget-eligible B matches. This is a selected comparison. The
discussion does not establish the cause of the earlier alerts or
prove a link between the two maintenance decisions.

1. Before collecting new profiles, follow **all 158** exact historical
   keys to #166613. For keys in an available comparison to the same
   parent within the second rollup, count downward alerts in the
   isolated #166264 build and at the later whole rollup. Separate
   keys matched by B, including the four shared matches, from all
   remaining keys. Keep missing results explicit. Report the service
   rule and the further 0.2% floor. The two rollups have different
   parents. Compare local directions within rollup, never subtract
   costs across weeks.
2. Compare Split against unchanged #166264 at its own historical
   base. Applying the latter earlier would change an important
   assumption. In the [older compiler](https://github.com/rust-lang/rust/blob/6f1c7ee0ec0ea64802f4b7a184b63b7efb645b3b/compiler/rustc_middle/src/ty/context.rs#L1468),
   `tcx.definitions()` asks for `analysis`, which itself requests
   [dead-code checks](https://github.com/rust-lang/rust/blob/6f1c7ee0ec0ea64802f4b7a184b63b7efb645b3b/compiler/rustc_interface/src/passes.rs#L1244).
   By the later revision the dependency had changed to `required_analysis`.
   We observed that porting Split forward only requires adjusting
   patch context. Check that the edited lines are identical.
3. Use two backgrounds. At the later parent compare 0000, 0010 and
   0000 plus Split. With the other three changes compare 1101, 1111
   and 1101 plus Split. Bits refer to the [later roster](../../controls/PLAN.md).
   In particular C in this study is the later #166264. Keep the
   original 16-subset analysis and rebuild unchanged. No subset has
   been built for this rollup at the time of this note. Use the frozen
   suite and the same two version controls, compiler settings and
   instrumentation as for that analysis. Preserve binary hashes for
   every comparison. Use three new processes per version and input
   where the original design lacks a measurement.
4. Use all nine B matches from the [31-key panel](../transfer/menu.csv)
   and all four local alert keys of #166613. The later keys are all
   on `include-blob` and have no upward single match. Remeasure the
   same benchmark settings. Separate the six cases on `issue-58319`,
   the three on `unused-warnings` and the four on `include-blob`.
   For each background report the ratios for both changes relative
   to neither, then Split relative to the indexed implementation.
   Count improvements and increases of at least 0.2% relative to
   the denominator and report the full range of each ratio across
   measurements. Also retain directions and thresholds of 0.1%,
   0.5% and 1% for context. Do not average the workloads into an
   overall speedup.
5. Check status and diagnostics on the later versions. Use the
   same file selection by path as in the [original probe](../liveness/spot.py)
   on the later snapshot. Check the earlier field-read witness.
   Record unavailable inputs, disagreements or failures. No timing
   number suffices to certify equivalence.

The goal is to find out whether using a known upstream implementation
changes the assessment on the selected inputs. This does not estimate
a probability of discovering a faster patch, and no result from it
will be used to redefine the earlier tests.
