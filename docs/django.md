# Could changing the measurement alone explain a rollback?

This extension follows the controlled workloads and the design of the issue
study. It precedes local execution of the Django versions. The public timings,
point estimates, some source changes, driver code and batch sizes informed
the question. It is an exploratory transfer to **all** flagged timing changes
in one public project. We looked at six other ASV sites before choosing this
one. Django has recent measurements, a separate driver, a Python package
and a local SQLite configuration.

## A public alarm with two moving parts

We pinned the [published regression page](https://github.com/django/django-asv/tree/fd7b66c44ebff766945793c8586a68325613ed30)
and [benchmark and result archive](https://github.com/django/django-asv/tree/34e99a3266ab9537d264d7cee4df0cb88ddcb2f5).
The 42 rows in regressions.json contain 45 jumps. There are 36 distinct
interval and test pairs, 23 timing methods, 15 intervals and 29 distinct
Django revisions. Each jump refers to a particular host label and interpreter.
We retain repeated exposures and identify them. These are detected jumps on
the dashboard's own fitted segments. They are neither an unbiased sample
of changes nor confirmed program regressions.

The largest fitted change, for invalid form validation, is about 130-fold.
The same method is measured 77,799 times per sample on the left and once
on the right. A form retains a validation result. Normalizing duration by
call count may therefore mix different states. This observation motivates
a crossed intervention. No comparison here assumes the dashboard is wrong.
A successful explanation of the magnitude in a replica cannot establish
what happened on a historical machine.

### Selecting the data

* Expand every jump in the published regressions file. Match the named
  benchmark, machine, Python version and commits to the per-run files in the
  raw archive. Preserve the original median, number of calls, repeat count,
  source identifier and fitted jump magnitude. For a missing low revision
  (a single change in the ASV display) use the high commit's first parent,
  pinned for revisions 80620 and 82403. Do not use the fitted estimates
  in a timing decision. Check the [full manifest](../manifests/django.json).
* Execute the same snapshot of the benchmark driver at both endpoints.
  Use one fixed Linux Python 3.12 environment for **all** pairs. Interpret
  the original platform as metadata and its two batch sizes as settings.
  Do not fetch, build or use the historical system image. Preserve any
  pairing, compatibility or execution failure as a separate outcome.
* Review the code before execution in a disposable environment. Use local
  SQLite databases in memory. Keep test bodies unmodified. Load framework
  code from the two complete historical Django packages in separate
  interpreters. No production database, credentials or public service are
  needed. Preflight may identify environment fixes and invalid setup. Log
  these before collecting any new timing. Freeze all tests and definitions.

## Controlled interventions

On one observation, call the bound benchmark method n times with the
same instance following setup. Start the next observation in a reset state.
Reconstruct form and in-memory inputs before timing. For database workloads
restore the original in-memory database and the initial test attributes.
Do not reset **within** an observation. Garbage collection is disabled
during the timed loop. Record total elapsed nanoseconds from a monotonic
clock and the count. Use latency per invocation including the loop overhead.
Preparation, import, IPC and separate output checks stay outside this timer.

Use seed 470183 to randomize case and arm order, preheat each distinct
cell three times, use 16 initial observations for reference, switch at a
random index in 20 through 28 and retain 12 changed readings. The switch
moves both implementation and count from their old to their new settings.
Use the two-exceedance aggregate [job detector](jobs.md) and the same
1.5 times reference health limit. The first alarm consumes the opportunity.
A premature alarm or absence of a timely alarm leads to no action. The
original public ASV flag does not count as a detector success.

For every jump collect 36 independent **measurement blocks** after monitoring
including all cells in random order. These repeat a fixed driver, not 36
independent inputs or deployments. Thermal and state carryover are possible.

| Code | Calls per observation | Meaning |
|---|---|---|
| Installed | New | Control |
| Installed | Old | N, restore the measurement setting |
| Previous | New | C, restore the code |
| Previous | Old | NC, restore both |

If the settings are identical, collapse to the two versions. Use a
[three-block pilot and thirteen-block confirmation](pilot.md) with a
strictly greater than 20% reduction in latency per invocation plus the
fixed reference limit. Order by size, prioritizing a measurement explanation
on ties. Require the proposed action to pass and every nonempty smaller
action to miss on the same block. Failed invocations supply no evidence of
necessity. A pilot can nominate exactly one set. Never reselect. Compare
to always confirming the joint restoration as a whole, and to confirming
C alone, using their own pilot and the same timing requirements but no
necessity condition. These comparators test an individual feasibility claim.

Measure an additional fixed-count code contrast at the old count, using
the installed version at that same count as its comparator. On the 20
untouched blocks tabulate all timing effects, majority outcomes, agreement
with the chosen explanation and the sensitivity to requiring 17 out of 20
hits and at most three for proper subsets. Describe rare large disproportions
separately. Use both per-jump and per-interval/test summaries. Do not pool
independent estimates from repeated operating systems or benchmarks.

## Function and interpretation

Run additional, untimed observations of all 23 methods' operations at
both endpoints of every interval, including operations outside the triggering
path. Check observable application results such as generated markup, form
validity, query outputs, resolved paths and table state. Compare stable
observations under two fresh initializations. Treat missing comparisons
as missing evidence. Count observable differences even when they represent
a desirable behavior change. Keep these results as a **separate veto** of
any intervention containing C. Require agreement on all 23 operations,
without substituting more timings or trying an alternative. These probes
are narrow checks of backward compatibility. They cannot certify equivalence.

A restoration of N is a diagnosis of sensitivity to the measurement.
It can motivate a fixed-count comparison. It cannot repair application
code or speed up a genuine single call. NC changes the workload and
implementation at once. A timing benefit there does not demonstrate a code
effect. Only an independently supported C at unchanged current count
with a passing behavior panel is a code candidate. Report any earlier
alarms, missed conditions, irreproducible public flags and null results.

A quantitative extension for the two validation jumps ending at 98569
will measure each version on a fresh form with 1, 2, 4, 8, 16, 64, 256,
1,024 and 16,384 invocations. Randomize the 18 conditions in each of
20 additional blocks. Show time per invocation against repetitions, including
both versions. These observations serve only to inspect the mechanism.
No setting from this curve can enter the policy above.

### Compatibility checks and frozen execution details

The preliminary check compared the two runs of each probe **within** an
endpoint. It found two setup errors. The dictionary driver may update
lists from its own input. Keep this post-state in the fingerprint and
run the supplemental dictionary assertions on a fresh copy. Preparing
database migrations twice caused a duplicate content-type error on the
left side of 88177. Use one normal driver setup after restoring an empty
database, then take an in-memory SQLite snapshot for repeated calls.
The controller never edits a Django package or the official timing driver.
Form deprecation warnings are allowed. For database methods, all instance
attributes are checked to be integers before restoring them by value.

Process the intervals in randomized order, shuffle exposures within each
interval and randomize the cell order in every block. Use a common Python
hash seed within each comparison, a separate process per version and
exposure, and a separate pair of processes for the 23 probes (repeated
after resetting inputs). Curves use the two processes from the timing
comparison after the held-out assessments. Summaries label minimality
before the functional veto to distinguish timing claims from code
candidates. The count-only explanation never receives repair credit.
The private bindings select already running interpreters. Code is never
deployed to users. The repetition counts change across 34 of the 45
exposures and the archived identifier of each timing method agrees across
its two endpoints. That identifier cannot catch every setup change.

To reproduce in a trusted, disposable environment on Linux, prepare the
main environment and run the following in the repository root. Allow
space for approximately 314 MiB of verified archives plus unpacking of
both packages in one interval. The source check below does not start the
Django interpreters. It does require the downloaded files.

```bash
python -m venv runs/django-env
runs/django-env/bin/python -m pip install -r requirements/django.txt
python scripts/django_trial.py --fetch --check-only
python scripts/django_trial.py --preflight
python scripts/django_trial.py
python scripts/django_trial.py --verify-source
```

For an offline decision check use
`python scripts/django_trial.py --out results/django --verify` with
the main environment. If interrupted, `--resume` keeps completed intervals
and reruns only incomplete ones. Record interruptions and environment
changes with any timings.
