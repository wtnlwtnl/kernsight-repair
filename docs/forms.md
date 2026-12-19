# After the Django probe suite, does the candidate keep the new behavior?

This is a targeted follow-up to the 45-jump [Django study](django.md).
It covers both intervals with performance-confirmed code choices in
that run. Interval 78380 lost two exact markup probes. Interval 85099
passed the 23-probe panel and had a strong code-only timing effect in
SelectDateWidget. The previous implementation of that release predates
support for additional choice formats. Before this extension we read relevant
changes, some added test bodies and the test runner. We have not run the
following framework test suites, edited this code or measured alternatives.

## A second witness set

Pin the existing [Django manifest](../manifests/django.json) and environment.
Use each installed version's own tests and driver on that version, on its
whole previous package and on each alternative for 85099. Include all
tests discoverable by the ordinary SQLite runner under forms_tests and
model_fields, one process, no Selenium. Use the original local files
including templates. Do not edit expected values, activate tests that the
runner skips, or impute passes to missing results. Run twice with two
hash seeds. Compare each alternative test by identifier only against
tests that passed both times on the installed package. Distinguish failures,
errors, unexpected success, skips, missing executions including import
failures, unstable outcomes and a setup failure of the whole suite.
Record failure classes and count distinct modules. One load error can
affect many tests. Never interpret these totals as independent defects.
If a version cannot run the suite, investigate and report the reason.

Record correspondence to changed tests by the installed test source
compared to the corresponding earlier test module. This is descriptive.
The pass set includes unchanged tests. Use test discovery names rather
than assuming all names correspond to the class defining the method.
Report results for interval 78380 separately, with no new choice there.
It is a check of what it meant to reject a markup change. This study
cannot revise any earlier decision in the 45-jump experiment.

## Two guarded alternatives in 85099

The release changes the normalization of choices for widgets, model
fields and form fields. Consuming arbitrary inputs as a flat list can
bypass these semantics. Many values are already leaves. Test two
programmer-designed early returns in normalize_choices. Both leave the
original implementation in place outside their chosen domain.

* L returns the input for ordinary integers, strings and bytes with
  exactly those built-in types, and for lazy translation promises handled
  as leaves by the existing code. Test types without hashing the input.
* P returns a fresh list of fresh two-tuples for an ordinary list of
  exact two-tuples with leaf values, at permitted built-in integer depths
  0 or 1. The keys and values are reused by identity. Check the entire
  container before returning. Keep mappings, generators, grouped values,
  subclasses and user callables on the old path.
* LP combines the two. Test L first. L, P and LP are the only repair
  family. The fallback handles the rest. The transformation assumes normal
  Python and Django type behavior. Reflective objects, side effects during
  type checks, run-time registrations and different module initialization
  can invalidate this argument.
* Also measure the whole previous package and the simple deletion of
  the new normalization at the widget setter, replacing it by list(value).
  Neither is a nominee. Audit the latter on arbitrary choices too.

The exercise checks selection between developer-provided changes. It is
not an autonomous patch generator. Verify expected input syntax and file
digest and produce a reviewable diff without editing any checkout.
Stage only in temporary copies. No changes to public repositories.

## Fixed timing and additional checks

Reuse the declared 85099 limit and current batch size from the archived
Django run. Use separate interpreter bindings, the original in-memory
driver, and every arm in a fresh random order within each block. Retain
the primary proportional target and absolute bound. Use seed 413021,
three warmups, three pilot blocks and thirteen confirmation blocks
with joint support as in the [pilot](pilot.md). Check the widget output
in untimed probes. Give the smaller change L priority over P, then LP.
Report the two other timings as diagnostics. The framework tests are a
post-confirmation veto, with no reselection. Record a missing or failing
witness separately from performance rejection. Require all observed
installed passes. Do not relax the criterion after a failure.

Repeat the complete experiment in three sessions with new hash seeds,
fresh processes and a shuffled process startup order. Treat the first as
primary, the remaining two as replications. Do not vote over sessions
to change a decision. In every session evaluate twenty further matched
observations on the same public driver. Also use twenty additional observations
of a changed workload. Keep the driver method but vary the year menu
over 1, 2, 4 and 8 years including the original year, balanced within
the session. Keep the same target to expose sensitivity to this shift.
These are related tests of one software change. The behavior panel, source
archives and warm limit are common to all sessions. Never pool as multiple
projects.

