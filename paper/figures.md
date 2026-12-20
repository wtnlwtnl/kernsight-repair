# Data behind the nine figures and two tables

Unpack the archive. Open `index.html` for a Chinese reading guide and
interactive versions of Figures 4b and 9. All graphics and data are local.
The same files can be read directly in `charts/`. Use SVG to zoom,
PDF for typesetting, CSV for analysis, and the two TeX row files for
the tables. Filenames starting with f or t match the number of the
figure or table. The plot PDFs and both row files matched the exact
inputs of the editable manuscript when this archive was built.

## Rebuild

Use CPython 3.12 in an empty environment. Install the three direct
dependencies in `requirements.txt` and their transitive dependencies.
The rendering step needs neither TeX nor the rest of the project.
The last two commands expect a new directory and a POSIX shell.

~~~sh
python -m pip install -r requirements.txt
python -I paper/redraw.py rebuilt
diff -r charts rebuilt
~~~

On Ubuntu or Debian, `sha256sum -c SHA256SUMS` verifies the distributed
files. Other PDF writers, fonts or dependency builds can change
serialized graphic bytes. Compare CSVs first. Each figure saves its
coordinates from the same values used to draw the marks. On the
tested build a second isolated rendering also reproduced every SVG.
The numerical checks include the complete radius curves, the
first-alarm partitions, the ordering of intervals and the counts
shared between Figure 4 and Table I.

## How to read the data

All sheets are UTF-8. A blank field is inapplicable or unevaluated.
Zero is an observed count. Booleans use 1 and 0. A, B and C denote
the three stages in each illustrated release. A stage has its own
deadline exactly when it belongs to the protected set. The job
always has a deadline and a strict relative saving requirement.
A hit needs valid output and compliance. A miss needs valid output
and a timing failure. A failed output supports neither claim.

| Display | Unit of one row | Inputs and reading convention |
|---|---|---|
| 1 | Held-out request × version | From discovery case 4 in `results/mixed`. Times in milliseconds. The two hit columns check job only and all deadlines respectively. Intervals are linear 25th and 75th percentiles. |
| 2a | Monitored request × stage | Same release. Times in nanoseconds. Requests are numbered from 1. The first 16 calibrate the reference. |
| 2b, 2c | Pilot action × target, then one protected set | Same trace and the stored confirmation certificate in `examples/deadlines`. Blank singleton miss fields mean the action has no nonempty proper subset. |
| 3a, 3b | Protected set, then test × sample | Case 147. ∅ means no stage limit. The five conditions cover all eight choices. Radius in percentage points. |
| 4a | Repetition × starting target | Summaries under `results/ranges`. Reversed means a smaller change suffices or the original is insufficient, depending on direction. |
| 4b | Repetition × policy × level | Per-release decisions under `results/ranges` and `results/deadlines`. Level 0 checks only the starting target. Level 1 covers all protected sets. At level 501 the radius is 5 percentage points. Each column counts both issued and supported decisions. |
| 5 | Repetition × detector | Summaries under `results/alarm-rules` and `results/bipec`. The five outcome counts are disjoint. Add complete to anchor_only for all supported initial decisions. |
| 6a, 6b–c | Pattern of support, then database × visit size | `results/context`, `results/grouping` and `results/schedule`. The ratios compare within-period medians to a dedicated run and take the median across actions. Disagreements are counts. |
| 7 | Contrast × confidence level | Finite assignment intervals under `results/assignment`. Differences and limits are in percentage points. The five 99% intervals give at least 95% simultaneous coverage. |
| 8 | Suite × block × variant | Launch measurements under `results/index` and `results/full-setup`. Time in seconds. Chainer hits additionally enforce the two stage deadlines. No Chainer test bodies ran. |
| 9a | Request | Constructed pair of observed and opposite endpoints in basis points. −1 indicates no supported level. One fixed sequence of thirteen fair draws is illustrated. |
| 9b | Radius | On that path, at least 11 visible hits pass, while truth requires more than 13 hits combining both orientations. |
| 9c | Number of higher faces | Possible draws and error counts in a mathematical construction. The fixed-point column is an upper bound, the adaptive column is attained. These are not measured failures. |
| I | Series × policy | All trials enter the denominator. A complete rule answers all choices. Rule_5pp also covers a numerical neighborhood. |
| II | Method × target × repetition | One prespecified target. Each cell summarizes 336 mixed releases. |

Discovery, Repeat and One call reuse the same eight underlying
routines. They are separate measurements. The 19,228 rows across
the 18 CSVs include derived points on nested curves. They are not
independent observations. This archive redraws the manuscript from
mixed levels of evidence including recorded trials, per-case decisions
and summary counts. For independent reconstruction from raw trial
records use the separate recount archive. Full timing reproduction
uses the experiment protocols in the complete research project.
