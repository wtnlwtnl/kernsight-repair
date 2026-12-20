# Recount the main rollback experiment

This package contains six files for the main comparison, a
separate extract for the two-deadline cases and two independent
Python readers. It includes an interactive example. It does not run upstream software, load a model or use a network.
All calculations use the recorded outcomes on this machine.

## Start

Unzip the package. Run from the folder containing this file with Python
3.10 or newer. No installation or virtual environment is needed.

~~~sh
python -I -S scripts/recount.py
python -I -S scripts/recount.py --csv cases.csv
~~~

On Windows, `py -3` can replace `python`. The first flag isolates
imports and the second disables site packages. The second command
creates a new file. Choose a fresh name to run it again.
Open `deadlines.html` locally to inspect three worked examples
in English or Chinese. It uses embedded data. Switch between protecting
the whole job and individual stages, then compare the decision and
assessment counts.

## Check why a single deadline can be insufficient

~~~sh
python -I -S scripts/crossing_check.py --csv tickets.csv
~~~

This second check starts from the **24 selected cases** of
Supplement S75. It does not estimate their prevalence. Cases
overlap the first check and include additional image settings.
The data include 312 confirmation and 1,520 assessment tickets
in results/balance/crossings.jsonl.gz. Each ticket has four
timing vectors for three stages, their relative execution order
and validity checks. The release records specify the selected
map, nominal stage limits and output guards.

At each of the eight stage subsets the reader finds the largest
permitted numerical variation with exact integer and rational
arithmetic. It compares each stored endpoint and computes how much
of the interval still holds later. It tries every constant or
single-stage switch that keeps the all-deadline nominee. Each
case necessarily loses two of the eight choices. This says
nothing about a different pilot nominee.

CSV timing columns I, A, B and W are totals in nanoseconds for
the installed version, the two single edits ordered by the
stages that need them, and both together. The reference is the
sum of pre-release medians. The algebraic residual is
A + B − I − W and imbalance is the absolute difference between
A and B. The last three fields give signed slack in basis points
for both job hits, the four single-edit conditions and then all
five conditions together including the pair. Negative values
indicate failure at nominal. A single ticket is never a decision.
Ticket identifiers are integers. Import them as text in a
spreadsheet to avoid losing digits.

## Read the numbers

All columns count trials. Each fraction is the number supported by
later assessment divided by the number of complete rules reported.
An unsupported rule may lack evidence. This is not a known false repair.

|Cohort|All|Early|Silent|Timely|Nominated|Fixed|One switch|Rule|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|Discovery|336|44|14|278|238|115/116|156/159|156/159|
|Repeat (original counts)|336|33|11|292|265|129/130|169/173|179/183|
|One call|336|39|11|286|241|104/106|152/155|152/155|
|Physical images|120|15|0|105|65|35/38|48/52|53/58|

The three routine rows use deliberately mixed historical changes.
They share eight routines. The image row uses native operations
on new photos and randomized measurement periods. Even two identical
proposals can have different votes in different periods. The effects
of rule choice and measurement noise cannot be separated by counting
all discordances as different instructions.

## Evidence and computation

* The raw inputs are `results/mixed/mixed.jsonl.gz`,
  `results/replication/replication.jsonl.gz` and
  `results/physical/physical.jsonl.gz`. The routine files store
  elapsed times by action index, with a separate execution order.
  Physical logs store times and pixel differences in execution order.
  Durations are integer nanoseconds. The files also contain controls
  and additional comparisons outside this recount.
* For each trial, use 16 measurements to set per-call medians.
  Account for call counts and test the first run of two consecutive
  threshold crossings on the same channel. Compute the rank at
  this arrival. On three new inputs nominate a singleton or pair
  satisfying the job and all stage limits. For each of the eight
  goals test the proper subactions using direct inequalities.
  Keep the largest eligible simplifications and resolve overlapping
  choices by the ranking. Compute a fixed action and a rule switching
  on just one stage from the same pilots.
* Require over 20% savings and no more than 1.5 times the baseline
  time for the job and each protected stage. Require 18/26 hits on a
  single edit or 10/13 hits on a pair with 10/13 valid misses on
  **each** part. These are marginal vote requirements. The hits and
  misses need not be on the same inputs. Reject a proposed output
  with an observed mismatch. Check early termination by allowing
  every unmeasured vote to be favorable and verifying the decision
  is unchanged. Recheck the complete map on disjoint assessments
  requiring 11/20 or 101/200 votes per condition.
* The checker reconstructs decisions without importing the research
  package. It compares choices and verdicts trial by trial with
  `results/policies/*.json.gz` for the routine jobs and the recorded
  report and assessment fields in each physical row. It fails on a
  disagreement, including when aggregate counts cancel.
* The optional CSV contains 1,128 rows. The cohort and index identify
  a trial. Alarm arrivals start at zero. In columns such as
  `boundary_goal_5`, the goal suffix uses the bits 1, 2 and 4 for
  the three local deadlines. A zero suffix means job only. The cell
  uses the same bits for edits. A zero cell means no proposal. A
  proposal can still be rejected. Use the corresponding `_reported`
  and `_supported` flags. The rule is called `boundary` in code.

The recount checks the nominal complete-map comparison only. It does
not repeat timings, test arbitrary source-code equivalence, verify a
continuum of radii, or establish statistical independence of the trials.
`SHA256SUMS` lists the exact files used in this package.

## 中文速读

本包可离线使用。解压后进入本目录，运行上面的第一条命令即可重算主要结果。
第二条命令会导出 1,128 行逐案例记录。打开 `deadlines.html` 可以切换中文，
查看只约束总耗时和同时保护若干阶段时，修复建议和票数分别怎样变化。

表中分数表示后来得到独立评估支持的完整方案数除以发出的完整方案数。
例如首行的 156/159，来自全部 336 个试验，其中 44 个过早报警，14 个没有
报警，278 个在变更后报警，238 个提出候选，159 个通过确认，156 个得到
独立评估支持。三个常规组复用了同一批程序变更，不能相加当成不同项目。
图像组的不同方法在随机安排的时段内分别计时，同一方案也可能得到不同结论。
脚本核对存档，不会下载或执行历史项目。
