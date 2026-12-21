# A second counter on the same configurations

[Plan](../EXTENSIONS.md) · [Harvest](../src/cycles_fetch.py) · [Offline check](../src/cycles.py) · [Counts](../results/counter_summary.csv)

All 904 comparisons from the 73 complete x86 instruction panels yielded
cycle values. There are 1,270 whole-merge measurements and 16,141 member
measurements. `sources.csv` records both SHAs, retrieval time, raw
MessagePack digest, total rows and retained rows. The `cell` key in
`cycles.csv` joins to [the original dimensions](../archive/cells.csv).
Only configurations flagged on the bundle for instructions were retained.

Rows named `common` use all of these configurations. The `positive` subset
also requires an increase in cycles on the bundle, and `flag` requires
that increase to pass the service's own relevance test. Within each,
`instruction` counts original matching probes, `cycle` checks the cycle
flag alone, `both` intersects the two probe flags and `direction` requires
a matching instruction flag with any increase in cycles on that probe.
The service uses a metric-specific noise factor of two for cycles.

The strict comparison (`flag`, `both`) leaves 82 cells in 16 events and
64 paired member hits. No event retains a positive extra-coverage gap.
This restriction changes the configurations and events, and the counters
share measurements. Neither a wall-clock effect nor a general cross-counter
replication follows from the original instruction signal.
