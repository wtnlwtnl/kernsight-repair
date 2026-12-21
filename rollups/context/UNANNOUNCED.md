# An audit of missing comparisons

21 December 2026 UTC, after collection and scoring. The primary archive
is locked. This is a separate check on ascertainment. We know the number
of candidate revisions obtained from the metadata. We do not yet know
the results of these lookups.

For each incomplete x86-64 event with at least one whole-merge increase,
consider members with a verified unrolled commit but no comparison notice
and no structured triage request. There are 912 such members across 101
of the 104 incomplete events. For each of the 101, sort these members by
the SHA-256 of the UTF-8 string formed by joining the study code
"ksr-availability-1", the decimal event number, the decimal member number
and the 40-character recorded version with single vertical bars. Choose
the smallest hash. This samples events evenly, with a single check in a
large or small stratum. It cannot prove that other members are missing.

Query the same public comparison view with the recorded parent and selected
member version, using instruction counts. Space these read-only lookups and
retain response hashes. The site returns an error status with a specific
message for an unknown end revision. Count it as absent only if the
diagnostic identifies the requested revision. Report other failures as
unresolved. Check the endpoint with an already observed comparison before
and after the audit. For unexpectedly present data, check the version and
PR identities, revision date, parent, support and direction as for the
primary archive. Retain any additional evidence separately. Do not use
a null lookup as a negative match, alter the primary sample, or infer
population prevalence from this check.
