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
