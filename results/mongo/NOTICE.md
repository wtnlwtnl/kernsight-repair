# MongoDB time series windows

The numerical observations, project names, field names, alert and
revision identifiers and triage labels in `windows.jsonl.gz` are
a modified extract of **David Daly, MongoDB Performance Test Result
Dataset**, 26 July 2021, MongoDB Inc., Zenodo,
[10.5281/zenodo.5138516](https://doi.org/10.5281/zenodo.5138516).
Source and derived extract licensed under
[Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/).
Supplied as is. No endorsement is implied.

We joined two expanded-metrics tables, applied the documented
[eligibility rules](../../docs/mongo.md), reduced test identities to
grouping keys, and cut 36- or 412-observation windows ending
12 observations into each candidate segment. The right segment
begins at index length minus 12. Each retained window is one alert.
Windows may overlap and the triage labels may be wrong.
All detector outputs and method comparisons are new calculations.

