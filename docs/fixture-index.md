# Can the lookup be changed without renaming fixtures?

## Rationale and chronology

This is a follow-up to the [pytest case](fixtures.md). The small
name-based edit changes what a plugin can see, and a transplant of
UnitTestCase.collect has already lost hooks on a green test run.
The upstream optimization of ancestor lookup in PR 7931 changes a private
API and some tests. While the first study is running, we have seen the
probe results, part of the module outcomes and the reviewed 2019 and
2020 source of the lookup routines. We have no timings of either index
below. This is manual maintenance on one known case. It does not add an
independent regression to the study.

The question is whether we can avoid the name and interface changes,
and which of two lookups actually needs to be optimized under a fixed
latency requirement. Use the production file _pytest/fixtures.py in
the two already pinned installations. Keep collections and registrations,
node and fixture names, inheritance and the lookup methods themselves.
Make two independent forward edits.

* D indexes registrations of autouse fixtures under the original string
  prefix rule. Empty, exact and preceding a colon or slash count.
* E indexes repeated factory definitions by the old node component rule.
  That rule splits only the final path component on the double colon.
  Respect registration order including insertion before localized fixtures.

Store ordinal positions and sort hits by those positions. Looking up an
ancestor before a descendant does not always preserve registration order.
Keep the indices on the same manager object, grow with the original lists,
and rebuild after an internal out-of-order insertion. Test the index
against both original predicates, including punctuation, bracketed IDs,
late plugins, out-of-order registration, duplicates and replacement lists.
We assume the reviewed registration paths. A plugin directly rewriting
a registered key or reordering an internal list is outside this assumption.
Exercise this limitation explicitly. An added attribute and extra memory
are visible changes. No case is counted as fully equivalent by proof.

## Procedure

Use the [fixed snapshots and dependency versions](fixtures.md) in
disposable interpreters. Keep the earlier study, including name-based
outcomes, intact. New random seed 2419635. The primary case is the 2019
unittest workload. Include the plain xunit and mixed workloads as separate
checks on the same installation. Repeat all three with the 2020
installation as a transfer, using the earlier reference performance as a
maintenance target. Never count the transfer as a new 2020 regression.
Each large collection has 1,000 generated classes with three methods each.

1. On each workload, record three fresh processes as warmup, then 16
   further invocations on the 2019 parent, and a switch after a random
   total of 20 to 28 measured requests. Observe 12 requests on the 2019
   installed version. Use the first two successive high readings and
   the existing aggregate trigger. Report an early or missed alarm.
   The earlier reference sets both eras' ceiling at 1.5 times the
   median of its first 16 observations. The contract also requires a
   strict reduction of more than 20% from the installed arm on the same
   request. Record one diagnostic profile on each version, comparing
   the two lookup paths rather than treating elapsed time as a causal
   label. No profile contributes an outcome vote.
2. Fix the two edits in advance. Time every subset including no edit, in
   randomized order on each request. Time a separate published or prior
   alternative for comparison only, C on 2019 and PRs 7929+7931 on 2020.
   A separate alarm or late veto cannot change the family. Require the
   same ordered node identifiers, 3,000 tests and no executions. Use
   3 pilot, 26 further and 20 held blocks per era and workload. Use the
   [nested rule](grades.md) on the two switches, with D before E and the
   first 26 or last 16 fresh confirmation blocks as applicable. Also
   give the simultaneous 14/18 comparator. Show decisions for all
   requests even when the alarm stops the primary path. Label these
   latter decisions as conditional interventions.
3. Use the existing six probes plus the plugin name observer on every
   distinct version and all installed suite panels, with two new hash
   seeds and the same harness as before. The guard requires unchanged
   observations, unchanged discovery, and retention of all stable passes.
   Compare the names and actual order as well as test exits. Do not
   switch to the next arm after any veto. Report any mismatches and
   unstable observations. Record the changed source size and the actual
   elapsed and process memory costs.
4. As sensitivity, check collection on ordinary installed pytest project
   modules (the same source groups used in the panels) under all four
   actions, in 12 more matched blocks per era. Exclude nested test
   execution. Record ratios without imposing the 2019 target. This is
   an overhead check on the project's own tests. Keep failures and
   count the collection correctly even when some IDs are skipped.
   No selection, thresholds or causal claims on this control.

