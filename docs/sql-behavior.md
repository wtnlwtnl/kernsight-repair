# Do fast rollbacks preserve the SQL result?

## Protocol before running the new queries

The [DBRegress timing study](dbregress.md) has finished. Five
proposals have independent timing support. The original queries
and published checksums cannot establish general behavior.
The 2023 left-join change in particular addresses a reported
correctness issue. We inspected the new upstream join2 tests and
the diffs for the five selected cases in designing this check.
The planned assessment therefore includes a directed test of
the changed mechanism. It is neither a blind trial on new
issues nor an estimate of the frequency of incorrect results.
No results from the changed Tcl test files have yet been observed.
Do not use any of these checks to rescue rejected proposals.

Use the original, digest-checked, optimized driver executables and
private databases. Use the entire available set of bindings, even
where there is no alarm or nomination. For ten cases the original
driver can accept SQL fixtures and return a row count and a digest
of the SQL values. Supply the same new checks across those cases.
For each check independently compute the ordered rows in Python on
integers and nulls, without invoking a SQL engine. Encode them
following the unmodified DBRegress driver. A disagreement is evidence
against preserving results. Agreement on finite checksums is a
weaker condition than identical results on all possible inputs.

Start each query with fresh small tables, repeated and missing keys,
ties, negative values and nulls. Use four layouts with no secondary
index, an ascending index, a descending index, and an analyzed
indexed layout. Cover these four query families.

1. Join counts with equality, range and disjunction filters.
2. Minimum and maximum over members of lists, including nulls,
   absent groups and subquery membership.
3. An outer join to a view with a computed column, and scalar
   subqueries referencing the containing input through a derived
   table on the right side of a left join. Include matches,
   mismatches and missing values. This last variation targets
   the join2 issue.
4. Ordered selection with limits and offsets, explicit final key
   ordering and a mixture of ties and missing values.

For the in-memory insert case, the driver has a fixed insertion
API and prints table aggregates. Change the starting state
(empty, seeded, committed and partially rolled back), add an
index and compare both per-row and single-transaction insertion.
The separate file size-hint driver cannot run these suites.
Keep it in the census, mark it untested.

Run each check once, with no timing claims. Preserve status and
driver responses. Treat a mismatch for an originally correct query
on the installed version as a veto. An unvalidated comparison,
driver error, missing coverage or timeout earns no preservation
credit. Report all failures on the original installation as well.
A performance-supported candidate can only retain its status or
be withdrawn. Do not seek a replacement on these same requests.
Report query and unchanged project test results separately,
then intersect the checks that are available. The absence of
a changed test is not a new passing file.

