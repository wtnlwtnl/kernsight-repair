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
