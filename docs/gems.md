# Does one package need both parts of a library repair?

## Sampling rule before downloading the benchmark packages

The [CPython study](language.md) includes two streams prepared
from one input to exercise separate transports. A Ruby gem already
has this structure. An uncompressed tar contains a compressed
`data.tar.gz`. A reader first reads the actual outer members and
then passes the data member to a gzip tar reader. We use the bytes
just returned from the first stage as the input to the second.
There is no repacking or concatenating two workloads. This is
an experiment we designed for a public library operation, not
a claim about the implementation or requirements of RubyGems itself.

We know the CPython patch and its intended effect, have seen
progress including costs in the ongoing Python package study,
and know the image and partial downstream study results. We
have inspected the [download rankings](https://rubygems.org/stats)
and [API](https://guides.rubygems.org/rubygems-org-api/), downloaded
one Rails 5.2.0 archive to check availability, and examined the
format and some rows of a [public registry dump](https://rubygems.org/pages/data).
We have not chosen the package files, inspected their contents
or measured any gem. Use two disjoint groups, with no selection
or replacement based on observed times or outcomes.

1. Take the 100 most downloaded names in the **14 December 2026**
   weekly snapshot. Rank indexed names by aggregate downloads
   (version ID zero), descending, with name as a tie break.
   For each project take an indexed stable Ruby, x86_64-linux or
   x86_64-linux-gnu archive, preferring smallest registry position.
   At the same position prefer GNU, then plain Linux, then Ruby.
   Break further ties by higher version row ID. Retain missing
   and excluded names in the denominator. Compare membership to
   the ten current ranking pages downloaded before this protocol.
2. Repeat on ten other names by the same popularity order in
   each of six doubling size bands, from 256 KiB through 16 MiB.
   A band includes its lower endpoint and excludes its upper
   endpoint. The secondary group deliberately overrepresents
   larger distributions. It is a test across sizes, not a
   prevalence estimate for popular packages.
3. Accept only an archive with a pinned SHA-256 and size up
   to 16 MiB. Never install, import or execute code from a gem.
   Read each archive as a sequence of regular files in memory.
   Reject pathologies, ambiguous or absent data members and
   invalid streams. Limit each inner file to 32 MiB and the
   decompressed tar to 128 MiB. Check ordered names, lengths
   and content digests of **both stages** against a separate
   seekable reference. Report all exclusions. No substitutions.
4. The public dump is used as compressed text. Do not load it
   into a database, execute SQL, query user fields or use
   package descriptions as instructions. Preserve metadata
   sufficient to reproduce selection, without package contents.

## Purpose and prespecified contrasts

The specific question is whether choosing rollback scope after
a timed run can retain a change that would otherwise be lost.
The primary contrast on the top 100 counts complete reports
supported in both fresh assessment orders at nominal limits,
comparing the [serial procedure with a range](order-range.md)
against keeping the same pilot default at every deadline
selection. Count silence and failure to nominate in the
denominator. Repeat on the size bands separately. Also compare
against a single switch. The source and intervention are known.
No package is a new independent CPython bug.

Record the first paired alarm, which of the two stages is
ranked first, actual selective confirmation cost, reports
and post-confirmation support. Also record cases where a
smaller intervention fails, no action saves enough time
or the library patch could have been reduced in hindsight.
A change of target cannot create a nomination after rejection.
