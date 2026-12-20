# Quiet requests, stopping times and the error of a complete repair claim

See [the method and scope](neutral.md), [the one-release model](serial.md),
[the order game](order-game.md) and [the range guarantee](order-range-proof.md).
We give both a counterexample to immediate reporting and a finite certificate
for the revised rule. All timing votes below respect the same three-stage
job contract. No fitted or simulated probabilities enter the certificate.

## Statement

Use 16 reference readings. Match one old and one live job per request
for at most 24 requests, stopping once. Fix an unknown number of unchanged
requests m in 0..24. For each t up to m, conditional on the previous
history, assume that the probability of + is no larger than that of −.
There is no constraint on the chance of an idle pair, even after
conditioning on prior signs, timings, calls and order bits. This is
stronger than bounding the + chance alone. For example a fair choice
between + and idle at every unchanged request satisfies the latter but
the eighth informative sign is always positive whenever it occurs.

Require the assumptions of the chosen serial confirmation procedure
throughout, in particular a fixed template and potential outcomes in
both orders before each independent fair orientation, and fresh
confirmation inputs after nomination. A false timing assertion concerns
the actual history up to each request, including both potential
responses there. It does not concern the distribution of future
jobs. For any **one** prespecified procedure (nominal, range, or
priority), the revised detector gives

~~~text
Pr(first alarm by m OR any false timing assertion after m)
    <= 104019 / 2097152 = 0.04960012435913...
~~~

The binary detector attains this ceiling under an unchanged stream
of fair informative signs through request 24. So does the revised
detector in this setting. The bound is sharp across m. Deleting idle
observations and always reporting immediately can exceed 0.05 even for
the nominal procedure. A time-by-time bound for the risk of a later
confirmation does not by itself imply the joint guarantee.

## A physical witness against immediate release

Use m=8. Give each pre-change request a fair independent orientation.
A slot triple of (300,300,300) opposite (100,100,100), with warm durations
(100,100,100), produces a fair sign. Continue until the first plus
that follows any minus and give two (100,100,100) slots for each
remaining unchanged request. Those two readings are fixed before the
next random assignment. After m let the live version always be slow
in both orders, producing plus signs. Equal stage scores rank the first
two stages first. Using only the retained observations, the 256
equiprobable length-eight bit strings have the following consequences.

* Eight pluses trigger one early alarm.
* Eight strings consist of a (possibly empty) run of pluses followed
  only by minuses. We ignore their contribution to the lower bound.
* All other 247 strings end their informative prefix with a plus.
  The retained sequence must cross by request 15, because seven
  further pluses suffice. None could have crossed by position 8.

On each of these 247 histories the following timing schedule can be
used. The deadlines are 150 per stage and 450 overall. The pilot
uses control (300,300,300), A (170,100,100), B identical to control
and AB (100,100,100) on each of three inputs. If all seven bindings
are measured, make the extra three as slow as control. The four-binding
pilot suffices. The rule uses AB by default and A when the first stage
is unprotected. It needs four columns and eleven successes out of
thirteen per column for an average claim at these alarm times.

The columns in order are a hit for AB at 111, a hit for A at 110,
a miss for B at 001, and a miss for A at 001, with low bit the first
stage. For any desired vector (u,v,w,z) of these four votes assign

~~~text
control   (300, 300, 300)
AB        (170 - 70u, 100, 100)
A         (100 + 70z, 170 - 70v, 100)
B         (100 + 70w, 100, 100)
~~~

All responses are valid. Each repair sums to at most 440, so all
pass the job limit and the strict savings requirement. Only the local
deadlines distinguish the votes. Thus all 16 vectors are possible in
each orientation independently on the current history.

Decode [the witness](../results/neutral/tree.hex) as 8,191 bytes
numbered from one. At node i, set the two potential response vectors
to the low and high nibbles respectively, using the first column
as the low bit. Draw b only after fixing both vectors and go to
2i+b. Each path uses one common bit across **all** columns per row.
For every path that passes all four observed counts, at least one
column has at most 13 successes over the 26 possible outcomes on
that path. Direct traversal gives 392 such paths and 7,800 rejections,
with no correct report. The tests also reconstruct all 392 actual
timing schedules and pass them through the public confirmation code.
The stronger opposite-order claim is unnecessary. Independent
confirmation bits therefore give a lower bound of