Exercise additional non-timed normalization examples on the two shortcuts
and their composition. Check empty and mixed lists, flat pairs, nested
mappings, generators, lazy values, callables and grouped choices. Include
return types, iteration results and calls to lazy factories. Include
the original 23 probes too. Use these as a separate challenge after the
scheduled tests. Time does not establish output preservation. Any observed
counterexample prevents recommending the shortcut unconditionally.
All outcomes are evidence on these snapshots and inputs alone.

## Results with the fixed limit

[Timings and outcomes](../results/forms/forms.json) and
[per-test evidence](../results/forms/forms.json.gz) reconstruct offline
with `python scripts/forms_trial.py --out results/forms --verify`.

|Interval / edit|Retained stable passes|Failures|Errors|Missing|Changed tests affected|
|---|---:|---:|---:|---:|---:|
|78380 earlier package|872 / 887|11|4|0|7|
|85099 earlier package|setup stopped|unknown|unknown|1,436|unknown|
|85099 list setter|1,401 / 1,436|2|10|23|10|
|85099 L, P, LP each|1,436 / 1,436|0|0|0|0|

The 78380 release had 887 reproducible passes across the two seeds,
6 existing errors and 11 skips. The other release had 1,436 passes and
11 skips. Of the stable passes, respectively 25 and 21 were added or
modified test methods. There were no unstable reference identifiers.
The first reversion lost 15 passes in seven modules, consistent with
the original output warning. The more instructive failure is the second
reversion. All 23 original probes matched, yet system checks stopped
both test sessions before any witnesses could run. Five problems were
reported, including fields.E005 on choices. The raw summary calls
these 1,436 unavailable witnesses "lost" for the veto. No inference
of 1,436 failures is warranted.

The list setter alone left 35 passes unverified in five modules. Both
it and the earlier package changed observations for mappings, nested
values, callables and nested callables. None of L, P and LP changed
any of 23 probes or 14 additional examples.

|Session|Decision|Same request hits L / P / LP|Changed menu hits L / P / LP|L / P / LP median paired time ratios, same request|
|---|---|---|---|---|
|Primary|no nominee|5 / 9 / 5|15 / 15 / 16|0.658 / 0.572 / 0.582|
|Replication 1|no nominee|11 / 14 / 13|15 / 18 / 19|0.650 / 0.588 / 0.575|
|Replication 2|L retained|16 / 15 / 13|20 / 19 / 19|0.640 / 0.591 / 0.594|

Each entry in the two middle columns has denominator 20. L had
12/13 fresh witnesses in the third session. In the first session LP
met the target twice in the pilot but lacked joint support. The
absolute limit was 487.14 microseconds per call, at seven calls per
sample. Median installed-version time on identical held requests
ranged from 626 to 978 microseconds across sessions. Paired ratios
varied less than absolute latency. These results support an efficiency
gain and show that this implementation cannot reliably guarantee an
absolute target in this setting. Retain the primary abstention.

### Investigating missing outcomes

The failed startup and variability above motivate two post hoc checks.
Run the installed tests under each label separately, on the installed
package, the earlier one and the list setter. Keep the two original hash
seeds, assertions, source, launcher and system checks. Identify test
identifiers that change status simply from isolation. Keep setup errors
alongside the sets of passes. Independently count observations meeting
each timing constraint on its own in the three original sessions.
Neither check can reinstate any action or replace the primary comparison.

[Separate test runs](../results/isolated/isolated.json) explain the
failure. Both repetitions of the earlier package stopped on five
fields.E005 checks in model_fields. They concerned two fields in
Choiceful and one each in Whiz, WhizDelayed and WhizIter. Running
forms_tests alone removes that setup dependency and gives **14 errors
among 984 stable passes**, spanning three modules. All 14 affected
test methods were added or modified. The list setter still loses 35
witnesses in forms_tests. The two reference pass sets are identical to
the original combined run. Thus the concern survives even after isolating
the suite that stopped at startup. No checks were disabled.

On identical held requests in these three timing sessions, L improved
time by over 20% on 54/60 observations. Only 32 of those also met the
absolute bound. For P the two counts were 56 and 38. For LP they were
54 and 31. The measured speed advantage and the ability to meet a
deadline lead to different conclusions. These are repeated measurements
of one method. One invocation of this ASV method makes seven get_context
calls. Each timing sample invokes that method seven times.
