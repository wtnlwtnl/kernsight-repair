# Beyond the first match in performance regression triage

**Evidence from common-parent builds of the Rust compiler**

[Article](manuscript/article.pdf) · [Supplement](manuscript/supplement.pdf) · [Combined PDF](manuscript/main.pdf) · [Interactive edition](read.html) · [LaTeX](manuscript/editable.zip) ·
[Reproduction and data dictionary](REPRODUCE.md) · [中文说明](README.md)

When several code changes land together, even the change that reproduces
the most performance alerts may miss some that another change reproduces.
A *match* means an alert on the same configuration and in the same direction,
when one PR is added to the batch's parent. It need not be a defect. This
repository separates three decisions. Does one member cover all the matches?
Which configurations are still unaccounted for? What happens if someone
actually changes the code?

Download the [review ZIP](https://raw.githubusercontent.com/wtnlwtnl/kernsight-repair/research/rust-rollups/rollups/review.zip) and open
`index.html` in the extracted directory. See the [quick
check](REPRODUCE.md#checking-a-downloaded-review-copy) for file integrity.
The ZIP contains the contents of the `rollups/` study directory and excludes the earlier projects.
[Follow one alert](trace.html#en-195) to see the recorded history, the 24
single-PR comparisons, the actual revert and the results of testing
code changes. Of 158 tasks, 58 have local measurements. Change the
tolerance and check how often lower cost and behavior agree for that
task. The other 100 tasks have no local patch verdict.

## Two examples to try offline

Open the HTML files in a browser after downloading. The data are embedded.
No login, server, JavaScript package manager or upload is required.

1. In [the panel explorer](explorer.html) compare Rust
   [#166265](https://github.com/rust-lang/rust/pull/166265) and
   [#165760](https://github.com/rust-lang/rust/pull/165760). Under the
   original service rule, all four members of the former match the very
   same three alerts. The latter has 158 alerts, of which the best member
   matches 81. The remaining members add 54 to their union. The other 23
   have no individual match. Vary the minimum rise to see which persist.
2. In [the decision tool](interventions.html) choose #165760, all five
   cost checks, correct symbol spelling, removals only, median counts and
   a 0.2% tolerance. When producing object files, keeping A and removing
   B, C and D passes. Producing executables changes this decision. Try
   allowing the upstream replacement, then requiring all four behaviors.

The [detail reader](attention.html) shows how many inspection steps
different questions require. These are counts of opened comparisons
assuming entry summaries can already be read. They do not measure
builds saved or staff time. In [the subset replay](targets.html),
keep two details open in #164285 and switch from five positions to 20.
Key 397 changes the verdict without another read.

For a command-line example, use Python 3.11+
in the same directory as this document.

```sh
python -I -S triage.py triage-example.json --witnesses
python -I -S triage.py triage-example.json --trust one-row
python -I -S src/independent.py
```

With two comparisons open in #165760, the possible additional coverage is
31–58 configurations. Allowing one summary to undercount widens that to
0–77. The first command constructs examples attaining both endpoints.
The second requests another detail. See [the input contract](TRIAGE.md)
to use another set of comparisons. The last command independently recounts
the archival results from [the released records](archive/), including the
73 complete panels and 31 positive gains. It is a second implementation
in this artifact, without an external replication claim.

## Questions to check during review

| Question | Contrast | Evidence |
|---|---|---|
| How much could the best first choice miss? | Count each merge once, then pool the individual configurations to see the difference. | [Population](results/cohort.csv) · [Estimates](estimates/panels.csv) · [Missing observations](estimates/ranges.csv) |
| Does the signal survive a change of measurement? | Compare alternative cutoffs, references, change points, architectures and CPU cycle flags. | [Sensitivity](estimates/sensitivity.csv) · [Histories](SEGMENTATION.md) · [Counters](results/counter_summary.csv) |
| Does an additional match recur? | Recompile a selected input in each of the 31 positive rollups. On 30 of those, also try an unflagged change. | [Selection and results](replication/README.md) · [Matched controls](replication/results/paired_summary.csv) · [Repeated process check](replication/PLACEBO.md) |
| Is more inspection necessary? | Replay pre-test and post-test information separately. Compare to hindsight and random order, then relax trust in the summaries. | [Review builds](results/prior_summary.csv) · [Decisions](results/gain_summary.csv) · [Orders](context/ORDER.md) · [Errors](context/ERRORS.md) |
| Will the answer survive another target list? | Revisit the same comparisons with five and twenty measurements after the boundary. Check the minimum for all possible target subsets. | [Decision and proof](context/REUSE.md) · [Paired check](results/horizon_reuse.csv) · [Inspection sets](results/reuse_audit.csv) |
| Does a diagnosis predict what a reversal changes? | Follow the same input across the actual batch, individual builds and a later action. | [Reversals](results/action_groups.csv) · [Service keys](results/actions.csv) · [Windows symbols](abi/README.md) |
| Which edits would qualify? | Vary source and behavior independently, compare measured and predicted choices, then test new code. | [Source builds](factorial/README.md) · [Scoring](DECISIONS.md) · [Edits](repair/README.md) |
| Do the edits work on the original inputs? | Look at costs above the parent, savings against the preceding version and variation within benchmark. | [Selection](repair/transfer/PLAN.md) · [Outcomes](repair/transfer/README.md) · [Independent arithmetic](src/workload_audit.py) |

Use [the numerical index](number-index.html) to find the generating CSV row
for a linked manuscript value. [The figure guide](figures.html#en-1) pairs each vector
plot with a short reading note, a limitation and the files used to produce it.
[The index](figure-index.csv) identifies input hashes, PDF files and the
corresponding function in [figures.py](src/figures.py).
The [design history](STUDY_RECORD.md) links to the original versions of
90 notes and distinguishes initial choices from later analyses.
The [collection plan](PROTOCOL.md), [scoring plan](DESIGN.md),
[extensions](EXTENSIONS.md) and [measurement log](MEASUREMENT.md) record
the sequence of decisions, pilots and interruptions. The
[literature audit](literature/README.md) separates search hits from sources
cited in the paper. The [following week](later/README.md) stays outside
the original sample. The [portability check](literature/README.md#can-another-alert-archive-answer-the-same-question)
uses a versioned Firefox alerts table to test data requirements. The
derived reference and series identifiers are released with
[attribution and license](literature/README.md#result-and-replication).

## Scope

The [repository overview](overview.svg) reproduces Fig. 1. Its bytes are checked against the first plot embedded in the figure guide.

The article studies one compiler workflow. Its denominators are merges,
configurations, PR–configuration pairs or source versions, depending on
the question. Changing the denominator changes the interpretation. A
selection of three fresh process runs per case says little about a tail
probability. A test of a diagnostic message cannot establish the overall
correctness of a compiler. Experimental edits are for research and have
not been submitted upstream.

This directory is self-contained for offline analysis. Older experiments
elsewhere in the Git repository describe a different study. The archived
observations do not require a Rust compiler to analyze. Collecting new
observations needs additional tools, upstream assets and substantial
compute time. The [reproduction guide](REPRODUCE.md) separates these paths.