~~~text
1/256 + (247/256)(392/8192) = 13127/262144 = 0.05007553...
~~~

The tree was found by the order game. Its *validity* needs only the
printed vote construction and direct traversal. No optimality of
the search, calibration argument or extrapolation is needed. The
counterexample uses arbitrary history dependence of timing responses.
It is a mathematical construction, not a measured false-alarm frequency.

## Finite bound for the revised alarm

An eight-run or ten-of-eleven crossing in the binary stream implies
that the informative stream has already crossed. An eight-run is
unchanged by deletion. In a ten-of-eleven window, either nothing
is deleted or the window becomes a run of at least ten. The reverse
need not hold. The revised detector always releases a binary crossing
immediately. A signed-only crossing is released immediately except
at 14, 15, 22 and 23. In a gap it remains pending until the next
allowed request unless the binary detector stops first. Thus it is
never later on the same inputs. This is an ordering of stopping
times, not an ordering of their accuracy.

Before crossing, represent each stream by the current positive run
a and the preceding run b separated by one nonpositive observation.
A new nonpositive observation changes the pair to (0,a). A plus
crosses exactly when a=7 or a+b is at least 9, and otherwise changes
the pair to (a+1,b). An idle observation does nothing to the
informative state. A pending flag replaces that state after crossing.
The next-state function includes immediate binary release and the
calendar release of a pending crossing.

For fixed m let V(t,s) bound error from the state just before request
t. Set the value of no alarm through 24 to zero. For each possible
sign x let D(x) be the value of the successor V(t+1,s') unless the
method releases now. In that case set D(x) to one for t <= m, and to
the appropriate conditional confirmation bound at **t** for t > m.
That bound applies even given the pilot and choice of action. Hence
the following recursion holds by backward induction.

~~~text
after m     V(t,s) = max{D(+), D(−), D(idle)}
through m   V(t,s) = max{D(−), D(idle), (D(+) + D(−))/2}
~~~

For the second line the allowable conditional distributions have
exactly three vertices, point mass on minus, point mass on idle and
the fair informative coin. A linear function takes its maximum at
a vertex. No independence between requests is used. The maximum
over the 25 choices of m bounds the event claimed above.

|Prespecified procedure|Immediate ceiling|Revised maximum|Worst m for revised|
|---|---:|---:|---:|
|Nominal|5.145282%|4.960012%|24|
|Range|5.289234%|4.960012%|24|
|Priority|5.314977%|4.960012%|24|

The immediate entries are upper bounds. Only the construction above
shows that immediate release actually violates the target. Removing
the postponement at 14, 15, 22 or 23 alone raises the priority ceiling
to 5.123622%, 5.314977%, 5.007318% or 5.087603% respectively.
This does not prove that no other calendar or charge could work.

## Intermittent changes

The table starts with empty histories and 12 post-change inputs.
Each row assumes independent signs with fixed probabilities. A forward
pass carries integer mass over all states with denominator 10 to the
power of elapsed requests. The corrected and immediate signed rules
coincide through 12. These are exact model calculations rounded to
percentages, separate from the measured replays.

|Plus|Minus|Idle|Binary by 12|Revised by 12|
|---:|---:|---:|---:|---:|
|1|0|0|100%|100%|
|0.8|0.2|0|41.37%|41.37%|
|0.8|0|0.2|41.37%|92.74%|
|0.6|0|0.4|5.91%|43.82%|
|0.6|0.2|0.2|5.91%|15.51%|
|0.5|0.5|0|1.51%|1.51%|

## Independent reproduction

The Python implementation uses 753 pairs of states. A C++17 checker
independently keeps the last ten actual votes per stream (178,862
states) and uses a fixed integer price table. The 325 values consist
of three procedures by three calendars, plus the four omissions, each
computed for 25 prefix lengths. They agree exactly. The checker also
reads the explicit order tree. The normal offline audit compares its
archived values, so a compiler is optional for that audit.

~~~sh
python scripts/neutral_proof.py --out results/neutral --verify
python scripts/neutral_tree.py --out results/neutral --verify
python -m pytest tests/test_neutral.py
g++ -std=c++17 -Wall -Wextra -Werror -O3 scripts/neutral_check.cpp -o runs/neutral-check
runs/neutral-check results/neutral/tree.hex > runs/literal.txt
python scripts/neutral_audit.py --source runs/literal.txt --out results/neutral --verify
~~~
