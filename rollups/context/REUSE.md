# Can the decision survive a change of target workloads?

22 December 2026 UTC. Exploratory analysis after reading the results
for [time horizons](../SEGMENTATION.md), [summary decisions](GAIN.md),
[ordering](ORDER.md), [margin checks](MARGINS.md) and the
[repetitions](../replication/README.md). We already know the broad
marginal results and several examples, including #165244 and #165760.
We have not yet tabulated the reuse costs.

## Question and information

Fix the service member flags. Let D be the original whole-merge
increase flags and H_i the matching subset for PR i. A reader may later
care only about a subset S of D, for example the flags still supported
by two change point procedures. Use

    G(S) = |S ∩ (union of H_i)| − max_i |S ∩ H_i|.

Set G of the empty set to zero. At every stage the roster, summary
bounds and information in a detail are the same as in the main
[inspection experiment](GAIN.md). One detail reveals all the PR's
matches on D, even when the current question concerns fewer keys.
Use separate primary and secondary upper bounds and the same path
tie break. Assume no undercount. Keep the full table sealed except
for the rows opened, for scoring and for the retrospective minimum.
Never reuse an answer across changes to the parent, versions,
measurement rule or the member matches themselves.

## Two related but different decisions

1. A change of target actually observed in the study. On all 73
   complete panels take the service flags supported by both BinSeg and
   PELT at W after fitting the 24 pre-merge positions and five positions
   beginning with W. Switch to 20 positions with the same common
   support (including transitions to and from the empty set). Use the
   original two counts, never counts refitted on the subset. Check the
   binary decision G(S) > 0 in descending displayed total as in the
   original study. First solve on the five-position task. Upon switching,
   reuse every detail already open and its full contents. Report
   transitions, whether the sign would be wrong if simply carried over,
   whether the previous details suffice to **recompute** the verdict and
   how many more would be needed. Compare to solving each from scratch.
   Keep the two fits together within a rollup. The menus reflect
   retrospective fits. This replay does not require that member results
   were already visible after five observations or that a developer
   actually used those fits.
2. Unknown future choices. Find when we can recover G(S) for **every**
   subset of D without opening another detail. A correct yes/no answer
   for D alone can fall short. Test whether the yes/no, exact-count
   and union stops for D would be reusable. Compare a procedure below,
   all nonzero or unknown summaries, and the minimum set of details
   with hindsight. Use the main 73 and, separately, the later six
   complete panels. Count detail reads. Also report how many fixed-target
   decisions already suffice for all subsets. Do not charge an extra
   query for a detail previously read. The universal task is stronger
   than the two historical questions and could cost much more.

## Proposed check and order

For every completion, G(S) equals the fewest keys that must be removed
from S to make one member cover all attainable matches on the remainder.
Thus knowing the sign on **every** subset determines the exact amount
on every subset. The original binary test suffices whenever it proves
G(D) = 0. Otherwise, consider the completion with all pending rows empty.
Once this completion has positive gain, a proposed reusable stopping
condition is that **every allowable hit set of each unread row is a
subset of some opened row**. The opened row may differ by hit set.
Look for a counterexample among sets that contain at least one key
outside every opened row while respecting both category bounds.
Test this condition and the minimum below against direct enumeration.

Use descending displayed total to settle the binary question for D,
then, for a positive verdict, open eligible rows in decreasing capacity
to add unseen keys until the union is settled. Finally open rows that
can still contain a counterexample, by displayed total, until none
remains. Compare with starting directly with the union and with using
displayed total throughout. For the last order, once the sign is known
positive, skip only rows that can no longer give a counterexample.
Use the binary minimum when G(D) = 0. When positive, start with all
rows whose bounds permit a set that is contained in no true row, then
add one representative of each distinct inclusion-maximal true row not
yet represented. Report differences with the hindsight minima and
check on small cases by exploring all possible subsets of details and
all completions. The aim is to characterize the stronger decision,
without a claim of online optimality.

## Simplicity check added after the first replay

After seeing the staged count of 154 and the exact amount for D already
sufficing in 71 of the 73 complete panels, we fixed three cheaper-to-code
alternatives for comparison. All start by settling the binary question in
the same order, using the same counts and early stop at zero.

1. If positive, open every remaining nonzero or unknown summary.
2. If positive, finish the union in the same order as the staged policy.
   Then read all remaining rows with total capacity of at least two
   under the original category limits truncated to D. Empty rows and
   individual keys cannot affect G on any subset once the union is
   known.
3. As in 2, but also skip a row if **one** opened row contains the
   complete set of keys the row could individually match. Update this
   condition after every step in descending displayed total. This bound
   ignores how category caps constrain combinations within that set.

All three are sufficient. Compare costs, surplus over the sharp minimum
and where the exact test helps. Report a tie if there is one. This
comparison cannot establish how well any order would work on a
different workload distribution.
