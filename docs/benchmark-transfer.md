# Can decisions survive unknown pairing on published timings?

## Scope and prior access

[Stanojević et al., TOSEM 2026](https://doi.org/10.1145/3838807)
publish [measurements](https://github.com/sstanoje/reproducible-short-running-benchmarking/tree/7013b966aa89b37be7069d4c59d7166b23f31973)
under system configurations for short benchmarks. We have read the
publication abstract, the authors' README, configuration and benchmark
descriptions and the relevant processing scripts. Their study concerns
stability. The comparison of repair decisions below is ours.

Before this protocol we counted the data records in that release,
read configuration fields and a few non-timed command lines, and checked
the structure of log messages with numerical values masked. We have
not examined the distribution of times or scored interventions.
We know the authors' summary of relative variability. There is one
laptop environment and four server environments, each using overlapping
programs and settings. Do not treat this as five distinct research groups
or five independent laptop replications.

The same program has many timings per configuration. There are **no
shared request IDs across configurations**. Repetition 9 in one file
and 9 in another cannot be assumed to share ambient load. A rerun may
also use different work. No outputs establish equivalent behavior across
versions. This study concerns empirical time conditions only. It cannot
authorize a change in system settings, test the output veto or estimate
the success probability on actual matched traffic. No system tuning,
privileged operations or execution of the downloaded code are needed.

## Selection independent of observed performance

Use only the authors' default family, all five suites and all five
environments. Use the two complete two-factor contrasts that include
the intact default and separate one-factor neighbors. Fix bit 0 before
bit 1 for both. These changes refer to **configuration bundles**, including
changes to how a command is run, any isolation settings and thread counts.

|Study|Bit 0|Bit 1|Both|
|---|---|---|---|
|PH|pinning|hyper_threading|pinned_hyper_threading|
|TG|turbo_boost|scaling_governors|turbo_boost_scaling_governors|

Use the folder labels and audit the configuration fields. Report any
inconsistency before attributing a contrast to an individual setting.
Other recorded configurations are outside these comparisons. For each
square take every state in turn as the deployed one. The opposite
corner is the historical reference. Toggling either setting or both
toward that reference gives the three possible interventions. Positions
serve only to break ties between single edits. The methods know the two
sites. No localization accuracy can be inferred from such a shortlist.

Keep 105 benchmark completion durations per record, dropping the first
five as in the processing scripts. In DaCapo lusearch each repetition
has **two** lines with msec. Keep the benchmark's completion duration,
excluding the line about processed requests. In each environment
we expect 66 programs (DaCapo 6, DaCapo con Scala 9, Renaissance 13,
PARSEC 8 and PolyBench/C 30). Verify identifiers, units and positive
durations and retain the SHA-256 of each selected raw file. Stop on
a missing observation. Do not filter by performance or stability.

## Units and decisions

1. The primary unit is one **constructed suite**. For each version use
   a vector of durations for all programs in that suite at the same
   post-warmup ordinal position. Its sum measures total resource time
   for the specified list of benchmark runs. It is not an observed
   end-to-end request or concurrent job. A stage is one benchmark.
   Use each of the five entire lists, without subsampling the programs.
   This gives 40 changes on the laptop, 40 in each of the four server
   environments. Tabulate the laptop separately. Also show single
   benchmark results, 528 changes per environment with one stage each.
2. For the 100 remaining positions indexed from zero, take the first
   23 from the reference, then 23 through 34 from the installation as
   the monitoring sequence. Use the existing two-high rule on the
   total and individual stages, with 16 reference positions. Give no
   credit after an absent or early alarm. Measure the rate of alarms
   on **unchanged** versions as well, once per distinct configuration,
   suite and environment and separately per program. Count any alarm
   within those 35 positions, without constructing a favorable change.
3. Use 35 through 37 for the pilot, 38 through 53 for confirmation and
   54 through 99 for assessment. No reuse across phases. With uniform
   weights freeze the same pilot-derived rule under ordinary ordinal
   pairing in all comparisons. Require the original strict saving over
   20%, 1.5 multipliers, 12 votes out of 16 per confirmation condition,
   24 of 46 on assessment. An initial job-only assessment, Fixed,
   Switch and ranges are secondary. No new choice from re-pairing.
4. The **primary outcome** is the number of supported complete time
   rules at the initial numerical thresholds across these 40 laptop
   jobs, first under ordinal matching, then requiring both confirmation
   and assessment to pass for every pairing. Count supported nonconstant
   rules separately. Retain the original 40 as denominator throughout.
   Show the stages of loss, cases where the initial rule or a reported
   radius depends on pairing, and comparisons in all other environments.
   No significance tests, confidence levels, tuning or prevalence
   claims for this constructed sample.
5. Allow a different bijection from each alternative's vectors to
   control positions, within each phase. Keep times of all programs in
   a vector together. No selection from a favorable alignment. A
   statement remains valid for all pairings exactly when every individual
   required hit and miss has enough votes under its own worst pairing.
   The extreme pairings can differ by claim. Verify the extrema by
   direct enumeration on small arrays and a separate assignment solver
   on the study sample. Every robust level must be no larger than the
   corresponding ordinal one. Test deadline monotonicity independently
   on the smaller programs. Do not assume simultaneous feasibility of
   a set of best-case claims. Keep arbitrary matchings distinct from
   possible shifts in the within-version timing distributions.

## Companion check on known matches

The original paired repair outcomes are already known. For the three
336-change runs in [the rule study](deadlines.md), erase pairing only
within each confirmation and assessment panel, holding the first alarm,
pilot and all observed time vectors fixed. This models a loss of metadata,
not an alternative experimental design. Report how many complete answers,
anchors and individual endpoints can still be supported, and the
additional decision losses relative to the genuine matches. No claim
that arbitrary rematching represents realistic input effects.

### Extraction amendment before scoring

The initial parser expected exact integer nanoseconds. It stopped in a
lusearch log on a millisecond duration with nine decimal places. Across
the selected logs some durations have up to 17 decimal places. Keep
the exact printed numbers. Convert decimal milliseconds to the nearest
integer nanosecond, ties to even, for the timing library. Repeat the
entire analysis with units 1,000 times finer to check sensitivity to
rounding. This is a numerical audit only. Printed precision need not
reflect clock precision. For individual programs pass a duplicate to
the two-position verifier. Doubling both totals and thresholds preserves
all inequalities, and each individual deadline is redundant with the
total. Check this property, use the original one-channel stream to
detect changes, and count each workload only once.

### Configuration audit, before the first timing comparison

A second read stopped because ten command files are absent. These
are DaCapo con Scala on both UMA environments under base and the
four single changes. Keep these ten configurations and mark the
commands unavailable. No missing program or duration. All 175
configuration files matched the expected governor, turbo, maximum
C state, core-isolation indicator, background-load flag when supplied
and simultaneous multithreading settings. One of the 48 available
sets of commands with an isolated core lacks an explicit taskset
command, the [DaCapo laptop combination](https://github.com/sstanoje/reproducible-short-running-benchmarking/blob/7013b966aa89b37be7069d4c59d7166b23f31973/results/dacapo/laptop/default_configuration_results/pinned_hyper_threading/default_config_process_pinned_hyper_threading_off/commands.txt).
The process could have inherited an affinity mask. We do not know.
One Scala directory name includes 'stress' on the laptop, although
all laptop configurations lack a Stress field and the authors describe
ordinary background load. Use the top-level environment labels and
record the folder names. Retain every comparison. Also show a
sensitivity removing any square touched by missing command files or
an isolated-core command without explicit taskset. This removes four
laptop PH combinations and both entire Scala squares in the two UMA
environments. It cannot verify a command actually ran as recorded.
