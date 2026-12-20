# Does an earlier signal lead to more supported repairs?

## Frozen before new physical measurements

The [alarm reanalysis](neutral.md) changed 30 of 120 mixed
settings without changing the number of timely alarms. It also
produced one extra sham alarm. The following design uses that
knowledge. It repeats actual execution with independent assignment,
including fresh interventions. The detector and the calendar are
already fixed. Freeze public seed **83157613**. Use independent OS
bits for assignment at each matched comparison and each confirmation.
Make no substitution of settings after measurement.

1. **Full** repeats all 180 [native settings](serial-images.md)
   on a fresh schedule. This is the primary rerun. Compare the
   binary and revised detectors on each history. A second baseline
   consists of eight consecutive positive observations. Also track
   the immediate unpriced crossing as a diagnostic only. No action
   may be issued by that uncalibrated method.
2. **Mixed sizes** repeats the same 180 settings. Sample 8 of the
   24 monitoring positions uniformly without replacement to run
   on a 64 by 64 region of that position's original input. Use
   the top left region, no resizing, no change to either timing
   boundary. This tests a stream in which some jobs are too small
   to exhibit a deadline violation. Keep the full-size reference,
   fresh pilot, confirmations and assessments. The question for
   the repair still concerns full-size jobs, while the alarm has
   to look for evidence in a mixed stream. The load composition is
   constructed. No general claim about real traffic shares follows.
   Add a comparator that *knows* the job class. It omits the eight
   small jobs and applies the original binary rule to the others.
   It charges all 24 positions through the alarm, uses calendar
   time for pricing and the last two retained observations for
   ranking. Treat this as a comparator with extra information.
3. Use the same training permutation and unchanged length m (4..12)
   in both conditions for each index. Mix the order of all 360
   settings. Use the archived source and library checks, image
   digests, single-CPU execution, three warmups, 16 old reference
   jobs, 24 pairs and failure rules of the previous experiment.
   As before, record all monitoring pairs and apply a deployment
   gate. An early alarm counts as a loss even if the gate suppresses
   action. Score any alarm on a sham as early. A method sees only
   its own prefix before deciding whether and where to intervene.
4. Use the common projection rank on the two observations selected
   by each alarm, all three stages and the full seven-binding pilot
   on three fresh full-sized jobs. Use only the serial nominal
   procedure with its actual alarm time. Confirm each distinct
   nominated action once on a fresh 52-call schedule. Evaluate
   all nominated policies by separate orders on the 200 BSDS500
   test images and 100 DIV2K validation inputs and veto by the same
   four guards. Use per-pixel limits for transfer and also show
   fixed limits. The decision algorithms share identical pilot and
   intervention outcomes for the same action, even if the alarms
   differ. Interventions occur **after** monitoring. The estimand
   concerns this common schedule, not a machine that would have
   intervened immediately and thereby changed the next readings.
5. Primary measure within each panel is supported complete rules
   on BSDS500 in the 120 changed mixtures. Count paired gains and
   losses, not just marginal totals. Also report alarm advances,
   early alarms and silence, median timely delay, correct changed-set
   ranking, proposals, issued policies, transfer, support among the
   20 forward, 20 reverse and 20 sham cases, and calls charged.
   Distinguish physical calls from per-procedure charges. Breakdown
   by the 20 underlying triples is descriptive. Do not count
   permutations or the second load as new independent changes.
   The same user chooses one method before measuring. No error
   control is claimed for picking the best outcome after comparison.

## Observations from 360 complete settings

This is a **repeat** on the same 20 triples, with six mixtures and
three controls per triple. A cell counts settings out of 120 mixtures.
Delay counts calendar pairs after deployment up through a timely signal.
A nomination is a complete policy from the pilot. A held policy must
have a majority for each required hit and each required miss, in
**each** order. D uses the per-pixel rule. B+D requires both data sets.

| Load | Detector | Early | Silent | Timely | Median delay | Exact set | Nominated | Issued | BSDS500 (B) | DIV2K (D) | B+D |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Full | Binary | 0 | 3 | 117 | 8 | 117 | 71 | 58 | 57 | 54 | 54 |
| Full | Revised | 0 | 3 | 117 | 8 | 117 | 71 | 58 | 57 | 54 | 54 |
| Full | Eight in a row | 0 | 3 | 117 | 8 | 117 | 71 | 58 | 57 | 54 | 54 |
| Full | Known sizes | 0 | 3 | 117 | 8 | 117 | 71 | 58 | 57 | 54 | 54 |
| Mixed | Binary | 0 | 96 | 24 | 9 | 24 | 15 | 12 | 11 | 11 | 10 |
| Mixed | Revised | 0 | 11 | 109 | 12 | 109 | 71 | 55 | 53 | 53 | 52 |
| Mixed | Eight in a row | 0 | 100 | 20 | 9 | 20 | 13 | 10 | 9 | 9 | 8 |
| Mixed | Known sizes | 0 | 12 | 108 | 11.5 | 108 | 71 | 55 | 53 | 53 | 52 |

