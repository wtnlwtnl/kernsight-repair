# When should search be allowed outside the proposed changes?

A constant remedy cannot adapt to a dropped deadline. It measures
what is gained over keeping the original action, but a maintainer
might already know to simplify a rollback. This study adds explicit
adaptive alternatives. We designed it after seeing the three historical
runs, linked jobs, Chinook, DuckDB, both SQLite follow-ups and a
worked example. We have seen progress counts and durations, **no
outcomes**, for Sakila and Polars. The comparison here uses the
already defined dense assessments. It changes no live trial, score,
decision or pilot. These are comparisons between approaches we define,
not attributed to earlier authors.

## A fixed common simulation

Use the exact detector, ordering, pilot, functional checks, goals and
held panels in the [conditional rule study](deadlines.md). Start with
the ordered list of six possible actions on the three highest-ranked
edits. For a given mask J call an action pilot-eligible if it has
valid outputs on all three inputs, at least two hits, and at least
two valid misses by each nonempty proper subset, for that J. All
actions share the three pilot inputs. Let S be the first such action
with every deadline. With no S, abstain. Action order is by size and
then lexicographic in rank. The job target always remains in force.

1. **Fixed** holds S, for calibration against the earlier result.
2. **One switch** takes the first pilot-eligible singleton of S at
   no deadlines. Among stages without which this singleton is timely
   most often on the pilot, choose the lowest stage number in a tie.
   Use that singleton whenever that stage is unprotected and S otherwise.
   With no such singleton or if S is already a singleton, keep S.
   This always produces a rule, even if the pilot would have failed
   some intermediate deadlines. Still test every assignment.
3. **Restricted enumeration** asks for each J separately for the
   first pilot-eligible subset of S (including S). This is a direct
   alternative to pruning redundant cases. It can choose a higher
   ranked action even when a lower ranked action covers a larger
   set of deadlines. A missing answer for any J prevents a complete
   report.
4. **Open enumeration** uses the same procedure but allows any of the
   six actions, even outside S. It can substitute one pair for another,
   or trade singletons. Confirm only the union of recommended actions,
   their nonempty subsets and the control. This can require more arms
   and fewer fresh requests. It may also find different answers with
   better support. A missing answer again prevents a report.
5. **Boundary rule** uses the maximal intersections and labels in the
   earlier study.

Only the nominal numerical requirements are compared. Confirm the
entire frozen assignment as one conjunction with an output veto on
every recommended action. There is no division of the 5% test level
across the assignments, regardless of the candidate generator. Charge
one complete confirmation schedule common to all assignments, using
the same binomial power objective and budget of 80 including 21 pilot
executions. The 2 to 7 bindings require respectively 26, 18, 13,
11, 8 or 8 fresh requests, with cutoffs 18, 13, 10, 9, 7 or 7.
Verification on large panels is a replay, with no claim that physically
dropping bindings leaves measurements unchanged.

Use the first n post-pilot requests of the dense panels. For the
historical routines use exactly the earlier 13 and 26 schedules.
For n below 13 use the first n of the 13. For n=18 insert the final
five inputs of the middle ten just before the final ten of the
13 schedule. This makes shorter panels subsets of longer panels.
All methods use identical observations when testing the same set of
arms. As a diagnostic, compare all five on the same eight-input
confirmation window and seven-vote cutoff irrespective of cost.

## Outcomes

The primary population is the 960 unshifted Sakila transitions. Count
all and supported complete answers, gains and losses against the
boundary rule, total cost and the number of actually distinct rules
on the same pilots. Use the same evaluation for discovery, repeat,
one-call, Chinook and the DuckDB dense panel as secondary populations.
Show results across changed jobs and report shams where available.
Do not turn an equality of decisions into a performance gain.

For Polars only the required bindings of S were actually executed
for confirmation. Compare the fixed, one-switch, restricted and
boundary rules on those data for the frozen groups. Include the
eight-input check. Give **no** outcome to open enumeration there,
even if some decisions happen to use the same subset. Never use
the assessment panel to fill a missing measurement. Keep that
panel for the independent availability calculations already fixed
in the [engine protocol](engine-change.md).

For the secondary Polars **pairs** the two available candidates
give only three options. Keep their physical 12-execution pilot
and 12-of-16 confirmation, and the same seven-of-eight diagnostic.
All primary comparisons have three candidates.

## Exploratory comparisons

The jobs are counted once per deployment. Entries give supported
complete answers with the normal budget and, after the slash, on
the same eight confirmations. Held inputs are unchanged.

|Series|N|Fixed|One switch|Restricted|Open|Boundary|
|---|---:|---:|---:|---:|---:|---:|
|Discovery|336|115 / 92|156 / 118|156 / 121|156 / 121|156 / 121|
|Repeat|336|129 / 115|169 / 145|179 / 150|179 / 150|179 / 150|
|One call|336|104 / 89|152 / 126|152 / 127|152 / 127|152 / 127|
|Chinook|512|6 / 3|7 / 3|7 / 3|7 / 3|7 / 3|
|DuckDB|56|2 / 1|2 / 1|2 / 1|2 / 1|2 / 1|

* The boundary rule and one switch made different supported
  decisions on ten, twelve and two historical releases respectively.
  Gains/losses for the boundary rule were 5/5, 11/1 and 1/1. The
  first and third totals tie despite different survivors. On the
  repeat the two procedures reported 183 and 173 complete rules,
  respectively. Both had four unsupported returns.
* Relative to the boundary rule, restricted enumeration made only
  one different pilot assignment over the three historical series.
  Open enumeration made one, two and zero different assignments,
  with only two substitutions outside S across all three studies.
  Neither changed which releases had supported complete answers.
  In these small jobs these alternatives are competitive. The
  boundary representation primarily saves enumeration and states
  which constraints change the answer. It does not claim to
  maximize the number of accepted jobs.
* Neither enumeration approach changed the results on Chinook
  or DuckDB. None of the historical stress and control deployments
  or Chinook controls received a complete report. The one
  previously noted DuckDB sham did, with all policies.

[Implementation](../kernsight/policy_controls.py) ·
[Summary and compressed pilot mappings](../results/policies/)

~~~bash
python scripts/policy_study.py --source discovery --out results/policies --verify
~~~
## Polars

On the primary 455, none of the four measurable policies returned a
complete decision. One switch produced one different pilot assignment
from the boundary rule, fixed gave 13 differences, restricted enumeration
none. The 105 original-scale pairs gave one complete decision supported,
larger pairs none and later pairs two supported under the boundary rule.
No open enumeration was scored on any of these jobs. See
[the measurement and its limitations](engine-change.md) and
[all comparator counts](../results/policies/engine.json).

## Sakila

On 960 standard transitions, of 124 proposed rules, the fixed, switch,
restricted and open pilots differed from the boundary mapping in 46,
15, zero and zero cases respectively. The switch and both enumeration
procedures matched all 37 supported complete decisions out of 39 issued
by the boundary approach. The fixed rule yielded 33 supported decisions
out of 35. On eight-request confirmation the corresponding totals with
support were 27 and 25. No outside actions entered the enumerated
comparison. Consult [the complete pairing table](../results/policies/paths.json)
for secondary strata. The absence of a benefit over the one-switch
alternative here is evidence against a general claim of higher yield.
