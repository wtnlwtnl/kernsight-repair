# Keeping a live lookup without re-resolving ordinary paths

This is a follow-up on the [unsuccessful live experiment](refresh.md).
We have seen all of its measurements and both directory alias failures.
In particular, reusing a path name helped, but L still took 709 ms on
nested and the faster combination LK had a stale answer when a parent
directory symlink moved. This protocol precedes all runs of the new
changes. It cannot serve as an independent replication on a new issue.

## Two edits on the installed historical code

Reuse the same Linux checkout, isolated environment, test list,
reference version, original order and lookup oracles. Each edit starts
from the installation of [pytest 9478](path-cache.md), with the fixed
revision, not from a rolled back tree. The file contents and registration
behavior of already imported modules stay subject to pytest's module cache.

* **P** prepares the parent candidates and native path strings once per
  manager, directory and cutoff. Check regular file membership on every
  access with a fresh stat. Fast negatives are limited to absent paths
  or nonexistent directories. Other exceptional cases go through the
  original file predicate.
* **V** prepares a list of lexical path components below the test root.
  On a live lookup validate each prefix, including the configuration
  file, using lstat. Use the cheap absolute key only for a plain path
  under a canonical test root. Revert to the original resolver on any
  link, relative or noncanonical root, parent traversal or unexpected
  failure. Continue to use the installation's original module table.
  Retargeting a directory under the root now **must** work.
* Keep at most 256 entries of each precomputed table per manager.
  No cached file presence or absence, directory membership, module
  list, validity interval or global cache of managers. Require fixed
  project root and ancestors for this manager, local Linux paths,
  no concurrent mutations during lookup and the stock import machinery.
  Do not claim protection against untrusted file modifications.

Use the previously observed time breakdown to fix P before V. The
original lexical change and guarded resolution LK are an external
comparator, ineligible for selection. Do not recalculate a rank from
confirmation, repeat a rejected pilot or exploit the timing results of
earlier trials to certify this one.

## Prospective criteria

1. Repeat all checks twice on the installation, previous, P, V, PV
   and LK. In addition to the previous 393-pass intersection (recompute
   from the fresh observations), output order, release, capacity,
   late-file and all other live probes, require the directory alias
   to follow the new target. Also test parent traversal, symlink
   components with a common filename hard linked across two directories,
   a relative call, a change from a file to a directory and back, a
   broken link becoming valid, and a cutoff change. Use the installation
   as reference. Keep exact results even if a template fails.
2. Use a fresh seed 94781507. Keep the [same session counts](refresh.md)
   and three layouts, the same two stages, monitoring thresholds and
   vote counts. Blind the pilot and confirmation to future observations.
   Include the previous LK in assessment even if its behavior is rejected.
   Keep early alarms, absences and failures in the denominators.
3. As before, the primary question is whether the nested layout produces
   a supported decision for both deadlines. Test the level and the
   conditions for dropping an edit on the original, untouched assessment.
   Report the two other layouts as a transfer check. Measure the complete
   schedule for inspection even on a nonreturn. Separate the cost of
   the actual report and all supplementary comparisons.
4. Treat a follow-up on new unmodified project modules as a separate
   transfer experiment. Do not select a layout or adjust the saving
   requirement after inspecting the new results.

## Results after the freeze

The [full record](../results/live) includes 36 behavioral sessions
and 627 launches for measurement. P, V and PV retained all 393 stable
passes and met the stricter lifetime, order and file change tests in
both processes. LK lost the parent-link case twice. It also confused
two paths to the same inode. On these tests P and V close those
specific gaps. They have no guarantee for an untested plugin, another
operating system or a path modified during a lookup.

All three alarms came at index 22 after replacement at 21. **No
decision survived.** The table gives the median summed collection
and test-loop time in ms over 20 fresh invocations. Calls used for
the decision exclude monitoring, unused arms and external assessment.

|Layout|Nominee and outcome|Calls|Installed|P|V|PV|LK|
|---|---|---:|---:|---:|---:|---:|---:|
|Nested|No nomination|12|1110|644|964|440|491|
|Empty|P, rejected|44|1147|603|1123|556|557|
|Spread|P, rejected|44|1815|1084|1538|843|804|

On nested, PV met the sum condition in two of three pilot
invocations but met both stage deadlines (51.0 and 438.9 ms)
on only one. In the unused confirmation measurements it received
4/16 votes. In the assessment it received 12/20 with both
deadlines. A researcher choosing an edit on those results would
report a success, even though the actual procedure gave no advice.
On empty, P received 6/16 votes and only 2/20 in assessment. On
spread it received 4/16 and 0/20. PV met the job condition in
14/20 on spread, including the collection deadline, but only 4/20
when the test-loop limit was also active. Near the threshold a
favorable median gives an incomplete picture of the decision.

These are the same three layouts used to develop the edits. The
[package transfer](fedora.md) uses different projects. Its selection
and checks were fixed separately.

## Reproduce

Use the setup for [the first study](path-cache.md) and keep both
earlier archives. The second command and tests need no third-party
project execution. Use separate output directories for new trials.

~~~sh
python scripts/live_trial.py --out results/live --verify-source
python scripts/live_study.py --out results/live --refresh results/refresh --verify
python -m pytest tests/test_live_path.py
taskset -c 0 python scripts/live_trial.py --out runs/live
python scripts/live_study.py --out runs/live --refresh results/refresh
~~~