The archive contains timings, named observations and digests, without
redistributing upstream source. Restrict claims to isolated collection,
the tested versions, the known registration interface and this host.
Report all preflight adaptations, exclusions and departures here.

## Implementation checks

Using a development hash seed of 91023795, each of the ten source
overlays collected the same 60 node IDs in the 20-class smoke check.
The two project collections returned 295 and 340 IDs respectively,
with all five alternatives in each era returning the same order.
The smoke test inspected discovery and exit status only. It does not
enter the evaluation. The ordinary control includes each installation's
panel modules together. The study checks fixture name sequences as well.

The [in-memory preview](../kernsight/fixture_index.py) accepts only the
reviewed production file digests. An index stores positions rather than
references to the named groups. A scan in registration order yields all
positions whose key is a qualifying prefix. Concatenating the postings
of the distinct qualifying prefixes and sorting their integer positions
gives the same sequence, even with repeated names. These are distinct
prefix predicates. In particular, the path components in E cannot be
inferred by simply scanning the colons used by D. The empty key occurs
once. A late insert in the existing parsefactories method invalidates the
affected index. List replacement and observed shortening also rebuild it.
The definition lookup uses the pinned ancestor predicate and bypasses
_matchfactories. Plugins overriding that private method, replacing keys
in place or changing the meaning of ischildnode are unsupported.
No edits are proposed to an unrecognized file.

## What changed

The [observations](../results/index/) include 1,842 completed
invocations with no harness failures. The 2019 unittest alarm fired
on the second installed observation. In a single profile of that
installation, matching factories occupied 3.44 seconds cumulatively,
against 0.40 for looking up autouse names. This identifies a place to
try an edit, not its effect. The actual intervention under E adds 37
lines and deletes one. D alone adds 33 and deletes ten. Both together
add 39 and delete eleven because they share machinery.

The table gives held medians in seconds, then counts meeting the
target on 20 new requests. Decisions use separate samples. An empty
decision means abstention. The 2020 checks in each
pair of rows use the corresponding 2019 alarm and limit.

|Collection|Year|Ceiling|Installed|D|E|DE|Alternative|Split|Simultaneous|
|---|---:|---:|---:|---:|---:|---:|---:|---|---|
|unittest|2019|1.334|3.065 (0)|2.863 (0)|1.128 (18)|0.937 (20)|1.146 (19)|E|–|
|unittest|2020|1.334|1.978 (0)|1.842 (0)|1.131 (19)|0.938 (20)|1.108 (20)|E|–|
|xunit|2019|2.075|5.750 (0)|5.363 (0)|1.893 (15)|1.546 (20)|5.794 (0)|–|–|
|xunit|2020|2.075|2.315 (0)|2.148 (2)|1.423 (19)|1.243 (20)|1.181 (20)|E|E|
|mixed|2019|1.461|2.943 (0)|2.623 (0)|1.668 (2)|1.273 (20)|2.494 (0)|–|–|
|mixed|2020|1.461|1.660 (0)|1.559 (4)|1.236 (13)|1.021 (20)|1.073 (20)|–|–|

In the primary instance the split rule used 64 calls and kept E.
Its held median paired improvement was 62.0%. The faster double edit
is excessive under this goal. On mixed 2019, both edits together
were necessary by the same assessment and the pilot missed them.
On xunit 2019 the pilot proposed both. Confirmation supported a
restoration but would not justify both. The simultaneous method
returned E only on xunit 2020. The transfer cases are conditional
checks on a second snapshot, not three more regressions.

All three edited versions matched the probes and retained 285 and
329 stable installed test passes across the panels. The 2019
alternative changed observed names, the 2020 alternative lost nine
stable passes on each hash seed. These are reasons to decline
a transplant subject to the old contract. The upstream patch shipped
with tests for a changed interface. On small project collections
E retained names and order on all 12 comparisons per era and took
median time ratios of 1.025 and 0.935. Do not extrapolate gains to
ordinary collection. The run took 4,923 seconds with a largest
individual process peak of 114 MiB. The archive uses separate
[offline analysis](../scripts/index_study.py) and
[measurement](../scripts/index_trial.py).

~~~bash
python scripts/index_study.py --out results/index --verify
# Optional new measurements after preparing the historical report environments
python scripts/index_trial.py --envs ../report-env --data ../data/reports --reports runs/reports
python scripts/index_study.py
~~~
