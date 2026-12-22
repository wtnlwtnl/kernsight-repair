# Deciding what to inspect next

The [standalone program](triage.py) works with no access to this repository,
the complete study panels or any network. Copy it and the
[example input](triage-example.json) to an empty directory. Use Python 3.11
or newer. There are no dependencies to install.

For a fresh public Rust thread the [optional reader](context/READER.md)
retrieves the current summaries and only the selected member comparisons.
It can export the same input format for independent offline checks.

## Example from Rust

A reviewer has read the 24 summary rows on
[#165760](https://github.com/rust-lang/rust/pull/165760#issuecomment-6788189650)
and inspected just the details for #165458 and #164217. The file contains the
158 original alerts, the row counts and those two sets of matches. It contains
no matches for any other member. Each command reads the same file.

```sh
python -I -S triage.py triage-example.json
python -I -S triage.py triage-example.json --goal amount
python -I -S triage.py triage-example.json --goal union
python -I -S triage.py triage-example.json --trust one-count
python -I -S triage.py triage-example.json --trust one-row
```

In this state the two rows together cover 112 configurations and the
better one covers 81. Could another single row cover every match?
The first command rules this out. It can stop even though the entire
union is still unknown.

| Goal | Unverified matches allowed above counts | Additional matches beyond best | Union size | Next decision |
|---|---|---:|---:|---|
| Any gain? | None | 31–58 | 112–139 | Stop, there is a gain |
| Exact amount | None | 31–58 | 112–139 | Read #165569 |
| Identify the union | None | 31–58 | 112–139 | Read #165569 |
| Any gain? | One extra | 31–59 | 112–140 | Stop, there is a gain |
| Any gain? | Any number in one row | 0–77 | 112–158 | Read #165569 |

The [interactive replay](attention.html) also exports this format.
Select a rollup, choose a question and open as many details as desired.
Use **Save visible data (JSON)**. The file contains only rows opened so
far, summary counts and target names. It never includes a hindsight
answer. To export the same example use #165760, the second question,
largest total first and **Run to stop**. A filename ending in
`-modified.json` indicates simulated damage to a summary. Keep the file
with the experiment that produced it.

## Use your own observations

List all member comparisons in the intended tie order. Specify the
whole-merge target configurations in two disjoint groups. Keys and row
identifiers are nonempty unique strings in their respective domains.
A single category works with the other group empty.

```json
{
  "targets": {"primary": ["parse", "check"], "secondary": ["doc"]},
  "rows": [
    {"id": "a", "counts": [1, 0], "matches": ["parse"]},
    {"id": "b", "counts": [1, 0], "matches": ["check"]},
    {"id": "c", "counts": [0, 1]}
  ]
}
```

* `counts` gives two nonnegative integer upper bounds, in primary then
  secondary order. For an unavailable summary set `counts` to `null`.
  Those bounds then allow the whole target. A measured zero is different.
* An unread row **omits** `matches`. An opened row lists its exact set of
  matches among the targets. `"matches": []` means inspected with no hits.
  An incomplete or failed measurement cannot be marked as an inspected
  empty row. If a comparison is unavailable, leave it unread. If the tool
  needs that row and it cannot be obtained, the answer may remain open.
* Use the same parent, versions, direction, measurement rule, platform
  and category definitions throughout. Any keys included in a summary
  beyond the target are allowed. Verify the provenance of these facts
  before using `--trust verified`. The program checks the shape and
  consistency of the supplied data but cannot inspect their provenance.
* Submit the JSON on standard input or give a filename. Record the
  `next` row's exact matches in a fresh input and run again. The tool
  neither fetches nor modifies any measurements. `stop` refers to the
  particular question. An early stop gives no assurance of causal
  attribution or safe removal of code.

`--goal gain` (default) asks whether a best single row would miss anything
another row could supply. `amount` asks for that difference in counts.
`union` asks for the full set of attainable matches. `--order total` (the
first goal's default) prioritizes larger displayed totals and puts missing
reports last. `capacity` (default for the other two) prioritizes the largest
potential contribution on as yet uncovered keys under the displayed
bounds. `given` uses list order. Only the choice of row uses these heuristics.

The interval endpoints in `additional_bounds` and `union_bounds` are
attainable in the [information model](context/GAIN.md). They are not
confidence limits. `additional_exists` can be true, false or unresolved
(`null`). A still unmatched key becomes evidence of no match only once
the union has been determined. With `--trust one-count` or `one-row` we
take the extrema across all possible placements of the allowed fault,
consuming the allowance on an observed excess. If observed excesses exceed
the allowance, `assumption_failed` is true and the tool requests every
remaining comparison. Hidden violations beyond the allowance can produce
wrong answers. See the [stress tests](context/ERRORS.md).

## Verification

The program independently evaluates the three cut constraints by binary
search. It enumerates possible error locations instead of using the
closed-form test for the binary question. The standalone [unit
tests](tests/test_adviser.py) compare it with all completions in 855
states for every goal and error allowance. [The replay driver](src/triage_check.py)
reveals one chosen row at a time and checks all archived intervals,
decisions, and fault outcomes against the other implementation.

```sh
python -I -S -m unittest discover -s tests -p test_adviser.py
python -S src/triage_check.py
```

## When the set of workloads may change

Keep all opened matches on the original list. For a second, stronger
decision use `python -I -S src/reuse.py triage-example.json`. Its
question is whether the additional coverage is already determined
for **every subset** of those targets. It cannot reuse results after
a change in the individual match definition or target versions. Compare
`python -I -S triage.py context/reuse-example.json --goal amount` to
`python -I -S src/reuse.py context/reuse-example.json`. The first stops
with the exact amount. The second shows a pair of keys where another
query matters. See the [rule, examples and checks](context/REUSE.md).

## Showing why the interval cannot yet be narrowed

Add `--witnesses` to any decision. For the example file, this command
also gives a possible set of matches on **every unread row** at each
end of the interval. Opened data are unchanged.

```sh
python -I -S triage.py triage-example.json --witnesses
```

One completion makes the gain 31 and another makes it 58. Each is
compatible with what this observer has seen. The hypothetical entries
are mathematical examples. They do not predict what an actual measurement
would find. When a different completion is needed to reach the largest
union size, it appears as `largest_union`. When the observed data
contradict the selected assumptions, `completions` is null. Do not join
these examples to an observation table.

To attain the lower bound, let one unread row match as much of the
already known union as possible and leave the others empty. If a known
row is already larger the same construction still works. To attain
the upper bound, select the placement of any allowed count error and
the smallest row-size limit $L$ that achieves the desired new coverage.
Give each row as many primary keys as will fit without reducing its
secondary capacity first. For category bounds $a_i,b_i$ these free
slots number $f_i=\min(a_i,\max(0,L-b_i))$. Any further primary key
displaces exactly one available secondary slot, until either all
primary keys are placed or their capacity is full. The latter failure
is ruled out by the first category cut. With $p$ primary keys placed,
remaining secondary capacity is
$\sum_i\min(b_i,L)-\max(0,p-\sum_i f_i)$.
Since $f_i+\min(b_i,L)=\min(a_i+b_i,L)$, the second-category and
combined cuts ensure this suffices. Assign distinct unseen keys within
each category. These operations take linear time in the number of
rows and selected keys once the limits are known and identifiers
ordered. See the [interval derivation](context/GAIN.md).

The replay check fills the hidden rows with each construction and
rescores the completed input. It verifies the claimed endpoints, the
error allowance, and the absence of any edits to the visible matches.

## How many details should I budget for?

Place [reserve.py](reserve.py) alongside [triage.py](triage.py).
Supply the same visible-data document, for example

```sh
python -I -S reserve.py triage-example.json
```

The example already includes two replies. Of 22 unopened comparisons,
none needs to be opened to decide whether G is positive. The exact
amount or union can still require three more, PRs #163992, #165569 and
#165047. Each `guaranteed_views` value is the smallest worst-case
budget from that state. The listed `rows` suffice and can all be
necessary. These sets may overlap. Do not add the three costs together.
Recompute after each inspection. Replies may let you stop sooner.

Each view must return a complete row. By default the upper bounds
must be valid. To allow one error across the entire batch, try

```sh
python -I -S reserve.py triage-example.json --trust one-count
python -I -S reserve.py triage-example.json --trust one-row
```

The three budgets for this example become 0, 22, 22 with one
excess match and 22, 22, 22 with one arbitrary faulty row.
The example has a lower bound of 31 extra matches with valid caps.
One hidden match cannot erase the gain. Any single arbitrary row
could cover everything seen so far. If an opened row used up the
allowance, the other rows must satisfy their reported caps. The
tool rejects any input that exceeds the allowance. An unseen error
cannot be diagnosed by checking the opened rows alone. The
[derivation and tests](context/BUDGET.md) distinguish a guarantee
from a minimal explanation of a known outcome.
