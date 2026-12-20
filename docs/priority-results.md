# Where does protecting a chosen tolerance make a difference?

The [plan](priority.md) follows the earlier [image analysis](order-range.md).
These are additional questions asked of the same samples. No new image
measurements or independent replications are counted. At j = 500 bp
the saving can vary from 15 to 25% and each deadline multiplier from
1.45 to 1.55. For this comparison j is fixed across settings.
The [derivation](priority-proof.md) also permits a pilot-based choice.

## Image experiments

The [first](order-trial.md) and [paired](serial-images.md) runs
each have 120 mixed settings and 60 controls. The former uses
t = 8 for pricing the confirmation **only**. Its alarm has no
serial error guarantee. The latter uses the actual first matched
alarm. The original and revised answers coincide at zero. Neither
run issued any of these answers on the controls.

|Run|Question|Issued|Positive|Reach 500|Both orders support 500 on BSDS|Both support own endpoint on BSDS|
|---|---|---:|---:|---:|---:|---:|
|First|Range|50|41|37|35|46|
|First|Fixed j with full allowance|50|39|39|36|46|
|First|Range plus j|50|43|42|38|45|
|Paired|Range|49|43|37|37|46|
|Paired|Fixed j with full allowance|49|37|37|37|49|
|Paired|Range plus j|49|45|39|39|46|

The last column counts support for what was actually reported,
including radius zero. Zero requires separate majorities and
every positive endpoint requires a joint majority. Thus methods
are judged at *different* targets in this column. Compare with
the preceding column to evaluate the same question.

|Panel|Range at j|Fixed at j|Range plus j at j|Range at own endpoint|Range plus j at own endpoint|
|---|---:|---:|---:|---:|---:|
|First, Kodak central windows|35|37|40|46|46|
|First, Kodak full at fixed limits|0|0|0|0|0|
|First, Kodak full per pixel|36|37|39|46|46|
|Paired, DIV2K per pixel|34|34|35|36|35|

### All seven wider reports

The priority is reached with eleven joint votes instead of
twelve for these pairs, still conditional on nominal approval.
Each row below was actually observed. A dash means the held
panel lacks a qualifying joint majority even at zero. A zero
in the original column means a nominal answer with no positive
range. Held columns give the smaller of the two order-specific
joint endpoints, in basis points.

|Run and setting|Columns|Original|11th largest vote|New|BSDS|Kodak or DIV2K per pixel|
|---|---:|---:|---:|---:|---:|---:|
|First 81|4|0|1457|500|1518|552|
|First 105|4|411|639|500|–|–|
|First 124|4|346|1223|500|1565|1424|
|First 157|3|473|615|500|2000|2000|
|First 173|3|0|570|500|–|–|
|Paired 4|4|0|1482|500|1689|–|
|Paired 137|3|0|639|500|2000|2000|

At first setting 173 the old nominal answer replicated on BSDS
but the stronger joint requirement did not. At first setting 105
the original 411-bp claim had already failed. All five expansions
held on the Kodak windows. At paired setting 4 nominal deadlines
transfer to larger images after scaling, but the stronger claim
fails there. The improved same-target counts can therefore coexist
with a fall in support at each rule's own endpoint.

The [first archive](../results/priority/order-game.json) and
[paired archive](../results/priority/serial-images.json) include
all settings and separate one- and two-edit summaries. The original
[per-row scores](../results/order-range) include both held order
summaries. To reproduce the comparison after verifying these inputs

~~~sh
python scripts/priority_study.py --cohort order-game --out results/priority --verify
python scripts/priority_study.py --cohort serial-images --out results/priority --verify
~~~
