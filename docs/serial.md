# A joint guarantee when successive measurements interfere

A release engineer can run both old and installed versions on each
monitored request. Once an alarm fires, there is a second problem.
For example, a costly first execution may warm the cache. The answer
may depend on the order used to test a rollback. We want a single
procedure with a guarantee covering **both** a false alarm and an
incorrect timing assertion, with no stationarity or independence of
successive rows in the rollback trial.

Combine the pressure vote of the [paired monitor](shadow.md) with
the [common-coin order test](order-game.md). This changes the detection
boundary, the confirmation design and the timing *target*. It does
not extend the probability claim about future iid requests. The new
procedure uses the nominal target only. It is an optional local mode.

## One interrupted run of high measurements

Freeze 16 pre-release timings, then monitor at most 24 matched
requests. Compute a single vote per request. The live version must
exceed both one unit of pressure and the pressure on the old version
(see [formula and assumptions](shadow.md)). Flip a fresh independent
fair coin for slot assignment before each request. Let m in 0..24 be
the fixed number of unchanged requests after warmup. Up to that
point each vote must have probability at most one half conditional
on the past. Conditional invariance of both slot times to the current
assignment, with identical versions before the change, suffices.
Equal mean times do not imply this condition.

Signal on the first of either event.

* All eight most recent votes are one.
* At least ten of the eleven most recent votes are one.

Wait for the required number of observations in each event. Stop
the release at the first signal. Do not restart. An invalid result
vetoes the recommendation. The guarantee counts any early signal
even if it leads to no attempt. A signal through m is early.

Why 8 and 11? The following probabilities are exact under fair votes.
Columns refer to crossing anywhere by the 24th input.

|Required pattern|Probability|
|---|---:|
|Seven in a row|0.07323|
|Nine of ten|0.06621|
|Eight in a row|0.03499|
|Ten of eleven|0.03489|
|Either of the last two|0.04960|
|Also require detection by eleven of thirteen|0.06672|

For each position, keep the last ten bits of surviving prefixes and
count continuations after either bit. Drop a prefix as soon as a
pattern appears. An unchanged machine with the first slot always
high and the second low realizes fair votes. Thus a vote-based
detector guaranteeing a signal by the end of **any** perfect block
of length seven, or separately any block of length ten with at most
one interruption, would have to exceed 5%. A shorter deadline of
either kind implies the corresponding guarantee too. Our rule
attains both smallest feasible delays simultaneously with the
repair test below. This is a statement about these two worst-case
requirements. It does not minimize average delay.

Changing this target matters. A detector optimized to allow two
interruptions might drop one of those guarantees. With twelve iid
post-change votes of probability 0.8, starting without preceding
ones, crossing probability rises from 0.30199 for eight consecutive
ones to 0.41366 under the combined rule. Most changes can still be
missed in this model.

## What is tested on a disposable copy?

At a timely alarm use three new requests to freeze the conditional
repair. Use at most three candidate edits. For two candidates
the pilot costs 12 executions, for three it costs 21. Allow one
or two edits in the default action. Require that every input be
run on the installation and all nonempty subsets of that action.
Use exactly 52 more executions in either case. This excludes warmup,
monitoring, preparing variants and separate behavior checks.

For each confirmation input freeze the template order, then flip
one fresh hidden fair bit to either retain it or reverse the entire
list. Execution may depend on this assignment and on any past.
At the state reached just before each new bit, potential results
under both choices must be specified independently of that bit.
The same bit applies to all conditions on this request. One order
is observed. We sum its votes and those of the unobserved order at
each **realized** history. These are not the two traces obtained by
running an entirely different sequence of assignments. Each
required hit or miss must have a strict majority over these 2n
potential votes. The stronger assertion requires a strict majority
on the n unobserved votes alone as well.

For an illustration, in a [real local run](../examples/lab/serial.json)
the pair of indexes met all deadlines 12 of 13 times. Keeping just
the order index missed the job target only four times. The other
single index missed all thirteen. A constant two-index proposal
needed at least 11 votes on **each** condition. It was rejected.

### Counting the necessary conditions

There is one condition with a single edit. A pair without
exceptions requires three. Multiple maximal exceptions using the
same singleton cannot survive confirmation with k > 2n/3. The
two [overlapping hit sets](structure.md) would preclude enough
misses on their union. We can reject this shape immediately.

