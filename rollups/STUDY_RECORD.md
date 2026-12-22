# What did we know when we chose each analysis?

Use the timestamp and the **first snapshot** column to read what the
study recorded at that point. The last column opens the current version,
which can incorporate results, amendments or reproduction notes. The
table covers 90 design and analysis notes in the Rust study. It omits
general guides, outcomes documented only in results tables, the source
code and the historical project at the repository root.

Dates come from Git commit metadata, converted to UTC in December 2026.
They record changes to files. They do not authenticate publication time
or establish when anyone saw a particular measurement. Experiments and
retrievals overlapped. These records provide a design history, with no
independent registration.

## Interpret the sequence

* **Primary question.** The [initial protocol](PROTOCOL.md) records
  prior exposure to the service, the title index and examples, including
  #166230. It fixes the window and asks what additional evidence remains
  beyond an ideal first choice. The first merge record in
  [events.csv](archive/events.csv) has retrieval time 21 December
  09:45:04 UTC. The earliest fetch recorded in
  [comparisons.csv](archive/comparisons.csv) is 09:48:20. The
  [scoring rules](DESIGN.md) came at 09:53:24. At that stage the roster,
  size distribution and report availability were known and downloads
  were under way. The primary quantity is the frequency of a positive
  gain among fully measured flagged rollups.
* **Early results.** By the [extensions](EXTENSIONS.md) we had seen
  nine positive gains in a partial calculation on 23 complete events.
  All later reference, counter, change point, ranking, summary and
  intervention exercises should be read as exploratory. Tests on known
  examples can challenge an explanation. They cannot turn a selected
  example into a random replication.
* **Measuring again.** The [31 selected tasks](replication/PLAN.md)
  came from positive events. After early runs we added two version
  settings from the service wrapper. Both sets of counts are available.
  After seeing eight successes on the first ten completed original
  settings we planned the [unflagged member](replication/COMPARATOR.md)
  pass. The [fixed-key comparison](replication/ALIGNMENT.md) joins
  existing observations. It adds no independent trial. The
  [component exchange](replication/tests_only/CROSS.md) follows the
  complete tests-only results. We added the executable section sizes
  after discovering the first compiler incompatibility and inspecting
  both drivers in #163661. The [inexpensive full panels](replication/small/PLAN.md)
  come later. Selection uses the number of PRs, whole-merge flags
  and parent measurements. We had seen the service data and two
  candidate budgets before fixing the list. The fresh local panels
  cannot determine unobserved outcomes on the service.
* **Time checks.** [The following week](later/PLAN.md) is a historical
  comparison. The [21 December run](context/DEPLOYMENT.md) uses a fresh
  retrieval on a day already in progress when we recorded the rule.
  Only the [22 December check](context/FORWARD.md) fixes a future merge
  interval. These results have separate denominators. None provides
  evidence that a team used the procedure to make a decision.
  Our later [reading budget](context/BUDGET.md) is a separate
  deterministic guarantee using valid summaries. It leaves the
  preselected live procedure untouched.
* **Source experiments.** Cases and probes were informed by earlier
  matches, upstream discussions and in some cases rejected edits.
  The [workload evaluation](repair/transfer/PLAN.md) fixes the cost
  restriction and within-group sampling. Later development made use
  of the same benchmark names. Read [the changes](repair/liveness/PLAN.md)
  and [the removals](repair/removals/PLAN.md) alongside the measured
  outcomes. The [native timing plan](repair/native/PLAN.md) distinguishes
  an instruction-count win from faster execution of the compiler.
  [Resumption notes](MEASUREMENT.md) describe interrupted measurements.

* **What counts as new evidence?** The [summary stability replay](context/PLATEAU.md)
  is an analysis of the same archived tables after their outcomes
  were known. The [scan history](repair/indexed/CONTEXT.md) starts from
  a later Rust optimization that was already public. The
  [source composition](repair/fusion/COMBINED.md) verifies the measured
  code. None of these creates another independent merge.
* **Implementation checks.** [The shared traversal](repair/fusion/PLAN.md)
  was developed on diagnostic commands. The [command audit](repair/fusion/WORKLOADS.md)
  separates list equality from instructions on actual workloads.
  [The timing follow-up](repair/native/FOLLOWUP.md) targets a different
  outcome. [The scaling experiment](repair/scaling/PLAN.md) uses
  another revision of the same compiler. The [combined packaging
  study](repair/components/PLAN.md) records the preflight requirement.
  See its [outcome](repair/components/README.md) for the decision to report
  only supported combinations. [Reexport edits](repair/reexports/PLAN.md)
  follow the measured subset results and reuse the same workloads.
