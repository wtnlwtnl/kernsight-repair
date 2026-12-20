# Second implementation of the isolated-edit count

## Scope chosen during the first scan

The first scan is still running. We have seen progress counts for blobs
and for jobs in the union of both matching rules. We have not examined
the primary results, any case from this archive or any second-parser
output. This check augments the [original protocol](workflow-history.md).
It will not replace the first measurement or its denominator.

Independently re-read **both complete archives**, including negatives,
using Go's gzip, tar and CSV readers and go-yaml v3 in place of Python,
libyaml and PyYAML. Check the same literal byte prefilter, 2 MiB cap,
link identity and path restrictions. Reconstruct eligible job pairs
and isolated edits from scratch. Use typed node comparison up to
mapping order and discard just the step-level timeout field. Record
the primary denominator per repository, each affected file and job by
digest, the outer limit, zero-based positions and both values. Use zero
for absence in the second encoding. Never run the workflows, write
unpacked paths or save raw commands, personal data or environment values.

Compare denominator totals and absolute discrepancies per repository.
Compare primary positive sets by full job/file-link identity and exact
value sequences, including differences in either direction. List and
check any discrepancies before interpreting agreement. This check does
not reimplement the weaker ID/name matcher, the byte check or provider
schema validity. Keep the prespecified four source comparisons in the
main protocol. No adjudicated label set is available. Shared design
and parser ancestry can preserve errors, and neither implementation
infers user intent, actual execution or behavioral equivalence.

## Reproduce

From the repository root after [extracting the first study](workflow-history.md),
with Go 1.25.7 and the Python research environment, run

~~~sh
mkdir -p runs
(cd checks/workflows && go mod verify && go test . && go vet . && go build -trimpath -o ../../runs/workflowcheck .)
GOMAXPROCS=1 python scripts/workflow_validation.py --data data/workflows \
    --checker runs/workflowcheck --history runs/workflow-history
~~~

Use `--verify --out results/workflow-validation` to compare the new parse
against the archived one. To check just the comparison offline, without
loading either workflow archive or installing Go, run

~~~sh
python scripts/workflow_validation.py --out results/workflow-validation --verify
~~~

A matching per-project count is weaker than equality of the underlying set.
Positive records include both the full link identifier and the job digest.
Only those positives can be matched one by one. The data and projections
use the [same attribution](../results/workflow-history/NOTICE.md).
## Comparison

The [audit](../results/workflow-validation/study.json) agrees exactly
on all 867 transitions (file link, job, outer minutes, edited step
positions and limits before and after). Neither implementation has
a positive the other missed. Both report 1,086,665 eligible job
pairs across 6,699 repositories with zero sum of absolute differences
in repository counts.

There is a discrepancy one level earlier. The Go parser admits
455,375 linked workflow pairs before applying job eligibility.
Python admits 455,374. These totals alone cannot tell us whether
the differences cancel. A supplementary audit therefore compares
the actual set of file pairs and a separate digest of **every**
eligible job set at each link, ordered by job-key digest and including
the fixed outer limit. The original extractions remain unchanged.
