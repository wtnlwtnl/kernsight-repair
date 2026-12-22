# What predicts a saving when the number of reads is fixed?

22 December 2026 UTC. Mechanism follow-up after obtaining the
[results](README.md) for #166613. Inline reached 0.2% on three of six
configurations and changed the cost even when the inspected snapshots
were empty. We have checked that the same two patches still apply to
the source of #167996, the later rollup chosen for the separate
[scan exercise](../scaling/PLAN.md). We have not built this release,
measured these new inputs or run the field checker on them. Nothing in
this check changes the test, threshold or sample in the earlier plan.

## Contrast

Fix the number of fields at 8, 64, 256 and 614 in turn. Make two
functions that each read exactly that many fields. Every field in
the program is read twice. Keep the number and order of statements,
argument types, field types, field-name lengths, number of calls and
total source length fixed between two arrangements.

* **One** assigns half the fields to each function. Each function
  reads its fields twice.
* **Two** has each function read every field once.

Mark both functions as trivial field readers with Rust's internal
attribute, as in the earlier repeated-read controls. For a third
control, **Ordinary**, use the One bodies with ordinary reads.
This control need not have the same diagnostics or source length.
Use metadata output and one compiler worker. Link no executable.
Do not add any scan changes. Use the unmodified compiler, Inline,
and an untimed compiler with the reference-map assertions. Use
the original patches without adjusting them. Restore the sources
used for the unmodified build and check the complete source tree
before compiling each patch.

## Measurements

Use all twelve programs. For each input measure three fresh processes
per compiler under Cachegrind, pairing work on the same CPU with
the same source and output paths and alternating which compiler goes
first. Report warnings and exits that differ from the original.
The checker separately compares the snapshots and records numbers
of entries and sites. We expect mainly singletons in One, multiple
readers in Two and no sites for Ordinary. Report any discrepancy.

For arrangement `a` and width `n`, let `S(a,n)` be the median number
of instructions using the unmodified compiler minus the corresponding
median with Inline. The primary contrast is

`[S(One,614) − S(Two,614)] − [S(One,8) − S(Two,8)]`.

We predict a positive result. Compare the observed answer to the
range obtained by selecting any of the three measured costs in each
of the eight cells. A positive contrast by itself does not establish
that either input became cheaper. Report the savings of each variant
at all widths in instructions and percentages, including Ordinary.
Also report whether One improves at 614 fields by at least 0.2%
and any configuration getting more expensive by at least 0.2%.

## Limits

This is a targeted test of the consequences of assigning the same
number of reads to different sites. It uses generated programs and
an internal compiler attribute. It cannot establish the prevalence
of such patterns in applications or implicate a particular allocation
site. Changing the distribution of field identifiers may change
costs other than recording readers. The same compiler revision
supports a separate experiment on exported names. Its observations
and its patch are excluded from this comparison.
