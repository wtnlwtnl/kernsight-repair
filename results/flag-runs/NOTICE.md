# Source of the counts

Aggregate counts derived from Kaveh Shahedi, Heng Li, Maxime Lamothe
and Foutse Khomh (ASE 2026), [Discovering Performance Archetypes:
Critical-Path-Aware Pattern Analysis and Regression Detection](https://doi.org/10.1145/3832783.3834426).
We obtained [their RQ2 detection results](https://github.com/mooselab/performance-archetypes/blob/ed7fc95613f280be8988684882fd483b43b60487/results/rq2/detection_results.csv)
from the linked public repository. See also the
[archived package](https://doi.org/10.5281/zenodo.19323820).
The archived package lists CC BY 4.0. We do not redistribute
the GitHub CSV or assume byte identity with that package.

We counted flags over executions and over the first and last
available iteration of each program–label–input group. All
monitoring rules, calendars and finite-population calculations
here are our own secondary analysis. This archive contains no
timings, live histories, true onset positions or repair labels.
An entry a/b in the envelope keys denotes healthy prefix length
a and total healthy flags b. Within each first-stop count vector
element 0 denotes no stop and 1 through 24 denote the first alarm.
Divide by the vector sum to obtain probabilities.