With one maximal exception M, there are d−|M| minimal sets forcing
the pair, one per stage outside M. With two, M and N, the number is

    d − |M ∪ N| + |M \ N| |N \ M|.

A minimal force either has a stage outside both, or one in each
difference. Count one hit of the default, one hit per maximal
exception and two misses per force. Call the result B. This
formula needs neither the 2^d choices nor the list of forces.
The vote counter uses the earlier [intersection search](structure.md).


### The schedule

Let t count monitored inputs from 1, after warmup. For a single
edit take 26 confirmation requests. Always require k=19 observed
votes to make the first assertion. Use the table's m* for the
stronger one. For a pair take 13 requests and require all 13 for
the stronger assertion. The table gives the first cutoff k. An
observed invalid result does not establish a timing miss. Veto
any returned action with a failed output check. Use no other
timing rule on these data to select a more attractive report.

|t|Single m*|Pair k=11|Pair k=12 if not already 11|Otherwise|Conditional error envelope r(t)|
|---|---:|---|---|---|---:|
|8–15|22|B=3 or 4|B≤16|13|392/8192|
|16–18|22|B=3|B≤16|13|2535095/67108864|
|19–23|23|None|B≤8|13|1647524/67108864|
|24|24|None|B≤8|13|1346509/67108864|

Derive these prices using the [binary game](order-game.md).
The single-edit prices are the exact game values for the two
assertions together. For k=11 the three- and four-condition joint
numerators are 300 and 392 at denominator 8192. At k=12 take
groups of at most four conditions. Pad the last group by copying
a condition. Its exact worst error numerator is only **76**.
Every global error is an error on some group because the global
rule requires all observed conditions to pass. A union bound over
groups therefore costs at most 304 for B≤16 and 152 for B≤8.
At k=13 use the shared unanimity bound 64/8192 even for an
arbitrarily wide rule. The prices include both assertions at
once. No independence between groups or the two phases is used.
They apply conditionally on monitoring and selection.

## Why these prices fit

The alarm alone can use 0.04960, leaving less than 0.00040
under simple addition. Instead condition on the unchanged
prefix. For each length m charge one for an alarm in that
prefix. Otherwise append ones until the earliest possible
later alarm t and charge r(t), or zero if none fits by input
24. This dominates conditional loss for any subsequent
changes. The windows are monotone and the prices cannot
increase with t. Thus the charge is increasing in every
prefix vote. By coupling each subfair vote with a fresh fair
bit that dominates it, the expectation is bounded by its
expectation on fair prefixes.

The [exact calculation](../results/serial/proof.json)
maximizes over all 25 fixed m. The largest charge is
104019/2097152, attained at m=24. An independent backward
calculation uses the two child costs x0 and x1. Before the
change maximize over all subfair probabilities by taking
max(x0,(x0+x1)/2). Afterwards take max(x0,x1). A terminal
alarm costs one or its timing price and silence costs zero.
The answers agree at every m. This second calculation assumes
neither fair bits nor a suffix of ones is optimal.

If a price change is delayed one input at a time, the
envelope test fails at the following positions.

|Keep the preceding price also at|m|Upper charge|
|---|---:|---:|
|16|8|0.051571|
|19|11|0.050368|
|24|16|0.050900|

These are limitations of the proof with the given price
envelope. They are not lower bounds on the error of any
specific software workload. Nor have we optimized over
history-dependent allocations, alternative actions or horizons.

## Running and checking

The [standalone package](../examples/lab/README.md) includes
the observed refusal and can run an independent experiment.
The measurements in any run will vary.

~~~sh
python -I -S examples/kernsight-lab.zip sample --serial
python -I -S examples/kernsight-lab.zip lab --detector serial --save myrun.json
python -I -S examples/kernsight-lab.zip receipt myrun.json --opposite
python scripts/serial_proof.py --out results/serial --verify
python -m pytest tests/test_serial.py tests/test_serial_lab.py
~~~

A receipt checks consistency. It cannot verify that each choice
was fair or that the monitoring null held. This bound concerns
one release, before conditioning on any decision being issued.
It covers neither the chance of missing a slowdown nor the
accuracy of a cause ranking, a new request, a new process or
unseen behavior. The original iid and unpaired procedures and
their findings are unchanged.

