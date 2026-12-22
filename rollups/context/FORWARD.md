# A check on rollups merged after the analysis

22 December 2026 UTC. We have seen the [outcome](DEPLOYMENT.md)
for the 21 December rollups. None merged after the start of that run.
The aim here is to check the procedure on a fixed time interval that
has not started at the time of this commit. The script, sample rule
and negative outcomes are of interest. Given the small expected
number of rollups this cannot evaluate adoption, accuracy or user time.

## Before retrieval

1. Fix the existing binary reader and the measurement of a detail
   as a single member comparison. Use the code as of
   [8fe1239](https://github.com/wtnlwtnl/kernsight-repair/commit/8fe1239).
   The new acquisition code may filter the frame and save evidence,
   with no change to the decision procedure.
2. Select every Rust rollup meeting the original title criterion and
   merged **from 00:30 inclusive to 11:00 exclusive UTC on 22 December
   2026**. Query the two titles no earlier than 13:00 UTC that day.
   Use the time of merge, not issue creation. The fixed interval has
   no sample-size target and will not be extended. Search results can
   lag. Report disagreements between the title searches.
3. Make the same decision as in the [new-day run](DEPLOYMENT.md).
   On each public thread, try to decide whether some additional key
   is matched beyond the best PR. The member budget equals the roster
   size. Stop on a missing required measurement. Do not use a
   participant's later interpretation or any unpublished data.
   No postings or CI requests.
4. Only after a decision is recorded, audit the remaining members.
   Reuse earlier replies. For a missing comparison leave its cells
   unknown. Check whether the conclusion follows for every completion
   **without** assuming anything about published counts. Record all
   failures. In particular, report no eligible rollups, no flags,
   inaccessible threads and insufficient evidence. A comparison request
   that returns a server error supplies no negative measurement.
5. Keep the denominator separate from all earlier observations. The
   sample is deliberately recent. There may be little time for the
   service to generate a detailed report. Use one snapshot, even for
   pending results. Any later check is a different observation.

The plan is committed to a public branch before the time window. It
has no external registration or independent assessment of eligibility.

## Observation on 22 December

The [selection plan](https://github.com/wtnlwtnl/kernsight-repair/commit/4c850db)
and [reader wrapper](https://github.com/wtnlwtnl/kernsight-repair/commit/1c9e8d4)
were committed at 00:14:22 and 00:15:16 UTC, respectively. The searches
at 13:01:56 and 13:01:58 UTC returned the same two rollups. All eleven
subsequent requests succeeded. The last audit response arrived at
13:02:20 UTC. The [projection](reader_live/forward.json) includes request
times, public URLs, response sizes and checksums, comparison IDs and
keys. Replaying the private cache offline produced identical bytes.

| Rollup | Merged UTC | Members | Increases | Decision requests | Member comparisons before decision | Audit comparisons |
|---|---|---:|---:|---:|---:|---:|
| [#168002](https://github.com/rust-lang/rust/pull/168002) | 01:08:33 | 4 | 0 | 4 | ineligible | 0 |
| [#168024](https://github.com/rust-lang/rust/pull/168024) | 09:00:04 | 3 | 3 | 4 | 0 | 3 |

For the second batch the [discussion summary](https://github.com/rust-lang/rust/pull/168024#issuecomment-7946686403)
gave primary counts of 0, 3 and 0, with no secondary increases. With
valid upper bounds, at most one member could cover anything. The gain
over the best single member must therefore be zero. At decision time
the reader still allowed anything from **zero to three** covered keys.
It could not have answered which specific configurations matched.
Zero member comparisons still required four requests for the public
records and whole-batch measurement.

The audit found that [#167914](https://github.com/rust-lang/rust/pull/167914)
matched all three increases. Two were on the same Cargo workload with
different front-end thread counts. The third was on an optimized full
build of image. The other members matched none. Thus the answer survived
opening every comparison and discarding the count assumptions. One
eligible rollup with a straightforward answer offers little evidence on
difficult cases. This observation never enters the main sample, the
subsequent week or the previous day's check.

```sh
python -S src/forward_reader.py --check
```

The offline check repeats the time filter, verifies request phases,
replays the decision, and recomputes what is possible using the audit.
It does not reconstruct the original network responses from hashes.
Do not replace the archived observation with later service data.
