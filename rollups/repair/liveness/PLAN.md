# A separate candidate for the field-read cost

21 December 2026 UTC. The 30 source builds in [#165760](../../factorial/PLAN.md)
and their decision tables are known. The first build of the six-arm
[path experiment](../PEEK.md) is running. No result of those six arms
or of the following extension has been collected. This is an exploratory,
targeted change. It does not enter either previous menu.

## Rationale and change

B (#164217) changes dead-code analysis to retain the site of a trivial
field read for diagnostics. Across eight source backgrounds, B increases
the instruction count on `unused-warnings` by 0.302 to 0.532%. This
benchmark has 20,000 aliases and a crate-level `allow(unused)`. The
compiler visits a work list of definitions. Each visit can consult a
hash set with a definition, a lint state and an optional usage site.
In the common case without a site, two bits per definition suffice to
record whether it has been scanned unconditionally or under a lint
allowance. Keep the full set for visits carrying a site.

[Split](split.patch) implements that change. An unconditional scan
dominates all future visits of the same definition. An allowed scan
with no site can suppress only another such visit. Retaining this
asymmetry matters for expected diagnostics. The two bit sets can
allocate space up to the largest index encountered even when scans
are sparse. Analyze the transition relation, check outputs and test
whether changing the lint context attenuates the instruction effect.
Bit sets and state minimization are established techniques.

## Cases and prespecified endpoints

Use a two-by-two comparison. Reuse the Whole compiler and Both (the
upstream replacement plus Peek). Build Split on Whole and Joint on
Both. The only further edit is [split.patch](split.patch). Run Joint
first after Both. Use the original bootstrap and snapshot conditions.

* Primary comparison. On the original five link-mode inputs, can Joint
  keep all four witnesses within 0.2% of the actual parent for each
  cost? Report all four original tolerances and a worst-case comparison
  across the three runs. Include failures of any requirement. Repeat
  with the object outputs separately.
* Mechanism. Compare Split with Whole, and Joint with Both. On each
  binary rerun the original `unused-warnings` source and a control
  changing just `#![allow(unused)]` to `#![allow(unused_imports)]`.
  This keeps imports allowed but removes blanket suppression of dead
  code. The second input is expected to engage less work in the common
  no-site case. Report absolute and relative changes in instructions
  and the difference between changes, with positive savings defined
  as old minus new. Keep the medians for these runs separate from
  the primary counts. The contrast can reflect any work affected by
  the lint setting.
* Generalization. Include the one-, four- and eight-segment paths,
  two object outputs and two executable outputs, unused and derive,
  and all six pinned metadata crates. Report adverse changes and all
  failures. Reuse the 101 diagnostic and 856 syntax checks for the new
  builds, plus the assembly checks. The earlier suite of 18 single
  files tested parsing alone. It is outside this dead-code exercise.
* Additional behavioral check. Take every regular, non-symlink `.rs`
  input in `tests/ui` whose relative path matches
  `dead[-_]code|(?:^|/)derives?/` without regard to case (241 files).
  Use the same differential diagnostic invocation as for the original
  101 inputs on all four compilers. Report any overlap. Compare
  stdout, stderr and status separately, including rejections and
  crashes. These are fixed differential inputs, without harness flags
  or expected-output matching. A matching rejection is not a passed
  upstream test.

Use Cachegrind and three fresh instrumented processes per input and
binary as before. For the new two-input comparison use a seeded
shuffle within each binary. Compilation of other versions can overlap.
Record the exact compiler digest on each measurement. Cross-check it
against the previous evaluation for Whole and Both. These extra
replicates and the other code examples do not turn this into another
independent rollup.