* **Field reads and marginal decisions.** The [field-read plan](repair/sites/PLAN.md)
  commits to retesting the six remaining full builds and the earlier
  set of 58 regardless of the later result. The [generated pairs](repair/sites/WIDTH.md)
  vary the number of distinct readers at a fixed number of reads.
  On returning to #165760 the file check detected a changed documentation
  tool. We added the [compiler and documentation breakdown](https://github.com/wtnlwtnl/kernsight-repair/blob/9d146c8b41d7675116680360a23982c9fc368c9e/rollups/repair/sites/early/README.md)
  while profiling. The [follow-up choice](https://github.com/wtnlwtnl/kernsight-repair/blob/7b7a1c6427772cc08020ffb37a78a5ce4fd1307a/rollups/repair/sites/early/README.md)
  was made after seeing all 58 outcomes and before the later triplicates.
  Only the changed and ambiguous outcomes are in that follow-up. It
  cannot estimate the instability rate across the panel.

## How to audit an entry

Run `python -I -S src/check_study_record.py` from `rollups/` to check
the local paths, links and ordering. With the complete branch history,
add `--history` to check the first commit, UTC time and original title
of every listed note against Git. A note may summarize an outcome in
its first version. The table includes such notes to document the sequence.

In a Git checkout containing this branch's history, from the repository
root, for example

```sh
git log --reverse --diff-filter=A --format="%H %cI" -- rollups/replication/PLAN.md
git log --reverse --patch -- rollups/replication/PLAN.md
```

For a data-only review, the initial snapshots below link to the existing
public repository and need a connection. The current notes, inputs and
results are included in the downloadable study.

| Dec UTC | First snapshot | Subject | Current study file |
|---|---|---|---|
| 21 09:43:41 | [`b2553f4f`](https://github.com/wtnlwtnl/kernsight-repair/blob/b2553f4f50fe577556987f9b1eaf4c1a90893d1a/rollups/PROTOCOL.md) | Rust rollups. initial analysis plan | [PROTOCOL.md](PROTOCOL.md) |
| 21 09:53:24 | [`d88720bc`](https://github.com/wtnlwtnl/kernsight-repair/blob/d88720bc683ebbca20e5c34ddc6a758d972e702e/rollups/DESIGN.md) | Implementation choices before scoring the cohort | [DESIGN.md](DESIGN.md) |
| 21 09:59:26 | [`3610a976`](https://github.com/wtnlwtnl/kernsight-repair/blob/3610a976ee97afc7cdda32f0254e85fa5d7a1659/rollups/case/PLAN.md) | A linked case, separate from the cohort | [case/PLAN.md](case/PLAN.md) |
| 21 10:14:30 | [`f922ba35`](https://github.com/wtnlwtnl/kernsight-repair/blob/f922ba35413bfa0394c9932c7990031bf647fd81/rollups/EXTENSIONS.md) | Additional analyses and when they were chosen | [EXTENSIONS.md](EXTENSIONS.md) |
| 21 10:18:10 | [`eb4d2f9c`](https://github.com/wtnlwtnl/kernsight-repair/blob/eb4d2f9cb6803115b5f1c48ecb8a16100f94e914/rollups/HISTORY.md) | Temporal diagnostic | [HISTORY.md](HISTORY.md) |
| 21 10:22:48 | [`7891e79d`](https://github.com/wtnlwtnl/kernsight-repair/blob/7891e79d4cc851494899c103454cc1773ac86725/rollups/mechanism/PLAN.md) | Independent workload exercise on 24 members | [mechanism/PLAN.md](mechanism/PLAN.md) |
| 21 10:30:14 | [`94e328a5`](https://github.com/wtnlwtnl/kernsight-repair/blob/94e328a59777cf6f4b743c8495a407a93b32b7ee/rollups/abi/PLAN.md) | The reversion and replacement of one member in #165760 | [abi/PLAN.md](abi/PLAN.md) |
| 21 10:47:47 | [`858d5011`](https://github.com/wtnlwtnl/kernsight-repair/blob/858d5011896d116439d088534075df9779a00736/rollups/PROJECTIONS.md) | Diagnostic for additive rollback projections | [PROJECTIONS.md](PROJECTIONS.md) |
| 21 11:02:00 | [`b04e12d9`](https://github.com/wtnlwtnl/kernsight-repair/blob/b04e12d94c32dbfc43eaaaf56740010f083971a4/rollups/factorial/PLAN.md) | An executable subset test within Rust #165760 | [factorial/PLAN.md](factorial/PLAN.md) |
| 21 11:13:22 | [`7540edf9`](https://github.com/wtnlwtnl/kernsight-repair/blob/7540edf998be407e0b5e372d72a309d6a898d3ba/rollups/context/ANALYSIS.md) | Do later reports mention the members a scan could skip? | [context/ANALYSIS.md](context/ANALYSIS.md) |
| 21 11:19:16 | [`6fcd7ddf`](https://github.com/wtnlwtnl/kernsight-repair/blob/6fcd7ddf63f62705ca12a4997b2c271b6fd5b50e/rollups/replication/PLAN.md) | Transport test on new runs for the positive events | [replication/PLAN.md](replication/PLAN.md) |
| 21 11:28:04 | [`e84fca49`](https://github.com/wtnlwtnl/kernsight-repair/blob/e84fca492e53d440d810cff6647858ab44dd1c8c/rollups/factorial/LINK.md) | Separate output-mode comparison | [factorial/LINK.md](factorial/LINK.md) |
| 21 11:47:12 | [`14afd922`](https://github.com/wtnlwtnl/kernsight-repair/blob/14afd92287a22e96d93b6daeb8a0cffa5db339e8/rollups/CONCORDANCE.md) | Agreement on the same comparison | [CONCORDANCE.md](CONCORDANCE.md) |
| 21 11:49:37 | [`fb1c7ef0`](https://github.com/wtnlwtnl/kernsight-repair/blob/fb1c7ef02627198a0222bb2fa9d198bdb6489271/rollups/replication/DETERMINISM.md) | Repeating the compiler version controls | [replication/DETERMINISM.md](replication/DETERMINISM.md) |
| 21 11:51:54 | [`75a431f3`](https://github.com/wtnlwtnl/kernsight-repair/blob/75a431f32d87e67210eee963885ef86d8d41b86e/rollups/CONTINUATION.md) | Is a continuation order useful at the same allowance? | [CONTINUATION.md](CONTINUATION.md) |
| 21 11:57:37 | [`f4c5ce13`](https://github.com/wtnlwtnl/kernsight-repair/blob/f4c5ce13f63d0993b7d3226306b3bcc6098c2296/rollups/powerset/PLAN.md) | All source subsets in a second, smaller rollup | [powerset/PLAN.md](powerset/PLAN.md) |
| 21 12:13:15 | [`1768a120`](https://github.com/wtnlwtnl/kernsight-repair/blob/1768a120ef7b6a36001f5d0fbb9045813b6f5856/rollups/DECISIONS.md) | Scoring the source experiments | [DECISIONS.md](DECISIONS.md) |
| 21 12:24:36 | [`0a423e0a`](https://github.com/wtnlwtnl/kernsight-repair/blob/0a423e0a5a8a5289dab345f3b193f05c968515cb/rollups/context/UNANNOUNCED.md) | An audit of missing comparisons | [context/UNANNOUNCED.md](context/UNANNOUNCED.md) |
| 21 12:30:43 | [`447ec846`](https://github.com/wtnlwtnl/kernsight-repair/blob/447ec846ef4f8a2e49efd26fde0338150d4f1d2c/rollups/REMAINDERS.md) | Does an additive projection contradict an observed build? | [REMAINDERS.md](REMAINDERS.md) |
| 21 12:34:09 | [`288a445f`](https://github.com/wtnlwtnl/kernsight-repair/blob/288a445ffa2bbb2acd94bea6fe177e5827ca0f6f/rollups/controls/PLAN.md) | All four-PR panels with four compiler changes | [controls/PLAN.md](controls/PLAN.md) |
| 21 12:43:24 | [`f2dad3a9`](https://github.com/wtnlwtnl/kernsight-repair/blob/f2dad3a9c8c4c6bc0cd785a3416652a833f807e4/rollups/controls/ENVELOPE.md) | When can we trust agreement between two projections? | [controls/ENVELOPE.md](controls/ENVELOPE.md) |
| 21 12:50:13 | [`bb99d400`](https://github.com/wtnlwtnl/kernsight-repair/blob/bb99d4003dd4230a3513d8a5d580af944c2a1771/rollups/BALANCE.md) | Balancing the opportunity to see a second match | [BALANCE.md](BALANCE.md) |
| 21 12:53:08 | [`fbc4ebc7`](https://github.com/wtnlwtnl/kernsight-repair/blob/fbc4ebc7d3fc7b88d672a1bcab5f5afa4e9f3cb5/rollups/controls/BISECT.md) | Bisection with an observed outcome for every prefix | [controls/BISECT.md](controls/BISECT.md) |
| 21 13:31:42 | [`a05506bf`](https://github.com/wtnlwtnl/kernsight-repair/blob/a05506bf50305b7cb721d691b57e2fb67801cc44/rollups/replication/COMPARATOR.md) | Does an unflagged change also pass the local check? | [replication/COMPARATOR.md](replication/COMPARATOR.md) |
| 21 13:40:39 | [`7d2408a2`](https://github.com/wtnlwtnl/kernsight-repair/blob/7d2408a2c15eeb53ca4026957ad2b6215fe556ab/rollups/repair/PLAN.md) | A small forward edit for path spans in Rust #165760 | [repair/PLAN.md](repair/PLAN.md) |
| 21 13:48:48 | [`b5da1d2b`](https://github.com/wtnlwtnl/kernsight-repair/blob/b5da1d2b5c48431534beba94c41bcfdbb8be566a/rollups/tries/PLAN.md) | Before the rollup, on another parent | [tries/PLAN.md](tries/PLAN.md) |
| 21 13:51:23 | [`f2456a20`](https://github.com/wtnlwtnl/kernsight-repair/blob/f2456a202a898a08be3fb0f2c49d2db27c5308eb/rollups/tries/REPLAY.md) | Can earlier review builds guide the next probe? | [tries/REPLAY.md](tries/REPLAY.md) |
| 21 13:54:21 | [`0e8e132f`](https://github.com/wtnlwtnl/kernsight-repair/blob/0e8e132fdd67fcfce9375757caf0aed3cc2ae285/rollups/tries/BOUNDS.md) | How robust is promoting reviewed PRs? | [tries/BOUNDS.md](tries/BOUNDS.md) |
| 21 14:07:03 | [`397351be`](https://github.com/wtnlwtnl/kernsight-repair/blob/397351bed5577a5ac879c8cf011f3e0656db9d61/rollups/later/PLAN.md) | One additional week with a fixed rule | [later/PLAN.md](later/PLAN.md) |
| 21 14:15:40 | [`5355b6f5`](https://github.com/wtnlwtnl/kernsight-repair/blob/5355b6f555cd379cacf03088c554d07e28692da2/rollups/confirmation/PLAN.md) | Measuring choices when a service comparison is missing | [confirmation/PLAN.md](confirmation/PLAN.md) |
| 21 14:17:10 | [`eb54c525`](https://github.com/wtnlwtnl/kernsight-repair/blob/eb54c5256c61e098d74b9b11551553f35b88d6a7/rollups/confirmation/SERDE.md) | Why one historical configuration needs its own run | [confirmation/SERDE.md](confirmation/SERDE.md) |
| 21 14:22:27 | [`1c0d4445`](https://github.com/wtnlwtnl/kernsight-repair/blob/1c0d44451784444d3c46cb1adb0794540cddb2d7/rollups/tries/CHRONOLOGY.md) | When was review evidence visible, and how much information is needed? | [tries/CHRONOLOGY.md](tries/CHRONOLOGY.md) |
| 21 14:31:55 | [`9f654dcb`](https://github.com/wtnlwtnl/kernsight-repair/blob/9f654dcb7d69904b68220d3d0f436b0f956de744/rollups/replication/PLACEBO.md) | A same-binary check for accidental agreement | [replication/PLACEBO.md](replication/PLACEBO.md) |
| 21 14:37:53 | [`6bc8498d`](https://github.com/wtnlwtnl/kernsight-repair/blob/6bc8498d2f0e6f99d4423032bf40cf6a6706797c/rollups/controls/STABILITY.md) | How much can the least number of edits change? | [controls/STABILITY.md](controls/STABILITY.md) |
| 21 14:46:04 | [`4a597cb5`](https://github.com/wtnlwtnl/kernsight-repair/blob/4a597cb5e91ed7527ffb38033f5e55e624dca9a7/rollups/context/RECOVERY.md) | Do later changes offset a substantial fraction of the increase? | [context/RECOVERY.md](context/RECOVERY.md) |
| 21 14:55:53 | [`65b3a1d8`](https://github.com/wtnlwtnl/kernsight-repair/blob/65b3a1d8cb93dc7a2511b1074443bb511ae64087/rollups/context/REFERENCES.md) | Each key has one common reference, even in a sensitivity analysis | [context/REFERENCES.md](context/REFERENCES.md) |
| 21 15:12:14 | [`31551978`](https://github.com/wtnlwtnl/kernsight-repair/blob/31551978a2c825c390bee1d5da8ee856e70a1987/rollups/repair/GUARD.md) | Checking the path-span shortcut | [repair/GUARD.md](repair/GUARD.md) |
| 21 15:16:54 | [`168a75d9`](https://github.com/wtnlwtnl/kernsight-repair/blob/168a75d94cc8cd5dd4292060e01d298b496082da/rollups/abi/OUTPUT.md) | Does the difference require the external linker? | [abi/OUTPUT.md](abi/OUTPUT.md) |
| 21 15:27:14 | [`5ef328d8`](https://github.com/wtnlwtnl/kernsight-repair/blob/5ef328d8d6615bcbf294498cb3b47eace6462598/rollups/controls/ADDITIVITY.md) | Could a better choice of additive weights have been enough? | [controls/ADDITIVITY.md](controls/ADDITIVITY.md) |
| 21 15:38:47 | [`05bebffd`](https://github.com/wtnlwtnl/kernsight-repair/blob/05bebffdbd5a9708f87a1749b44771abb68d851d/rollups/repair/PEEK.md) | A second repair that keeps the span joins | [repair/PEEK.md](repair/PEEK.md) |
| 21 15:58:48 | [`6d5fc808`](https://github.com/wtnlwtnl/kernsight-repair/blob/6d5fc808aeb4072f488e971f87d00eda8704ecf1/rollups/repair/liveness/PLAN.md) | A separate candidate for the field-read cost | [repair/liveness/PLAN.md](repair/liveness/PLAN.md) |
| 21 16:18:06 | [`25595e70`](https://github.com/wtnlwtnl/kernsight-repair/blob/25595e70e04a9e47f75fc4332b98bec6c74bf354/rollups/abi/SERVICE.md) | Does the production trace show the same query change? | [abi/SERVICE.md](abi/SERVICE.md) |
| 21 16:22:50 | [`4b2be300`](https://github.com/wtnlwtnl/kernsight-repair/blob/4b2be3002e4377d61fde5c6946286e3abe811f1d/rollups/repair/SYNTAX.md) | Targeted parser differential checks | [repair/SYNTAX.md](repair/SYNTAX.md) |
| 21 16:32:29 | [`1b3fdc22`](https://github.com/wtnlwtnl/kernsight-repair/blob/1b3fdc22494f09649cb92f3a36ab021ad969daa8/rollups/SEGMENTATION.md) | Can changes located without rollup dates support the same diagnoses? | [SEGMENTATION.md](SEGMENTATION.md) |
| 21 16:40:27 | [`3d369bef`](https://github.com/wtnlwtnl/kernsight-repair/blob/3d369befdec756d0db8051c6629f9b4a1be86526/rollups/metadata/PLAN.md) | Can a broad increase come with a measurable benefit? | [metadata/PLAN.md](metadata/PLAN.md) |
| 21 16:53:16 | [`57697da2`](https://github.com/wtnlwtnl/kernsight-repair/blob/57697da2522c0bbd9ef83e8878c8405369a97432/rollups/THINNING.md) | How much would any smaller set of flags lose? | [THINNING.md](THINNING.md) |
| 21 17:01:51 | [`0bd11f96`](https://github.com/wtnlwtnl/kernsight-repair/blob/0bd11f960158a075bd0fdf83234c4577e1be800d/rollups/partition/PLAN.md) | Testing an explanation for the smaller match in #165244 | [partition/PLAN.md](partition/PLAN.md) |
| 21 17:07:18 | [`715ae5cf`](https://github.com/wtnlwtnl/kernsight-repair/blob/715ae5cfd87d89df19d512e001a18d7e4bff163a/rollups/context/DISPLAY.md) | What can a reader recover from the bot's own summary? | [context/DISPLAY.md](context/DISPLAY.md) |
| 21 17:11:08 | [`5899053e`](https://github.com/wtnlwtnl/kernsight-repair/blob/5899053e64e769faff9c80e71a5c7f81ddad34ad/rollups/context/STOP.md) | Is there room for a smarter ordering after reading all counts? | [context/STOP.md](context/STOP.md) |
| 21 17:40:23 | [`7f422ccb`](https://github.com/wtnlwtnl/kernsight-repair/blob/7f422ccb8644a40af9f1a5734c603fae267e28f2/rollups/repair/transfer/PLAN.md) | Are the proposed edits useful for flags on the original workload suite? | [repair/transfer/PLAN.md](repair/transfer/PLAN.md) |
| 21 17:57:53 | [`5d793901`](https://github.com/wtnlwtnl/kernsight-repair/blob/5d7939010ffbca95ec02eb61a1b305f9a845b69f/rollups/context/GAIN.md) | When is it possible to decide that the best single row misses something? | [context/GAIN.md](context/GAIN.md) |
| 21 18:15:27 | [`4d142484`](https://github.com/wtnlwtnl/kernsight-repair/blob/4d1424840570576c17d614ff5c9050a5092413a6/rollups/context/ERRORS.md) | Can we still decide to investigate further if a summary is stale? | [context/ERRORS.md](context/ERRORS.md) |
| 21 18:33:51 | [`4bd2a9a5`](https://github.com/wtnlwtnl/kernsight-repair/blob/4bd2a9a52079a080c98521a5426199ea7ddafee8/rollups/controls/UNION.md) | Does a failure on any one change predict the combination? | [controls/UNION.md](controls/UNION.md) |
| 21 18:48:36 | [`cdf179d0`](https://github.com/wtnlwtnl/kernsight-repair/blob/cdf179d00461bcbe78074cdb557c4b8d627d05a7/rollups/repair/ui/PLAN.md) | Checking proposed changes with Rust's own test driver | [repair/ui/PLAN.md](repair/ui/PLAN.md) |
| 21 19:01:50 | [`a2a77791`](https://github.com/wtnlwtnl/kernsight-repair/blob/a2a7779170c5bffaed9d5111adceae157a0c313d/rollups/context/READER.md) | Could an investigator act on the published thread alone? | [context/READER.md](context/READER.md) |
| 21 19:40:25 | [`1874e4b2`](https://github.com/wtnlwtnl/kernsight-repair/blob/1874e4b296bf968966e604e1ba92b891688d66b3/rollups/repair/native/PLAN.md) | Do instruction changes recur as native timing changes? | [repair/native/PLAN.md](repair/native/PLAN.md) |
| 21 20:04:58 | [`4c3c89e5`](https://github.com/wtnlwtnl/kernsight-repair/blob/4c3c89e56f671eda4555a7fc36c6edae283ef2d3/rollups/context/ORDER.md) | How much does reading the largest summary first buy? | [context/ORDER.md](context/ORDER.md) |
| 21 20:31:38 | [`343dce3b`](https://github.com/wtnlwtnl/kernsight-repair/blob/343dce3b07cb74cfeceadde8e22ed87073f54dc3/rollups/repair/removals/PLAN.md) | Does a match distinguish useful removals on the original workloads? | [repair/removals/PLAN.md](repair/removals/PLAN.md) |
| 21 20:59:30 | [`93b82189`](https://github.com/wtnlwtnl/kernsight-repair/blob/93b82189b90ed86176df3792ec6a1213f83143b8/rollups/context/DEPLOYMENT.md) | Where can a summary reader give an answer? | [context/DEPLOYMENT.md](context/DEPLOYMENT.md) |
| 21 21:40:30 | [`c403fe6a`](https://github.com/wtnlwtnl/kernsight-repair/blob/c403fe6abf9ea0198616c4b672894af5202c1fea/rollups/powerset/CONTEXT.md) | Does the matched change remain the best one to remove? | [powerset/CONTEXT.md](powerset/CONTEXT.md) |
| 21 22:13:17 | [`d6723578`](https://github.com/wtnlwtnl/kernsight-repair/blob/d67235781f0f272e9fcd23f437c430c995e7a6c3/rollups/repair/ui/RUNTIME.md) | Execution check for positive test cases | [repair/ui/RUNTIME.md](repair/ui/RUNTIME.md) |
| 21 22:34:49 | [`f5d59266`](https://github.com/wtnlwtnl/kernsight-repair/blob/f5d5926608836ac443bc54335958bb44ca87c1ba/rollups/controls/PROTECTION.md) | Does additional coverage change the measured choice? | [controls/PROTECTION.md](controls/PROTECTION.md) |
| 21 23:03:52 | [`96723a3e`](https://github.com/wtnlwtnl/kernsight-repair/blob/96723a3e947f3439bf3429277b5c62b737f91762/rollups/repair/transfer/PROFILE.md) | Does the profile alone identify where the symbol change matters? | [repair/transfer/PROFILE.md](repair/transfer/PROFILE.md) |
| 22 00:14:22 | [`4c850dbf`](https://github.com/wtnlwtnl/kernsight-repair/blob/4c850dbf9f77f04e0627c72395b465eeb270e547/rollups/context/FORWARD.md) | A check on rollups merged after the analysis | [context/FORWARD.md](context/FORWARD.md) |
| 22 00:17:40 | [`a416a689`](https://github.com/wtnlwtnl/kernsight-repair/blob/a416a689160acb0709ed2b54b29fefca09db4824/rollups/context/MARGINS.md) | How close was the best alternative on the supposedly missing keys? | [context/MARGINS.md](context/MARGINS.md) |
| 22 01:15:42 | [`1927e7eb`](https://github.com/wtnlwtnl/kernsight-repair/blob/1927e7ebed32708d18d0b27ab538aef01711968f/rollups/replication/tests_only/PLAN.md) | Do selected matches recur even when only the tests changed? | [replication/tests_only/PLAN.md](replication/tests_only/PLAN.md) |
| 22 02:05:08 | [`997af684`](https://github.com/wtnlwtnl/kernsight-repair/blob/997af684ddc7e560b220e51e79913eafc68e62c7/rollups/replication/ALIGNMENT.md) | Does the very same contrast survive? | [replication/ALIGNMENT.md](replication/ALIGNMENT.md) |
| 22 02:22:19 | [`60db8a53`](https://github.com/wtnlwtnl/kernsight-repair/blob/60db8a536041425af23c98a58f4145b18a48ba80/rollups/context/REUSE.md) | Can the decision survive a change of target workloads? | [context/REUSE.md](context/REUSE.md) |
| 22 03:06:07 | [`0a1e1a02`](https://github.com/wtnlwtnl/kernsight-repair/blob/0a1e1a02715ba119adb96771c4add563950280e0/rollups/replication/tests_only/CROSS.md) | Which part of a CI installation carries the contrast? | [replication/tests_only/CROSS.md](replication/tests_only/CROSS.md) |
| 22 03:39:09 | [`aaa96225`](https://github.com/wtnlwtnl/kernsight-repair/blob/aaa962254f97feace73e6e4a6483eda227dd66cd/rollups/replication/small/PLAN.md) | Measuring whole panels when service probes are absent | [replication/small/PLAN.md](replication/small/PLAN.md) |
| 22 04:05:35 | [`a120d6f7`](https://github.com/wtnlwtnl/kernsight-repair/blob/a120d6f7d7dabf5c14a4f43ffd14b93ff7608f61/rollups/context/BUDGET.md) | What budget is sufficient before seeing the replies? | [context/BUDGET.md](context/BUDGET.md) |
| 22 05:00:53 | [`c9e46d4f`](https://github.com/wtnlwtnl/kernsight-repair/blob/c9e46d4f351699ac73c36a25ed34790fb93f6b2e/rollups/repair/fusion/PLAN.md) | Can two link preparations share a traversal? | [repair/fusion/PLAN.md](repair/fusion/PLAN.md) |
| 22 05:21:04 | [`9e918cf3`](https://github.com/wtnlwtnl/kernsight-repair/blob/9e918cf370ebb8d9a656632028851ff1cadb09d5/rollups/replication/HOST.md) | A small reproducible comparison on another Linux machine | [replication/HOST.md](replication/HOST.md) |
| 22 05:25:44 | [`8f2e3c74`](https://github.com/wtnlwtnl/kernsight-repair/blob/8f2e3c74f37f1417fdb122476e3d3963c418c388/rollups/repair/indexed/PLAN.md) | Comparing two representations of the visited state | [repair/indexed/PLAN.md](repair/indexed/PLAN.md) |
| 22 05:27:25 | [`9e4f2559`](https://github.com/wtnlwtnl/kernsight-repair/blob/9e4f2559441c0bfa0ebc11d2f31e90aee65e18db/rollups/repair/indexed/CONTEXT.md) | Interpreting the later decrease | [repair/indexed/CONTEXT.md](repair/indexed/CONTEXT.md) |
| 22 05:44:21 | [`5a75510d`](https://github.com/wtnlwtnl/kernsight-repair/blob/5a75510d7131bc96f973f917276f162dffac4208/rollups/repair/native/FOLLOWUP.md) | Does sharing the scan change the duration of a complete command? | [repair/native/FOLLOWUP.md](repair/native/FOLLOWUP.md) |
| 22 05:48:18 | [`ad441c38`](https://github.com/wtnlwtnl/kernsight-repair/blob/ad441c38bd0e2a110a20aabdf9b9d9799fed810d/rollups/repair/fusion/WORKLOADS.md) | Does a real workload use the changed walk? | [repair/fusion/WORKLOADS.md](repair/fusion/WORKLOADS.md) |
| 22 06:04:10 | [`0c78a6cf`](https://github.com/wtnlwtnl/kernsight-repair/blob/0c78a6cfa3844ad88f92e7035e51bab36e634b8b/rollups/repair/reexports/PLAN.md) | Can #162859 retain the documentation and the earlier cost? | [repair/reexports/PLAN.md](repair/reexports/PLAN.md) |
| 22 06:12:17 | [`9762b639`](https://github.com/wtnlwtnl/kernsight-repair/blob/9762b639c48dd7543e6d45fda10191ea38d0e357/rollups/repair/components/PLAN.md) | Does the reduction follow the compiler or its target libraries? | [repair/components/PLAN.md](repair/components/PLAN.md) |
| 22 06:18:55 | [`5417cfb9`](https://github.com/wtnlwtnl/kernsight-repair/blob/5417cfb99500ac72daf6f01fc418c513e13b80f3/rollups/powerset/RESULTS.md) | Two equally large matches lead to different decisions in #162859 | [powerset/RESULTS.md](powerset/RESULTS.md) |
| 22 06:37:01 | [`cb090553`](https://github.com/wtnlwtnl/kernsight-repair/blob/cb0905530b0854a50058d3a8bd66330a42947b73/rollups/repair/fusion/UI.md) | Exercise the new compiler with the upstream harness | [repair/fusion/UI.md](repair/fusion/UI.md) |
| 22 06:42:56 | [`60ba6eab`](https://github.com/wtnlwtnl/kernsight-repair/blob/60ba6eabccf31d5826468dccf4df28395fbeedd6/rollups/repair/scaling/PLAN.md) | Does sharing a compiler scan save work in a later revision? | [repair/scaling/PLAN.md](repair/scaling/PLAN.md) |
| 22 07:03:46 | [`fc3a6c9e`](https://github.com/wtnlwtnl/kernsight-repair/blob/fc3a6c9ea7cdc3689542f4cecbe09d4ad8390eaa/rollups/context/PLATEAU.md) | Does a stable number of observed sets support stopping? | [context/PLATEAU.md](context/PLATEAU.md) |
| 22 07:32:01 | [`8fcd381b`](https://github.com/wtnlwtnl/kernsight-repair/blob/8fcd381b8797c981b4ad409c2a55abc9e90094cc/rollups/repair/fusion/COMBINED.md) | A single diff from the Rust rollup to the measured Fuse compiler | [repair/fusion/COMBINED.md](repair/fusion/COMBINED.md) |
| 22 08:44:23 | [`bc42d174`](https://github.com/wtnlwtnl/kernsight-repair/blob/bc42d1746ea7a32f34028e11bfccdcb12568bb94/rollups/replication/bridge/PLAN.md) | Do the same alerts recur with the distributed compilers? | [replication/bridge/PLAN.md](replication/bridge/PLAN.md) |
| 22 09:51:45 | [`6f1dccac`](https://github.com/wtnlwtnl/kernsight-repair/blob/6f1dccac4dedf9a8d80491c9e7e93aabc284c596/rollups/replication/blob/PLAN.md) | Does the extra cost in #163111 follow the input bytes? | [replication/blob/PLAN.md](replication/blob/PLAN.md) |
| 22 10:04:52 | [`6de7501f`](https://github.com/wtnlwtnl/kernsight-repair/blob/6de7501f6e2584b392be84b62b4610619fbf3fe4/rollups/repair/sites/PLAN.md) | Can we retain the field-read notes without a set per field? | [repair/sites/PLAN.md](repair/sites/PLAN.md) |
| 22 10:49:13 | [`58135144`](https://github.com/wtnlwtnl/kernsight-repair/blob/5813514443343230dd28674f7d7200e225436ece/rollups/replication/blob/MERGE.md) | Does a second size-sensitive alert require a change in isolation? | [replication/blob/MERGE.md](replication/blob/MERGE.md) |
| 22 11:11:07 | [`57134900`](https://github.com/wtnlwtnl/kernsight-repair/blob/57134900bfa4bec14bdafadd16bd3c7fcf969698/rollups/replication/blob/LOOP.md) | Which operation changes with each 16-byte block? | [replication/blob/LOOP.md](replication/blob/LOOP.md) |
| 22 11:53:32 | [`ed45172e`](https://github.com/wtnlwtnl/kernsight-repair/blob/ed45172e4ff48f06572cc85009be9407c1469b72/rollups/repair/sites/WIDTH.md) | What predicts a saving when the number of reads is fixed? | [repair/sites/WIDTH.md](repair/sites/WIDTH.md) |
