# Could an investigator act on the published thread alone?

Prospective choices for an **exploratory** software check, 21 December
2026 UTC. Results for all 79 complete panels are known, including the
counts and query paths in the [stopping study](STOP.md). That study
could use member threads to find the same-version results and path
features for tie-breaking. This check runs a less informed reader.
We have seen the raw replies and have checked the response format
for #165760. The new reader and its costs have not been evaluated.

## Inputs and omissions

Start with the rollup description, verified merge and parent identifiers
and the published rollup thread. Accept the unrolled build table only
with the same parent and the same set of successful members. Take a
single version per member, declining an ambiguous table. Read the
counts from the matching sections of replies by rust-timer. Ignore
unattributed text and any other PR threads. A missing, ambiguous or
unrecognized summary gives no restriction. Use successful roster order
for ties. No member source files, labels, discussion interpretation,
pre-merge comparisons, lookup on another PR, or benchmark outcomes
from an unopened member are inputs to a decision.

Obtain the target on W. For each selected row, read just the
instruction comparison with its parent. Confirm both identifiers,
comparison type, PR, contiguity, presence of every target key, category,
and exact parent count. Reject duplicates and inconsistent data. Keep
unavailable replies unresolved. The bot may change its published
summaries or test menu. A stopped search always depends on its count
assumption, including for a build whose comparison has not been opened.
A live lookup does not perform a Git history audit or establish that
every comparison is available.

## Replay and decision

Check all 73 complete main panels and six later panels against the
original request archives, without contacting any server. Separately
test the three questions with the original upper bounds, standard
ranking per question and a full roster budget. Repeat the binary
question allowing an arbitrary undercount in one row. Compare answers
with full observation, including the exact identities when asking for
the union. Report unresolved cases separately. Count summary omissions,
opened rows and decoded MessagePack payload sizes relative to loading
every member comparison. Use the exact same member versions in each
cost comparison. Count the whole comparison separately. Ignore headers,
compression on the wire, retries and the GitHub metadata common to both.
Query and byte counts describe information read by this implementation.
They do not estimate the latency, labor or measurement cost saved in
Rust's infrastructure.

## Reproducibility

Publish the decision logs, member order, version and payload digests,
lengths and code. Keep raw threads out of the public package. Check
all published answers, counts and byte totals offline from the
derived tables. A fresh read of a public thread is a separate check.

## Results

The program made the following choices from the saved replies. A MB
denotes one million bytes. In each column the numerator for a given goal
is a total over rollups. Results on the same rollup answer different
questions and cannot be pooled as independent trials.

| Goal | Main calls of 831 | Main MB of 79.96 | Next week calls of 50 | Next week MB of 4.22 |
|---|---:|---:|---:|---:|
| Does the best single change miss a match? | 98 | 11.69 | 3 | 0.34 |
| How many does it miss? | 159 | 20.12 | 3 | 0.34 |
| Which configurations have any match? | 193 | 23.19 | 7 | 0.64 |
| First question, allowing one stale row | 569 | 59.77 | 39 | 3.64 |

All decisions agreed with exhaustive observation on the 73 and six
panels, respectively. The raw-message run and offline projection
produced byte-identical CSV outputs. The first row reads 14.61% of
the original member bytes. On top of the member calls, reading
the whole merge once per rollup required 26.97 MB in the main window
and 1.94 MB in the following week, independent of the method.
The thread reader lacked a usable summary for 24 main members, compared
with one after searching member discussions. The first row's 98 calls
are the cost with those omissions and roster tie-breaking. The
85-detail result elsewhere assumes the richer input. An additional check after observing this difference
separates the two inputs. In #162117, 13 summaries were unavailable
in the rollup thread. Deciding whether any gain was possible required
13 reads instead of two under either tie rule. In #163244, four
instead of two sufficed when ties used the roster, with the same
summaries. All other main panels took the same number of reads for
that question.

| Source of summaries | Tie order | Any gain? | Exact amount | Union |
|---|---|---:|---:|---:|
| Rollup | Roster | 98 (95) | 159 (156) | 193 (183) |
| Rollup | Path | 96 (95) | 158 (156) | 191 (183) |
| Plus member threads | Roster | 87 (84) | 151 (148) | 181 (175) |
| Plus member threads | Path | 85 (84) | 150 (148) | 180 (175) |

Numbers in parentheses are the hindsight minima given those counts.
The path rule uses information external to the new reader. See
[per-rollup decisions](../results/reader_inputs.csv) and [totals](../results/reader_costs.csv).
Run `python -S src/reader_inputs.py` after the two main replays
to check the four rows.

[All panels](../results/thread_panels.csv) · [Totals](../results/thread_summary.csv) ·
[Published counts, versions, digests and lengths](thread_menu.csv)

## Use on a public rollup

Run from `rollups/` in the Python environment for the
[full analyses](../REPRODUCE.md). The reader uses the public GitHub
and Rust performance services and no personal access token. It sends
read requests only. A result contains the input state, selected members,
decision, request metadata, and any reason a requested comparison could
not be verified. Exit status 2 can indicate a budget exhausted without
a decision, an unavailable measurement or an input error. An unknown
count can trigger a detail lookup even where the bot did not post a
result. A count of zero is different.

```sh
python src/rust_reader.py 165760 --budget 2 --state visible.json > decision.json
python -I -S triage.py visible.json --goal amount --witnesses
python src/rust_reader.py 165760 --goal union --budget 8 > union.json
```

The state file must be new. Without `--state` nothing is written by
the reader itself. The default budget is four member comparisons.
On 21 December 2026 UTC a new read of #165760 needed three GitHub
requests, one whole comparison and two member comparisons for the
[first question](reader_live/gain.json). The [union decision](reader_live/union.json)
needed five member comparisons. We checked all opened key sets and
header values against the archived replay. Response ordering can
change the raw digest. In a direct follow-up on W and #165458 the
compile rows arrived in different order but every keyed measurement
agreed. We compare keys and observations rather than demanding the
same serialized order across live reads.

## Check without contacting either service

```sh
python -S src/thread_check.py
```

This checks every row against the archived comparison digest and
replays the selection. The lengths are release inputs. A hash alone
does not prove a length or certify the underlying service. From freshly
collected raw caches, use `python src/thread_check.py --capture MAIN LATER
--output NEW` with the two directories obtained in the main and later
collection processes. This exact extraction check expects the same raw
bytes as the companion archives. If doing a new collection, first build
the corresponding archives from it and retain the time of collection.
Use the public reader for a current decision. Do not mix revisions from
different snapshots.
