# Does a guarantee about two orderings leave any useful repairs?

## Design frozen before the live measurements

We have inspected the [initial physical study](physical.md),
the [separate order analyses](grouping.md) and the
[common-coin calculation](order-game.md). We have downloaded
the [24 Kodak test photographs](https://r0k.us/graphics/kodak/)
and checked formats and digests. We have not run these kernels
on them or measured the new experiment.

Keep all 180 linked [historical image settings](imaging.md)
with the same C programs. Include all 120 mixed changes as
the main group. Keep 20 each of all forward, all reversed and
unchanged controls. Reusing CPU routines cannot provide
independent software defects. This trial changes the
randomization and evidential target. Report previous results
separately.

### Assignment and measurements

1. Use seed 78154197 to shuffle settings and generate independent
   per-setting input permutations, change indices, templates
   and pilot orders. Use three warm-ups and the previous
   monitor protocol. Switch uniformly at 20 through 28, then
   collect twelve requests. Require a timely first two-high
   alarm on the total or any stage, rank the three stages and
   nominate once from the same three-request pilot. Use the
   original 20% strict saving and 1.5 time limits. Stop after
   a missed alarm or an empty pilot. Count them in the denominator.
2. For each nomination use a full confirmation schedule. Each
   request runs the installation and every nonempty subset of
   the anchor action on the same photograph. First specify an
   order with the installation first and the other arms in a
   uniformly shuffled order. Then draw a fresh system random
   bit to execute this template or its exact reverse. Use a
   **single bit** for all comparisons on that request and draw
   it immediately before execution. No reuse across requests.
   Record the actual choice for offline replay. Do not base
   the bit on the public schedule seed. Keep 13 requests for
   pairs and 26 for single actions. Include 21 pilot executions
   for 73 decision executions overall. Do not stop early.
3. Keep the four additional output checks (including small or
   unusual images) and the strict byte comparison after every
   operation. Verify every assigned order and all eight masks
   independently of the boundary calculation. For missing or
   incomplete trials retain a record and investigate before
   continuing. No retry on an unfavorable outcome. A crash during
   a release leaves a pending record requiring inspection.
4. Reassess every nomination on all 200 BSDS500 test images
   used in the previous physical study, even when it failed
   confirmation. Run both orders within a photo using one
   common template and a seeded random choice of which is first.
   Since these successive runs may influence one another,
   they cannot reveal both potential responses at the same
   history. Use their differences as an external diagnostic,
   never as proof of the nominal false-report bound.
5. Apply the same reassessment separately on 24 Kodak images,
   first as a numerical input at matching pixel dimensions
   (central 481 by 321 window or its transpose) and then on
   the complete 768 by 512 images or their transpose. Shuffle
   the order of the three assessment panels per setting.
   The same 24 photo IDs appear in both Kodak panels. Preserve
   the original absolute limits throughout. Also calculate a
   secondary transfer check at the pixel-count ratio on the
   full images. It is outside the original timing guarantee.
   No photographs, intermediate images or pixels are released.

### Outcomes and competitors

The primary endpoint is the number of complete nominal reports
among the 120 mixed changes with **a strict majority on every
condition under each assessment order separately** on BSDS500,
plus observed validity checks. The supported count for the
average-order report uses this same deliberately stringent
assessment and includes higher-level reports. Separately show
majorities after pooling the two assessment orders and each
order on its own. The aim is to quantify availability when
allowing arbitrary carryover.

Compare on exactly the same observations.

* The original 10/13 or 18/26 cutoff assuming a fixed
  population and independent, identically distributed rows.
* The [odd/even calculation](carryover.md) targeting average
  marginal votes with within-parity independence.
* Sum the elementary bounds for the two claims. Keep the
  opposite cutoff fixed at 13 or 22. Take the smallest average
  cutoff that makes this sum at most 0.05. Count the issued,
  supported, gained and lost reports under the
  [joint rule](order-game.md) against this comparator. This
  is the primary methodological contrast. Also show the
  effect of asking for the opposite-order claim, as distinct
  from the gain of calibrating both together.
* As secondary analyses use the same pilot and anchor to choose
  a constant action or one switch as in [the original controls](policy-controls.md).
  Assess each separately with its own preassigned column count
  and the joint order cutoffs. Do not deploy the best result
  observed among policies. Count fewer edits only when the
  rule has the corresponding supported exception.

These are paired, exploratory summaries on fixed deployments.
The comparisons of available decisions need no independence
assumption across deployments. None of the reported bounds
controls the fraction of overstatements among issued reports,
assessment accuracy, a future run or new content. The inference
concerns only timing majorities along the realized histories.


## Results of the fixed experiment

All 180 settings completed on the pinned CPU in 724 s, with
108,907 native pipeline invocations including warmup, checking
and assessment. Of 120 mixtures, 16 had an early alarm and
104 first signaled after the switch. Sixty-four had a proposal,
split evenly between one and two edits. There were 1,248
confirmation bit draws, 625 putting the control last. The
counts of rules with 1, 3, 4, 5 and 6 conditions were 32, 9,
19, 3 and 1. Decision cost was 5,512 calls in these mixtures.
The two-order assessment alone used 95,232.

The table reports complete decisions among all 120 mixtures.
A primary pass requires agreement on every condition in **each**
order, with 101/200 or 13/24 votes as appropriate. The
opposite-order claims are included in the average row.
The two last columns use the same complete Kodak images.

|Pilot and test|Issued|BSDS|Kodak window|Full fixed|Full scaled|
|---|---:|---:|---:|---:|---:|
|Rule, iid cutoff|54|52|53|0|51|
|Rule, parity cutoff|44|42|43|0|41|
|Rule, sum of bounds|46|44|45|0|43|
|Rule, joint average|50|48|49|0|47|
|Rule, also opposite|30|29|29|0|29|
|Constant, joint average|40|39|38|0|37|
|One switch, joint average|51|49|50|0|48|
|Constant, also opposite|29|28|28|0|28|
|One switch, also opposite|30|29|29|0|29|

The same 48 rules had support on both BSDS and Kodak windows.
On BSDS both individual orders and pooling each retained 48.
The corresponding window counts were 50, 49 and 50, and on
scaled images 47, 48 and 48. All 50 passed every applicable
output check. The discrepancy on the large inputs concerns
timing. Scaling grants about 2.55 times as much time. It cannot
rescue an application requiring the original fixed deadlines.
A fresh assessment neither verifies nor refutes a bound on
potential votes during confirmation.

Across BSDS images, the order-calibrated rule added four
supported decisions versus adding the bounds, six versus
parity and lost four versus the original iid cutoffs.
The last comparison exchanges an assumption for availability.
All four gains over addition were one-switch rules with
exactly four conditions, indices 123, 142, 135 and 65. All
survived on Kodak windows and scaled images. Each had 11
votes at its weakest condition. This is the narrow boundary
where sharing an ordering bit saved an observation.

### Which repair to keep

Of the 48 supported average decisions, ten authorized at least
one smaller edit, covering 40 deadline sets across these
ten settings. Requiring the opposite assertion left a single
such case, with four sets. Across the 120 settings the average
test gained ten and lost one against the fixed action. It gained
none and lost one against the simple switch. The two differences
are instructive.

* On setting 136 the rule tried to keep only the color lookup
  edit when blur was unconstrained. That exception got zero
  of 13 confirmation hits. The constant pair received at least
  12 votes on each obligation. On BSDS the exception got just
  68 and 64 of 200 hits, in the two orders.
* On setting 156 the stages were sharpen, resize and reduce.
  The rule would require the pair even for a limit on sharpen
  alone. Restoring sharpen missed that target on zero of 13
  inputs, then on just 5 and 9 of 200. The switch required
  the pair only when reduce was protected. Its weakest counts
  were 12, 186 and 183, respectively. We retain the lost decision.

There were no nominations in the other 60 settings. On all
forward, one alarm preceded the marker and 19 streams were
silent. All reversed gave two early and 18 later alarms.
Among 20 untouched installations ten alarmed, including seven
before the arbitrary marker. **All ten are false alarms.**
The three after the marker were still processed by the
original controller. The order calculation in this experiment
covers confirmation only. See the [combined procedure](serial.md)
for a different alarm and additional assumptions.

### Reproduction

~~~sh
python scripts/order_bounds.py --out results/order-game --verify
python scripts/order_study.py --out results/order-game --verify
python -m pytest tests/test_order_game.py tests/test_order_rule.py tests/test_order_trial.py
~~~

For new measurements, follow the [native build](imaging.md).
The trial uses the same base, fetches missing assessment sources
when requested and requires a single allowed CPU. Independent
random draws and fresh timings will differ. Choose a new output
directory or start from a clean checkout.

~~~sh
python scripts/order_bounds.py
taskset -c 4 python scripts/order_trial.py --fetch
python scripts/order_study.py
~~~

The [audit](../results/order-game/audit.jsonl.gz) records each
obligation, vote count and assessment. Cross-checking uses both
the intersection algorithm and all eight masks. The trial also
records [machine metadata](../results/order-game/machine.json)
and the compressed measurements. Image credits remain with
the BSDS and Kodak sources linked above.
