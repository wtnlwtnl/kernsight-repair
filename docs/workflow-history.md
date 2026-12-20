# Are nested limits edited on their own?

## Why another source

The [ranked search](ci-timeouts.md) found only a few examples,
some duplicated. To study the specification question without a
timeout keyword in the sampling frame, use the 22 May 2026 update
of [Cardoen's dataset](https://doi.org/10.5281/zenodo.20340547).
The [MSR paper](https://doi.org/10.1145/3643991.3644867) describes
an earlier release. This is also a different snapshot from the
[2026 JSS study](https://doi.org/10.1016/j.jss.2026.112824).

The provider started with nonfork repositories at least a year
old, with at least 300 commits, 100 stars and activity in the
previous year. Histories were pulled on 26 March 2026. This is a
selection of popular surviving repositories using GitHub Actions.
It does not represent all CI, and no observation in this study
says anyone requested or approved a rollback.

We know the earlier search results, the archive description, the
metadata header and an example row. We have not counted transitions
or inspected workflow contents from this archive. Input is passive
data. Never execute workflows, expand expressions or collect
credentials, commit messages, personal names or addresses. Only
the two non-auxiliary workflow files are needed. No network service
is required after download.

## Unit and allowable data

* Take all provider links marked M or R, modifying or renaming a
  workflow with nonempty, distinct before and after file hashes.
  Use the publisher's previous file, without inferring ancestry
  by sorting dates. Restrict to YAML in the workflows directory
  on both sides. Report separate counts at each filter and a
  sensitivity check requiring a schema-valid current workflow
  (provider flag). Count each linked file transition once. Collapse
  repeated links with identical repository, commit, path and hash
  pair if present. Do not equate a file transition with a release.
* For the nested question both files must contain the literal text
  `timeout-minutes`. Use this as an inexpensive prefilter. Parse
  YAML as data, allowing ordinary scalars, lists and mappings.
  Exclude aliases, mapping merges, duplicate keys, ambiguous or
  nonstandard structures, files over 2 MiB and malformed documents.
  Require a top-level event trigger and a jobs mapping. Do not
  treat a timeout inside a script as a limit on its parent step.
* Match jobs by key. Require a nonempty sequence of steps and the
  same explicit positive integer job limit before and after. A step
  limit must be a literal positive integer no greater than 360 and
  strictly below the job limit to count as nested. No inferred
  defaults. An expression, equal or higher number cannot stand for
  absence. Report the number of distinct explicit-limit jobs,
  matched pairs and unique repositories at the relevant stages.

## Primary test of an isolated edit

A job pair qualifies when the parsed job is identical after
removing **only** the timeout keys at the step level. Preserve
the ordered steps, names, IDs, conditions, commands, action
parameters, environment and all other job entries. Dictionary
key order is immaterial. Reject ambiguous step programs. Require
a change to a nested timeout for at least one step. Each changed
step must go between absence and a nested value, or between
different nested values. Count the job once and each relevant
step once. Report:

1. affected repositories divided by repositories with an eligible
   matched job and the corresponding job-pair fraction,
2. counts of adding, removing, increasing or decreasing a limit,
   and how often more than one limit changed in the same job,
3. numbers of affected commits, workflows and unique
   (normalized job, old limits, new limits) transitions. This last
   deduplication can count copies of a common change as one.
4. a stricter check retaining only workflow files identical byte
   for byte after removing standalone numeric timeout lines.
   Check schema-valid current workflows separately and show the
   intersection. These are two additional filters on the primary set.

Use a weaker comparison matching unique literal step IDs or
names, first by ID, with unchanged parsed run, uses and with
fields, while still requiring a fixed outer limit. This is
comparable in spirit to the earlier small search. It permits
other job changes, and may miss unnamed steps that can be
compared by position in the stronger structural check. It
therefore need not contain every primary match.

Archive aggregate counts and a minimal transition ledger with
public revision links, digests, job and step positions and limit
changes. Include the original project roster from the small study
as its own subgroup. For illustration take the first commit in
lexicographic repository and commit order in each of the four
directions that passes both extra filters. Check the raw revision
pair in the archived data. Inspect any disagreement before
interpreting those examples.

A parsed job equality need not imply identical behavior. Other
files, workflow triggers, actions, products, machine state and
external dependencies can change. A timeout can concern hangs.
The proposed timing targets are softer and evaluated on completed
rows. This study addresses editability and co-occurrence only.

## Reproduction

Use the research environment. The first two commands recover the
source files and redo the structural matches. The optional examples
folder is for local inspection of the eight raw versions only.
The script checks full archive hashes, checks member contents against
file names before parsing and never writes a path supplied by the archive.
Keep the full data and example files outside any public output directory.

~~~sh
python scripts/workflow_fetch.py
python scripts/workflow_history.py --data data/workflows --examples data/workflows/samples
~~~

To recount from just the distributed [derived records](../results/workflow-history)
or to compare with a new parse of the original archives, respectively, run

~~~sh
python scripts/workflow_history.py --out results/workflow-history --verify
python scripts/workflow_history.py --data data/workflows --out results/workflow-history --verify
~~~

The first command checks cohort accounting and published reductions.
Only the second checks the archive and recomputes YAML matches.

## Results

Start with 4,195,710 recorded versions in 52,956 repositories.
There were 3,759,840 modifications and 41,809 renames, of which
7,487 lacked a valid hash pair and 7,530 repeated identical content.
All 3,786,632 remaining file links had both blobs in the archive and
distinct identities. There were 3,734,686 unique archived blobs, of
which 454,197 contained the literal. At 458,287 links both files
contained it. For 2,913 at least one file was unsupported. Of the
451,055 distinct blobs parsed on demand, 449,123 were supported,
with 1,075,705 job occurrences with an explicit limit. Among paired
files these give 46,453 distinct workflow-ID and job-key combinations,
counting a key on either side. Of 1,096,974 matched job pairs,
10,309 changed the job limit. The remaining 1,086,665 from 366,634
file links are the eligible denominator, including jobs where no
step limit was ever visible in those two versions.

| Criterion | Job pairs | Eligible repositories with a match |
|---|---:|---:|
| Eligible | 1,086,665 | 6,699 |
| Isolated edits | 867 | 102 |
| Also require same filtered file bytes | 629 | 91 |
| Require schema-valid new workflow | 705 | 93 |
| Require both extra filters | 578 | 83 |
| Isolated edit including an addition or deletion | 204 | 53 |
| Alternative ID or name and same action | 950 | 117 |

With the schema requirement the denominator is 1,004,138 pairs
in 6,571 repositories. The primary numerator is 0.080% of all eligible
job pairs and 1.52% at repository level. Of those pairs 95,849
contained an explicit nested limit on at least one side. The
algorithm found 652,949 identical job skeletons after dropping
step timeouts. The primary 867 were spread over 282 file transitions,
415 workflow/job combinations, 165 workflows, 202 repository-revision
pairs and 196 distinct commit hashes. They reduce to 725 patterns.
There were 155 job pairs with multiple changed steps. At step level
there were 309 additions, 15 removals, 769 increases and 54 decreases.
Both structural and name-based definitions picked 799 job pairs.

**Influence check added after seeing the counts.** Just seven commits
in armbian/os contribute 480 pairs across 30 file transitions. Dropping
this repository leaves 387 of 1,031,507 pairs in 101 of 6,698
repositories, including 156 pairs with an addition or deletion in
52 repositories. The numerical increases fall to 257, below the
261 additions. Counts by step clearly depend on repeated changes.

Of the ten projects selected for the small search, seven appear
in this archive. Six supply 918 eligible job pairs. None have a
qualifying nested limit even on one side. The broader population
offers examples of timeouts edited separately. Do not attribute this
practice to the developers of the experimental jobs or infer that
one-half, 1.5 or 20% are their preferred targets.

## Inspection of original files

The first qualifying example per direction was checked in the original
file bytes. Positions in this table count from **one** within the
selected job. The archive ledger uses zero-based positions. The two
line numbers refer to the timeout entry of the changed step in the
old and new file respectively. A dash denotes absence.

| Change and revision | Job limit (min) | Step | Before → after (min) | Lines |
|---|---:|---:|---:|---:|
| [Addition, anx-reader](https://github.com/Anxcye/anx-reader/commit/9988e3dad7f0a7d1d870bc63d9e778ba00a59aff) | 60 | 5 | — → 15 | — / 70 |
| [Removal, cocotb](https://github.com/cocotb/cocotb/commit/eb1e9236ece3d95a3852ee2ae5b7712bd74b780f) | 60 | 19 | 20 → — | 214 / — |
| [Increase, fuels-wallet](https://github.com/FuelLabs/fuels-wallet/commit/771962b6d1c41a3985523524e17961d625e85c3b) | 7 | 8 | 3 → 6 | 47 / 47 |
| [Decrease, stream-video-js](https://github.com/GetStream/stream-video-js/commit/b532f97715c54fa3759faa81e5603830ef086597) | 60 | 2 | 30 → 15 | 146 / 147 |

The addition and increase files have just the indicated edit. In
cocotb a five-minute step limit also appears and a 30-minute one
changes to 40. In stream-video-js there is one new step limit
and six reductions across jobs. The examples are consistent with
the job-level definition. A separate [full extraction](workflow-validation.md)
compares two implementations of that definition.

~~~sh
python scripts/workflow_examples.py --out results/workflow-history --verify
python scripts/workflow_examples.py --out results/workflow-history --sources data/workflows/samples --verify
~~~

The first rechecks reductions and decisions from the derived files.
Only the second can confirm the line numbers in the original snapshots.

A [separate follow-up](timeout-rationale.md) studies public commit
descriptions for the 196 revisions after freezing these results.
It leaves the file-only census unchanged.
