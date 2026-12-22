# Inspecting the intervention decisions

From `rollups/`, save `interventions.html` locally and open it in a
modern browser. Its counts and functional checks come from the raw
JSON via [decision_audit.py](../src/decision_audit.py). Switching to
English or Chinese leaves the selection in place. No server, package,
account or external data source is required. The links to upstream PRs
and full observations open only if selected.

## Three checks to try in #165760

1. Start at 0.2%, all five inputs, executable output and the medians.
   Compare removal only, removal subject to the six symbol suffixes, then
   allowing replacement under those suffixes. Follow the minimum from
   Z-010 through no solution to R-010. Compare the changes in behavior
   alongside the cost checks.
2. Require all four witnesses. Inspect R-111. The page shows the
   performance failures even when all four witnesses survive. Examine the
   exact integer comparison for each input. The minimum common tolerance
   shown when no solution exists is rounded **up** to whole basis points.
   It never changes the setting automatically.
3. Switch to removal only and object output, retaining the 0.2% cap.
   Compare the favorable, median and unfavorable answers. A choice that
   survives every assignment of values within the three-run ranges must
   meet the most favorable minimum and pass under the least favorable
   data. See [the argument](STABILITY.md).

## Reading the four-member experiments

* A one means that a PR is present. All 16 versions were compiled.
  `1111` is the whole merge. `0000` is the exact parent. With only cost
  checks the latter always meets a nonnegative tolerance on parent-based
  targets. The ability to return the parent is not evidence of a usable fix.
* For #162859 the documentation witness and four previously improved
  configurations can change the decision. Improved configurations are
  protected relative to the whole. Selecting a single alert still checks
  all enabled protections. Omitting a benchmark removes both its alerts
  and its protections. A rebuilt whole replaces the original everywhere.
* The per-input option transfers a relative cutoff from a different
  compiler environment. Other custom tolerances are exploratory. Absolute
  counts refer to compiling or documenting the inputs, not executing the
  programs.

## The separate table of original service keys

Below the five inputs for #165760 is a comparison on the 31 remeasured
service configurations. Choose a configuration and set the tolerance to
0.1%, 0.2%, 0.5% or 1%. Removing the member indicated by the archive
may save enough instructions relative to W and still miss a bound set
relative to the parent. In particular, compare keys 300 and 302 for
the same program. Median and range answers use exact integer products.

These tasks have their own controls. They neither constrain the optimum
above nor enter its CSV export. See the [removal tables](../repair/removals/results/)
for the underlying results.

## Checks and export

`python -S src/interventions.py` generates the page after verifying the
released decision tables. With the optional Playwright Python package
and a local Chromium executable, run the following from `rollups/`.

```sh
python src/check_interventions.py --chrome /path/to/chromium
```

The test works offline. It compares both languages, desktop and narrow
viewports, the page's feasible and minimum sets, all failure counts and
the uniform optima against a separate Python implementation. It also
tests the whole-basis-point boundary and the counts in a downloaded CSV.
Generated files are local. Each CSV row describes one state and one
required input at the selected settings. The three counts are sorted,
and `left_product` and `right_product` are exact integers. Treat state
codes as strings, preserving leading zeros. A spreadsheet that coerces
large integers to floating point can round the products.
