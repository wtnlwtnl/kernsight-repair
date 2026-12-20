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


## Results on the five timing-supported interventions

The [records](../results/dbregress/behavior.json) cover 1,336
case–check combinations across 11 cases. Across all builds,
5,583 of 5,968 launches matched their expected result. We found
385 differences and no failed launches. These repetitions include
identical problems on several index layouts, alias binaries and
unchanged pre-existing differences. They do not count independent
defects. The unrepeated size-hint case has no query coverage.

| Case | Median time ratio | Checks | Candidate differs | Proposal differs | Newly wrong | Assessment |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Join order | 1,133.06 | 132 | 12 | 12 | 0 | Inconclusive |
| ORDER BY LIMIT | 351.64 | 132 | 0 | 0 | 0 | Preserved |
| MIN/MAX | 1,347.85 | 132 | 8 | 29 | 21 | Veto |
| LEFT JOIN | 310.78 | 132 | 0 | 8 | 8 | Veto |
| In-memory insert | 1.32 | 16 | 0 | 0 | 0 | Preserved |

Ratios divide the installed time by the proposal time per
assessment request before taking the median. Each request sums
the primary and control driver time. The two largest ratios are
for an inconclusive comparison and a veto. The join-order
differences already occur in Candidate, on outer-join queries.
The two vetoed proposals introduce differences on checks
where Candidate agrees with the integer oracle. General correctness remains unknown even for
the two proposals passing all their checks.

## Two small reproductions

We simplified the checks **after seeing the failures**. Each
reproduction uses a fresh database. The examples explain the
vetoes. They add no independent cases to the previous table.

### Keeping an optimization in only one file

~~~sql
CREATE TABLE f(g INT,v INT);
INSERT INTO f VALUES(1,2),(2,1);
CREATE INDEX i ON f(g,v);
SELECT min(v) FROM f WHERE g IN (1,2);
~~~

Both rows qualify. Candidate returns 1. Reverting only
`src/select.c` produces **2**, the minimum in the first key
group. Reverting only `src/where.c` or reverting both returns 1,
as do Base and Fixed. Candidate changes the planner's use of
IN terms and the code generator's jump after accumulating an
extremum. Restoring the old branch to break out of a search
while retaining the new planner can skip a better value for
another key. A functional check of the full reversal cannot
be inherited by a smaller one.

### Undoing a correctness fix

~~~sql
CREATE TABLE t(g INT);
INSERT INTO t VALUES(1);
CREATE TABLE u(s INT);
INSERT INTO u VALUES(1);
SELECT (SELECT 1 FROM u
        LEFT JOIN (SELECT t.g AS z FROM u) q ON z=3
        WHERE z IS NULL) FROM t;
~~~

The only possible right row has z = 1. It cannot satisfy the
join, so the null-extended row passes the filter and the result
is 1. Base and the full source reversal return **NULL**. Both
Candidate and Fixed return 1. The changed line extends a null-row
check to column expressions. A successful time comparison against
Base offers no protection against losing a bug fix.

For each query the [example checker](../scripts/dbregress_examples.py)
looks for agreement between the original response and two
additional probes. One counts rows from `SELECT 1 WHERE (Q) IS 1`.
The other substitutes the specific wrong value for 1 in the
comparison, including SQL NULL for LEFT JOIN. The original typed
digest and both counts must agree on the same answer. The
[record](../results/dbregress/examples.json) retains all ten
case–version combinations. These are reduced examples, with no
claim of global minimality. Version labels in development builds
can coincide even when the source revisions differ.

## Reproduction

Use the build and timing steps in [dbregress.md](dbregress.md)
including the preserved executables. The test suite checks fresh
queries on its local SQLite engine. On engines older than 3.42
the local checks specific to the 2023 join2 fix are marked
unavailable. The historical comparison uses **every** query
regardless of version.

~~~sh
python scripts/dbregress_behavior.py
python scripts/dbregress_examples.py
python -m pytest tests/test_dbregress_examples.py tests/test_sql_checks.py
~~~

The two offline checks only require the archived records.

~~~sh
python scripts/dbregress_behavior.py --out results/dbregress --verify
python scripts/dbregress_examples.py --out results/dbregress --verify
~~~
