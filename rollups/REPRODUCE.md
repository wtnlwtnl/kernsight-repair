# Reproducing the Rust rollup study

Work in `rollups/` from a checkout of branch `research/rust-rollups`. Alternatively, use the directory containing `index.html` in the extracted
[review ZIP](https://raw.githubusercontent.com/wtnlwtnl/kernsight-repair/research/rust-rollups/rollups/review.zip). The historical experiments at the repository root
use different populations and different outcomes. No command in the
first three sections needs a GitHub login, a Rust compiler or live data.
The [measurement notes](MEASUREMENT.md) describe interrupted attempts
and how the retained records were selected.

The [incomplete-panel check](context/DEPLOYMENT.md) covers all flagged
rollups and the following week. Run `python -S src/all_alerts.py` to see
which decisions survive missing comparisons. Its replay is also part
of the offline pipeline.

## Checking a downloaded review copy

An extracted review ZIP uses the same layout as this directory. Run
`python -I -S review_package.py` alongside its `RELEASE.sha256` inventory
to check the files after extraction. To inspect the archive without
extracting it, use `python -I -S review_package.py --check PATH_TO_ZIP`.
A successful check identifies the source Git tree and verifies the bytes
listed inside the archive. Compare the checksum of the ZIP to a separately
obtained release hash when checking provenance. The included inventory
alone cannot authenticate the sender. Source repos and generic GitHub
branch downloads have no such inventory.

From a Git checkout that includes the study, `python -I -S review_package.py
--make ../study-copy.zip` packages the last committed study tree, excluding
`review.zip` itself. It includes the inputs, editable manuscript and
programs. Large compiler builds, response caches and private directories
are absent. Recompression on a different zlib version may change the
archive bytes.

## One independent check

On a machine with Python 3.11 or newer run

```sh
python -I -S src/independent.py
```

The independent reader imports only the standard library. It verifies the
archive hashes, reconstructs the threshold by inversion, joins the records,
recomputes the key outcomes, checks 511 stopping decisions and enumerates
missing outcomes per key for 7,080 paired prefix bounds. Expect
351 rollups, 3,225 members, 177 events with increases, 73 complete panels,
31 positive events, 1,270 flagged keys, 899 best and 1,059 union matches.
The mean gain is 0.08456278 as a fraction. A second code path in the same
project is a consistency check. It is not an external reproduction.

## Rebuild the numerical tables

```sh
python -I -S reproduce.py
```

The runner copies the input archives, observation logs, tests and source
into a temporary directory. It omits generated table directories, reruns
the analyses in dependency order, recreates the selection of repeat cases
and compares the generated rows with the release. This command omits
resampling, the matched continuation comparison, integer programming, unit
tests and graphics. Add `--keep ../new-audit` to retain the fresh calculation
in a new directory outside `rollups/`. Add `--archive-only` to omit the
CI transport and subset studies. The three earlier compiler case studies
still run from their archived observations.

For the full calculation, install [the pinned direct dependencies](requirements.txt)
in a virtual environment. We tested Python 3.12.14 on x86-64 Debian 13.
The installation needs network access unless the wheels are already available.
The actual calculation is offline.

```sh
python3 -m venv ../rust-env
. ../rust-env/bin/activate
python -m pip install -r requirements.txt
python reproduce.py --full
```

The full run adds 20,000 paired resamples of events and of calendar weeks,
matched continuation budgets, the unit tests and a second solver for 490
minimum-cardinality projections. The latter uses SciPy mixed-integer
optimization and checks the returned integer decisions. To run the
checks separately use

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
python src/independent.py --milp
```

CSV rows must have identical order, keys, integers and text. For printed
floating-point fields the runner allows relative error `2e-10` or absolute
error `5e-12` to accommodate numerical libraries. It also reports byte
identity separately. Resampling uses seed 165760. The acquisition code is
present for provenance and is never called by this runner.

## Inspect the complete panels

[Download the self-contained explorer](https://raw.githubusercontent.com/wtnlwtnl/kernsight-repair/research/rust-rollups/rollups/explorer.html)
and save the file as `explorer.html`. Open the saved copy in a current
browser with JavaScript enabled. No installation or network connection
is needed. Choose English in the header. Only explicit links to the paper,
the repository, PRs and commits leave the file. Change the signal
definition, choose a panel by rollup or member number and replay the
policies. The top partition uses the best member in hindsight, with ties
broken in roster order. The chart below uses cumulative matches in the
selected order. Their numbers answer different questions.

With the original service definition only, choose **Shared flag count**
or any of six other review priorities. A separate box compares the
result of exactly one probe with path order, regardless of the active
stopping rule. The next-case button cycles through changed first choices,
including ties in coverage. Sources in the member table link directly
to selected pre-merge reports. Each uses a different reference.

The third panel is available under the original x86 instruction rule.
Each column keeps the set of eligible alerts fixed, comparing candidate
PRs with other PRs on those same keys. Try **x86 and Arm instructions**
with a 0.2% margin on #165760. The best candidate misses 20 of 96 keys.
Switch between #165458 and #165569 to see the two directions of the
comparison. The cycle option retains x86 instruction flags, imposing
the selected margin on both measurements. It does not require a cycle
flag. See [the design](context/MARGINS.md) for the complete definitions.

The CSV button exports all member comparisons and the joint version for
each currently displayed key. Position 0 denotes the joint version. The
columns `instructions_relevant` and `cycles_positive_flag` use the original
service rules, with a direction requirement only for the latter. The
`match` column incorporates direction and the selected definition. Blank
cycle fields mean a common cycle comparison could not be formed. A
zero flag is distinct from missing data. Under the original rule the
`review_` fields expose the selected earlier report, parent, version,
counts and direction-filtered service flag. A blank count means no
paired observation. The `priority_` columns link the evidence for a
review priority. For the two rules that also use older PR revisions
the priority and same-revision comparison can differ. See [tries/](tries/).

The ordinary replay rebuilds the file from the verified release and
compares its digest. The optional `python src/check_explorer.py` loads
the page into a disconnected browser, verifies 320 nonempty panels across
six settings, 584 stopping decisions including exhaustive search,
2,544 prefix entries, 2,044 paired review-priority comparisons and 803
additional chronology checks against the output tables. It checks the
direct contrasts independently computed in JavaScript for 1,122
panel and rule combinations and 3,509 candidate examples in the main
window. The test also exercises the
language switch, filters and CSV export on desktop and mobile layouts.
This separate UI check was run with Playwright 1.62.0 and Chromium 156.

## Which details to open after seeing the summaries

Save [the standalone replay](https://raw.githubusercontent.com/wtnlwtnl/kernsight-repair/research/rust-rollups/rollups/attention.html)
as `attention.html`. The page uses the 73 original and six later
complete panels. Select English and run to the stopping decision.
The button to check for missed evidence appears only after stopping.
The data are embedded locally. The score reads only counts, previously
observed matches and path priorities. The simulation can decrement a
single positive count or replace both counts with zero, exactly as in
the [stress tests](context/STOP.md). A separate cautious rule stops
only with all alerts matched or all rows opened. An observed contradiction
triggers a full scan. Use `?lang=en#167793` after the filename to start
with another PR in English.

Select the second or third question for the [additional coverage
bounds](context/GAIN.md). These require unmodified counts. Compare path
order, descending total and remaining capacity. The range uses only
the currently opened matches and the unseen category limits. For #165760
the binary decision in descending total order takes two details. At
that step the interval is [31,58]. Open five to determine the exact
number of matches missed by the best member. The button below the
decision shows the answers and hindsight minima for all three goals.

Use **Save visible data (JSON)** to make an input for the
[standalone decision tool](TRIAGE.md). This contains the full target
list and row counts, but no detailed answers on unread members.
The default offline reproduction compares that program to the study
calculation on all panels, including allowance for a faulty summary.

To ask how many details could still be required before learning their
contents, use `python -I -S reserve.py triage-example.json` alongside
`triage.py`. The [budget analysis](context/BUDGET.md) gives the smallest
worst-case reserve for each question under valid upper bounds, one excess
match (`--trust one-count`) or one faulty row (`--trust one-row`). The browser
test checks all three sets of required views at 665 states across both
windows, with no access to hidden identities of matches. The
[reopening table](results/reserve_risk.csv) compares the guarantees
on exactly the same observations.

The separate [robustness analysis](context/ERRORS.md) asks whether a
second match could be certified when one count or one row may be wrong.
It uses the same panels and is included in the offline calculation.
Its perturbed binary decisions are in the CSV tables. The interactive
perturbations above are for union recovery.

The standard replay checks the digest after running `python -S src/attention.py`.
The optional `python src/check_attention.py` compares every trace and all
539 constructed faults with the Python results. It checks 711 intervals
and the two stopping costs in all 237 panel and policy pairs. For each prefix it makes
unopened answers inaccessible and checks that the next choice is unchanged.
It also tests the mobile and desktop controls in a disconnected Chromium
instance. This is a demonstration on a local copy of all results.
It does not issue requests to the upstream bot.

To change the alert list without losing the evidence already collected,
open [the subset replay](targets.html) offline. The default reproduction
also checks its digest. The [design and controls](context/REUSE.md)
explain the two example panels and the additional browser test
`python src/check_targets.py`.

## Reading and auditing the paper offline

The [standalone article](read.html) includes the appendices, bibliography,
equations in MathML, charts as embedded SVG, and links from indexed measurements
to the displayed inputs. Save the file first if the host shows source text.
Open it in a current browser. A number with a dotted underline opens the
source details, including the CSV row when the input refers to one row.
Aggregates such as table lengths have no single source row. Expansion uses
local data. Following a file link or DOI needs a connection. Without
JavaScript the paper, figure captions, references and file links remain
readable. Use the PDF for page numbers and the original typesetting.

From the study directory, the lightweight check verifies source digests,
indexed numbers, source rows, figure hashes and link targets against the
release. It does not recompile the typesetting. The browser exercise also
requires Playwright for Python and Chromium on PATH.

~~~sh
python -I -S src/paper_web.py --check
python src/check_paper_web.py
~~~

To regenerate the page, first reproduce the numerical and figure indexes
and the PDF with its bibliography. With the same TeX environment and
Pandoc 3.1.11.1 on PATH, use
`python -I -S src/paper_web.py --kit /path/to/original.zip --page ../reading-copy.html`.
The reader script compiles the trusted manuscript in a temporary directory
to resolve references. It requires byte agreement with the released PDF
and bibliography. It interprets the study's particular TeX conventions.
It is not a general LaTeX converter.

## Figures and manuscript

Open [the figure guide](figures.html#en-1) in the extracted directory.
The plots and bilingual notes are embedded. Each expandable panel links
to the corresponding inputs, lists the generating function and provides
a command for regenerating that one plot. Follow the links within a
complete copy of the release. The [index](figure-index.csv) retains one
row per figure and input, including the input size and SHA-256, PDF and
SVG digests, and the function location. An input identifies the entire
file. Figures may use subsets of its rows. The list covers direct data
inputs and the program for generating the parser examples, excluding
integrity manifests, transitive dependencies and fonts.

`python -S src/figure_reader.py` checks file hashes, diagram order, embedded
images, notes and index without loading any external packages. The optional
publication command `python src/figure_reader.py --write` regenerates all
figures into a temporary folder and checks that their PDFs match the
distributed PDFs byte for byte before publishing SVGs of the same figures.
This strict check depends on the original rendering environment. Recreate
the PDFs first if making a different edition. With Chromium and Playwright
installed, `python src/check_figure_reader.py` exercises both languages,
every figure and the corresponding links across five offline window sizes.

The article reads [numerical inputs](manuscript/numbers.tex) for the
main endpoint, its intervals, sensitivity checks, policy table, summary
costs and motivating reversal. The comments identify the source rows.
`python -S src/paper_values.py --verify` checks the file against the
released CSVs. The full replay regenerates these inputs from fresh tables
and rejects a difference. This check does not cover every number in
the discussion or validate the interpretation of an observation.


The [reviewer index](number-index.csv) identifies the CSV field, source
row or aggregate, raw value and unit conversion for each named input. It
also lists where the value is used and the SHA-256 of the corresponding
table. For an interactive view, [save the standalone file](https://raw.githubusercontent.com/wtnlwtnl/kernsight-repair/research/rust-rollups/rollups/number-index.html)
as `number-index.html`. Try `sign.reads` or `25.51`. Input IDs are unique
but a displayed value such as 31 can occur in unrelated comparisons.
Read the surrounding sentence or table for the unit and denominator.

Use `python -S src/number_index.py --verify` for an offline check. After
editing a passage, run the same command without `--verify` to update line
references. The source paths on GitHub track the branch. For historical
copies use the referenced lines within the same checkout. With Chromium
and Playwright installed, `python src/check_number_index.py` checks all
selections, responsive layouts and filters without loading any live site.
The bounded Crossref [search record](literature/README.md) has its own
offline check in `python -I -S literature/discovery.py`.

Install the Liberation Sans and DejaVu Sans Mono fonts for the vector figures. Run

```sh
python reproduce.py --figures --keep ../illustrated-audit
```

This includes the full calculation. It also regenerates the figures in
`../illustrated-audit/manuscript/` directly from the new tables. Font
libraries and PDF backends can affect the file digests. The journal source
and build instructions are in [manuscript/](manuscript/).

## What each number counts

* [archive/events.csv](archive/events.csv) records one row per qualifying
  merged rollup. `event` is the Rust PR number, `base` the first parent and
  `version` the bundle commit. `overall` is the historical summary category,
  independent of the operational increase rule.
* [archive/members.csv](archive/members.csv) records every PR in successful
  roster order. `version` is its isolated commit, possibly absent. A nonempty
  version identifies a build opportunity. `triage_slot`, `notice_pr` and
  `notice_id` indicate how a comparison was sought. The file retains diff
  statistics from both the PR and the actual unrolled commit.
* [archive/comparisons.csv](archive/comparisons.csv) links `(event,variant)`
  to both revisions, status, PR, time and digest of the service response.
  `variant=event` on the whole merge. Separate comparison types capture
  follow-ups. The mismatched PR is retained and excluded by status. A
  response can be absent for a member with a valid commit. The unannounced
  builds [audit](context/UNANNOUNCED.md) is separate.
* [archive/instructions.csv.gz](archive/instructions.csv.gz) holds 829,590
  reported comparisons at the configuration level. `base` and `value` here
  are instruction counts. `threshold` is the fractional noise threshold
  returned by the service. `relevant` is its magnitude decision before
  filtering the direction. Join `cell` to [cells.csv](archive/cells.csv).
  The full key consists of benchmark, profile, scenario, target, backend
  and number of front-end threads. Each comparison is a summary and does
  not expose its underlying run distribution.
* [tries/](tries/) matches pre-merge review builds by Git parent and
  cross-checks performance on the same keys. It includes the rules for
  review-time promotion and the partial comparisons.
* [later/](later/) contains a separate week with the same cutoff. Its
  cell identifiers are local to that archive. The main replay includes
  this check but keeps the two sets of results separate.
* [history/](history/) holds mainline instruction series and interpolation
  indicators. [The two offline segmenters](SEGMENTATION.md) also have a
  frozen list of cuts here. Python verifies their input hashes and
  recomputes directions and downstream decisions. Only refitting the
  positions needs R. [cycles/](cycles/) holds matched counter comparisons.
  [context/](context/) indexes discussion and later changes.
  [The announced lists](context/lists.csv) link the summary rows to
  selected benchmark names. A complete panel covers the original flagged
  targets only. See [the scope audit](controls/UNION.md) for other keys.
  Full comment
  bodies and identities are excluded. [results/](results/) holds derived
  event, key and policy tables. [estimates/](estimates/) holds estimates
  and sensitivity intervals.
* [case/](case/), [abi/](abi/) and [mechanism/](mechanism/) hold observations
  from official compilers for specific hypotheses. The
  [production profile audit](abi/SERVICE.md) includes public response bodies
  and checks their extracted counts in the offline tests. [replication/](replication/)
  follows one selected contrast per positive event. [factorial/](factorial/)
  varies four members on a larger rollup and tries a replacement.
  [repair/](repair/) retains the forward edits, cost probes and output
  checks. Its subdirectories separate [liveness](repair/liveness/),
  [workload transfer](repair/transfer/), [single removals](repair/removals/),
  [upstream UI checks](repair/ui/) and [native time](repair/native/). The
  31 keys used for transfer and removals are shared, unrelated to the
  count of 31 rollups in the CI repetition design. [partition/](partition/)
  traces one compiler workload. [confirmation/](confirmation/) checks
  five cases with informative first choices.
  [powerset/](powerset/) and [controls/](controls/) use complete four-member
  source combinations. Letter assignments are local to each experiment.
  [Protected alerts](controls/PROTECTION.md) compares the first member,
  all matched keys and the full set of alerts on measured actions. It
  counts all workload subsets, including ones with the same minimizers.
  A basis point (suffix `_bp`) is 0.01 percentage points. A miss in a
  replay concerns attainable evidence. A failed cost check concerns a
  specified measurement target. Neither is a confirmed software defect.

### Follow an individual observation into the paper

For a visual trace open [trace.html](trace.html#en-195). Switch from
195 (Hello) to 283 (a field-read diagnostic), 286 (two matches), 301
(no match) and 25 (outside the local budget). Each graph uses 24
positions before the merge. Changing the right boundary selects
previously fitted breakpoints. The controls for local cost use
unrounded triplicates and do not change the service flags.
Select any cost label or behavior score for the underlying record.
Open the page from the unzipped package for relative links. To
regenerate it from the archive and computed tables, run
`python -S src/alert_path.py`. An optional browser test
`python src/check_alert_path.py` uses Chromium and Playwright.
The text and JSON downloads cover the active task and the selected cost
rule. They do not modify the source or launch new compiler runs.

To check the article’s four-version table directly from process counts,
use `python -I -S src/workload_audit.py --four-versions --cell 283`.
This separate implementation reconstructs all 158 flags, keeps every
one of the 58 eligible tasks and uses exact fractions on all pairs of
recorded runs. It prints the raw counts for 283. Change it to 25 for
an example with no local verdict. It checks the 464 decisions at four
margins and the ten group rows even when you specify just one example.
Use the same program without `--four-versions` to review the narrower
31-input experiment with additional edits and deletions.

Each row starts from a separate question. Follow the links before
rerunning a compiler. All the reductions listed here also run during
the standard offline check.

| Question | Inputs and measurement recipe | Offline program in `src/` |
|---|---|---|
| Does the reader get the right answer on later rollups? | [Full later day](context/DEPLOYMENT.md) and [fixed later interval](context/FORWARD.md) | [field_check](src/field_check.py) and [forward_reader](src/forward_reader.py) |
| Would another PR have reproduced the same alert? | [All members of nine small rollups](replication/small/README.md) | [small_panels](src/small_panels.py) |
| Which instructions account for a similar change in cost? | [File sizes, disassembly and traces](replication/blob/README.md) | [blob_results](src/blob_results.py), [merge_blob](src/merge_blob.py), [loop_cost](src/loop_cost.py), [fragment_cost](src/fragment_cost.py) and [position_cost](src/position_cost.py) |
| Can we transport a diagnosis between builds? | [CI and local builds for three rollups](replication/bridge/README.md) | [bridge_results](src/bridge_results.py) for each rollup, then [bridge_pool](src/bridge_pool.py) |
| Does choosing the protected inputs affect the answer? | [All subsets](powerset/README.md) and [controls](controls/README.md) | [protection](src/protection.py), [decision_audit](src/decision_audit.py) and [interior_check](src/interior_check.py) |
| Can we keep the missing documentation? | [Reexport chains](repair/reexports/README.md) | [reexport_results](src/reexport_results.py) with `KSR_ROLLUP=162859` |
| Could the same source edit move two similar workloads in opposite directions? | [Name resolver, loaded objects and runtime controls](repair/reexports/README.md#where-did-the-opposite-shifts-come-from) | [reexport_trace](src/reexport_trace.py), [reexport_objects](src/reexport_objects.py) and [allocator_sensitivity](src/allocator_sensitivity.py) |
| Does a shared symbol scan reduce cost? | [Replacement](repair/fusion/README.md), [direct patch check](repair/fusion/COMBINED.md) and [varying the input](repair/scaling/README.md) | [fusion_workloads](src/fusion_workloads.py) and [scaling_results](src/scaling_results.py) |
| Does it change elapsed time? | [Uninstrumented blocks](repair/native/README.md) | [native_results](src/native_results.py) once without flags and again with `--followup`, then [install_results](src/install_results.py) |
| Where else could the work be saved? | [Exchanging tools and libraries](repair/components/README.md), [indexed visits](repair/indexed/README.md), [field reads](repair/sites/README.md), [varying the number of readers](repair/sites/width/README.md) and [returning to the first rollup](repair/sites/early/README.md) | [component_results](src/component_results.py), [indexed_results](src/indexed_results.py), [site_results](src/site_results.py), [reader_effects](src/reader_effects.py) and [early_sites](src/early_sites.py) |

The [Firefox portability screen](literature/README.md#can-another-alert-archive-answer-the-same-question)
uses [recoded rows](literature/moz-edges.csv.gz) from the Mozilla dataset
and has a separate [standard-library check](literature/portability.py).
Run `python -I -S literature/portability.py` for the four summaries.
The same check runs during offline reproduction.

For measurements with cells defined by an original service key, use
the rollup number and that key together. For an edit, add its version
label and output mode. For a generated input use its full specification.
For the loop study the operation and the ordered pair of input sizes
also matter. Do not join data on a benchmark name or a bare letter.

The manuscript cites table values through short labels.
[Look up a number](number-index.html) to find its CSV file, filters,
column, unit conversion and display precision. To compare with a new
run, retain the original result files and use the output options in
the individual instructions. A new binary may give different
measurements even if all analysis tables regenerate from the archive.

## Recollecting mutable public records

Use a **separate, disposable checkout**. The next commands access third
parties and write new data. Use a private cache outside the repository
and a read-only GitHub token in `GH_TOKEN` or `GITHUB_TOKEN` for the GraphQL
lookups. No token is needed for any published analysis. Network execution
requires the packages above, substantial time and applicable API quotas.
Do not commit a cache, response bodies containing participant names or a
token. Respect service limits. The scripts resume on cache hits. If a
service returns different data, treat this as a new snapshot.

```sh
cache=$(mktemp -d)
python src/github_events.py "$cache"
python src/rosters.py "$cache"
python src/perf.py "$cache"
python src/verify_commits.py "$cache"
python src/panel.py "$cache"
python src/perf.py "$cache" --members
python src/followups.py "$cache"
python src/release.py "$cache"
python src/score.py
python src/try_fetch.py "$cache"
(cd tries && sha256sum *.csv >SHA256SUMS)
python src/trace_fetch.py "$cache"
python src/trace_release.py "$cache"
python src/cycles_fetch.py "$cache"
python src/cycles_fetch.py "$cache" --export
python src/dispositions.py "$cache"
python src/weekly.py "$cache"
```

After the [separate week](later/README.md), run the audit of public report
times with its own directory and the two private caches in order.

```sh
audit_cache=$(mktemp -d)
python src/clock_fetch.py "$cache" "$later_cache" "$audit_cache"
python src/chronology.py
review=$(mktemp -d)
python src/display_extract.py "$cache" "$later_cache" "$review"
python src/request_lists.py --input "$review" --extract "$cache" "$later_cache"
python src/request_lists.py --input "$review" --output "$review/results"
```

The display extraction uses rollup and member discussions saved during
the two collections. Keep the fresh outputs separate from the archived
ones and inspect any differences before using them.

The live comparison endpoint may recompute significance or drop a
revision. Comment creation has a cutoff, but edits can change. A numeric
snapshot can therefore be more reproducible than a new download. The
[101-revision audit](context/notice_audit.csv) already includes the service
diagnostics and positive controls and does not need to be repeatedly
requested. Verify its selection with `python src/notice_sample.py`.
For context annotations, follow the line references in
[attention.csv](context/attention.csv) to the fixed public reports.

## Repeating compiler measurements

For a single-key check with prebuilt compilers, start with the
[portable comparison](replication/HOST.md). The default offline invocation
`python3 -I -S replication/check_host.py` needs only Python 3.11 or newer.

These are optional, compute-intensive experiments. Use a separate Linux
x86-64 environment without credentials, a fresh working directory for each
study, GNU tar, patch, git, zstd, xz, dpkg-deb, a C/C++ toolchain, make,
pkg-config, GNU binutils and Python. Rust bootstrap and Cargo download
locked dependencies and run build scripts. Our host was a KVM guest
reporting an AMD EPYC 9V74 processor, with a quota equivalent to four CPUs
and 16 GiB RAM. Select available logical CPUs using `os.sched_getaffinity(0)`.
Allow for many hours, many gigabytes of downloads and extra room for
temporary builds. Individual CI artifacts may expire. The repository
contains manifests and observations, not redistributed compiler binaries.

[Case](case/README.md), [ABI](abi/README.md), [input contrasts](mechanism/README.md),
[CI repetitions](replication/README.md), [large rollup](factorial/README.md),
[forward edits](repair/README.md), [single removals](repair/removals/README.md)
and [complete small rollups](powerset/README.md) have separate instructions.
Keep new observations outside the released folders. Preserve failure logs,
exact source/tool digests and the distinction between fresh instrumentation
and the archived service measurements.