Zero held on DIV2K with the fixed BSDS500 absolute times. Even with
scaling, the 53+53 successes in the revised mixed-size run do not
identify the same 53 settings. Exactly 52 succeeded on both.

### Recovering evidence lost to quiet readings

In the full-size condition the revised rule advanced 15 alarms.
The set of supported decisions was identical. In the mixed condition
956 of 960 cropped comparisons were quiet (3 pluses and 1 minus).
The revised rule advanced 11 alarms, added 85 and never lost one.
All 42 additional supported policies came from settings where the
binary rule stayed silent. There were no paired losses. The changes
within each of the 20 triples, in the order of the archived rows,
were 3, 1, 3, 3, 4, 3, 1, 1, 1, 2, 3, 3, 2, 2, 3, 0, 1, 3, 1, 2.
These are counts of related configurations in one controlled
experiment. They do not justify a test treating them as independent
engineering fixes. Compared to the rule that knows the input
class, the revised detector had one additional timely signal and
exactly the same supported policies. Knowing which jobs to skip
would be sufficient for this gain here.

Example 89 has ten unchanged comparisons. Position 8 is a minus.
After deployment, positions 11 to 15 are pluses, 16 to 19 are
quiet, 20 is a plus, 21 quiet, and 22 to 24 are pluses. The
eighth informative plus in a row occurs at 23. The revised rule
charges 24 and nominates B unless stage A has a deadline, in
which case it nominates AB. The held policy passed on both data
sets. The binary rule never saw a qualifying window. This example
was selected after assessment to illustrate both the mechanism
and the one-position deferral.

The delay medians in the mixed panel compare different sets of
triggers. On every common trigger the revised signal was no later.
The [immediate rule](immediate.md) advanced 10 and 22 of the
revised timely alarms on full and mixed loads respectively, with
no additional alarms. It did not receive a separate intervention.
The first unpriced crossing alone has no repair guarantee.
The [signed model](neutral-proof.md) assumes, conditionally, that
a plus is no more probable than a minus while unchanged. A bound
on the probability of a plus alone is insufficient. The small
images were introduced specifically to test this mechanism. A
strong gain here need not imply one on a natural workload.

### Controls and costs

No early alarm occurred in the 360 settings for the four
procedures. Each was silent on all 20 shams and 20 forward
settings in each panel. On 20 all-reversed controls all four
fired 20 times at full size. With mixed sizes, binary, revised,
eight in a row and known sizes fired 3, 19, 2 and 17 times,
respectively. No control yielded a nomination. The lack of
early alarms here does not erase the extra sham alarm in the
[earlier reanalysis](neutral.md).

| Load | Detector | Monitor with references | Pilot and confirmation | Combined |
|---|---|---:|---:|---:|
| Full | Binary | 5,822 | 6,149 | 11,971 |
| Full | Revised | 5,768 | 6,149 | 11,917 |
| Full | Eight in a row | 5,876 | 6,149 | 12,025 |
| Full | Known sizes | 5,822 | 6,149 | 11,971 |
| Mixed | Binary | 7,378 | 1,284 | 8,662 |
| Mixed | Revised | 6,572 | 5,981 | 12,553 |
| Mixed | Eight in a row | 7,410 | 1,096 | 8,506 |
| Mixed | Known sizes | 6,590 | 5,960 | 12,550 |

These per-procedure charges are for the 120 mixtures per load.
The revised mixed rule saves 806 monitoring calls but sends
more cases to the pilot. The total charge rises by 3,891 calls.
Physical calls including controls, all continued observations,
three warmups per setting, guards and assessments were 145,469
plus 145,280. The combined single-CPU execution took 3,066 s and
peaked at 767 MiB on this host. The disjoint photographs are
reused across settings. The second panel does not constitute
independent replication on a new application.

### Reproduction

See [measurements and decisions](../results/neutral-images/),
[the immediate diagnostic](../results/immediate/neutral-images.json)
and [clock records](../results/extra-cpu.jsonl). Run these checks offline.

~~~sh
python scripts/neutral_images_study.py --out results/neutral-images --verify
python scripts/immediate_study.py --cohort neutral-images --verify
~~~

For a fresh physical run use the inputs and installation from
[the paired study](serial-images.md) and an empty output directory.

~~~sh
OMP_NUM_THREADS=1 taskset -c 0 python scripts/neutral_images.py --data ../data/imaging --div2k ../data/div2k
python scripts/neutral_images_study.py
~~~

The public workload seed does not fix the concealed assignment
bits. New order sequences and machine timings are expected.

