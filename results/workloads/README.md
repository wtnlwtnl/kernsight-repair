# Attribution and license for the derived workload tables

The files in this folder contain modified data from Mühlbauer, Sattler,
Kaltenecker, Dorn, Apel and Siegmund, *Analysing the Impact of Workloads on
Modeling the Performance of Configurable Software Systems*,
[ICSE 2023](https://doi.org/10.1109/ICSE48619.2023.00176).

- [Source archive](https://doi.org/10.5281/zenodo.7504284)
  and [exact data revision](https://github.com/AI-4-SE/workload_coverage_companion/tree/78d3b69514aa7e1a34ef20d939952fadf70541b8).
- [Source terms](https://github.com/AI-4-SE/workload_coverage_companion/blob/78d3b69514aa7e1a34ef20d939952fadf70541b8/LICENCSE.md).
  The original material and the modified tables here are available
  under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
  This note concerns the tables in this folder only.
- The [protocol](../../docs/workloads.md) describes the changes. The
  [derived table](workloads.json.gz) groups repeated option vectors,
  uses median costs and reciprocals of throughput, and orders workloads.
  Each vector includes all contributing configuration IDs.
  The [summary](workloads.json) identifies complete contrasts,
  counts target-hitting subsets and calculates decision probabilities.

To check the source values, fetch the 18 CSVs and compare the transformation.

```bash
python scripts/workload_trial.py --out results/workloads --verify-source --fetch
```

The offline version requires no downloads.

```bash
python scripts/workload_trial.py --out results/workloads --verify
```


The [nested-claim extension](grades.json) uses the same source attribution,
transformations and license. It adds variable horizons and the distributions
of the strongest statement reached. Run the following offline check.

```bash
python scripts/grade_external.py --out results/workloads --verify
```

[Simultaneous selection probabilities](family.json) derive from the
same data under the same license. Reconstruct them using
`python scripts/family_external.py --study workloads --root results --verify`.
See [the exact sampling calculation](../../docs/family.md).

[Target-range probabilities](ranges.json) derive from the same data,
transformation and license. The file stores the integer risk numerators,
denominators, orientation and source IDs for all seven cases exceeding
5% when the point threshold is reused without correction. See
[the range study](../../docs/ranges.md). To rebuild the calculations,
run `python scripts/range_external.py --out results/workloads --verify`.
