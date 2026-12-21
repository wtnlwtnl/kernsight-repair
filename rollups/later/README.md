# What happened in the next seven days?

The [plan](PLAN.md) was committed at [397351b](https://github.com/wtnlwtnl/kernsight-repair/commit/397351b)
after the original analyses and before extracting this week's cohort.
The observation cutoff remains 21 December 2026 at 00:00 UTC. This
gives each rollup less follow-up time than in the original sample. The
check concerns the next week in the archive. No intervention was made
in Rust's CI.

Both title searches returned the same 19 merges with 160 members.
There were no shared rollup or member IDs with the original cohort.
The projects, surrounding history and many workloads are shared.
All 19 whole-merge comparisons were usable. Fifty member comparisons
were announced, all with verified parentage and usable measurements.

Of the 12 rollups with an instruction increase, six had complete
panels. [The full list](results/panels.csv) includes the seven without
a flag and the six incomplete panels. Three of the latter could contain
additional matches and three could not. Thus the number of positives
on 12 flagged rollups is between one and four. The six observed
panels are shown below.

| Rollup | Members | Flags | Best single | Union | Additional |
|---|---:|---:|---:|---:|---:|
| [#167698](https://github.com/rust-lang/rust/pull/167698) | 9 | 4 | 4 | 4 | 0 |
| [#167769](https://github.com/rust-lang/rust/pull/167769) | 17 | 3 | 2 | 2 | 0 |
| [#167793](https://github.com/rust-lang/rust/pull/167793) | 13 | 36 | 28 | 31 | 3 |
| [#167875](https://github.com/rust-lang/rust/pull/167875) | 5 | 58 | 57 | 57 | 0 |
| [#167901](https://github.com/rust-lang/rust/pull/167901) | 3 | 1 | 1 | 1 | 0 |
| [#167910](https://github.com/rust-lang/rust/pull/167910) | 3 | 11 | 8 | 8 | 0 |

The mean extra coverage across the six is 1.39 percentage points.
Stopping at the first match missed attainable evidence only on #167793
under both path and review overlap order.

## The first choice

There were 15 earlier reports for 112 member positions in the 12
flagged events. Nine reports concerned a different PR revision.
After retaining only the latest eligible report per member we had
four reports and 14 pairs of member and configuration.

* In [#167563](https://github.com/rust-lang/rust/pull/167563), overlap
  prioritizes #167149, while path order prioritizes #167555. Neither
  had a post-merge service result for the one flagged configuration.
* In [#167769](https://github.com/rust-lang/rust/pull/167769), the choices
  are #167722 and #167669. Neither matched any of the three flags.
* The two rules agreed in ten other flagged rollups. The contrast at
  one query is therefore between −8.33 and +8.33 points. This week
  gives no evidence of an advantage in either direction.

[All 48 paired decisions](results/decisions.csv) · [Four contrasts](results/contrasts.csv)

Counting overlaps and testing for any overlap always made the same
first choice. The ranges relative to availability and the report
heading also include zero. One unresolved event can dominate a small
follow-up.

## Verification

From the study root use `python -S src/later.py`. This recomputes
the three tables from the independent [weekly archive](archive/) and
[earlier trials](tries/). Cell identifiers are specific to this
archive. Join across archives by the full configuration tuple.

To refresh in a separate checkout, follow the credentials and package
instructions in [the reproduction guide](../REPRODUCE.md). Use a
different cache from the original window.

```sh
later_cache=$(mktemp -d)
python src/later_fetch.py "$later_cache"
python -S src/later.py
```

The export reuses the original checks without the curated reversal
cases. The `--offline` option rebuilds from that private cache. A new
live collection may return different data.
