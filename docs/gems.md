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
## Release and execution sequence fixed before measurements

We have now selected the 160 names and checked metadata. Combined
downloads are a project ranking, not an estimate of the number
of users of each particular archive. The web and snapshot lists
agree on the 100 names. Some selected packages contain many small
files and some are large single binaries. Code is never loaded
from the tested package. Use the same CPython 3.8 development build
and sandbox as the [upstream experiment](language.md). Driver
setup and reference checking are outside the timing interval.

### Actual library edits

Keep the no-size `_Stream.read` correction A in all versions.
The reference is the upstream fix ABC. At a hidden transition
remove just the two performance changes, leaving A. This simulates
a regression using real edits in the same upstream patch. It
is not a failure witnessed on a production rollout. Action 1
restores the raw reader C, action 2 the decompressing loop B.
Action 3 restores both and equals the patched upstream module.
The operating system and all other interpreter files stay fixed.
Keep the separate upstream regression-suite gate. Passing the gate
cannot show that a smaller version is safe for every caller.

In a fresh process open the original bytes via `tarfile.open`
with mode `r|`. Consume every regular file by calling
`extractfile(member).read()` once. Then open the returned
`data.tar.gz` bytes with mode `r|gz` and repeat. Use default
buffering. The first step calls the raw reader. The second can
use both paths. Stage times include stream parsing and building
the in-memory list of names and contents. Outside these timings
check the ordered records of **every** file. The application is
a model of a distribution inventory operation. Its two steps,
two candidate edits and data dependency have a direct source
interpretation. Measured times do not include network or disk
latency or content hashing.

### Single-use experiment

* Shuffle releases with public seed 80202026. For every fifth
  input within each of the seven groups add a separate sham.
  Change after a uniform 4 to 12 monitored inputs. Include
  every group member and count exclusions before any timing.
* Take 16 reference invocations and then **actually stop** on
  the first paired signal (eight in a row or ten in eleven)
  or at 24 pairs. No other alarm gets a second chance. Create a
  fresh process for each invocation. Rebuild no software between
  slots. A new fair bit from the operating system assigns the
  live slot on every pair. Count an alarm before the change as
  a failure and terminate that attempt. No proposals for an
  unchanged control, a premature signal or silence.
* At a timely alarm rank the stages by the original two-row
  projection on live times. Map outer to C and inner to B as a
  heuristic. Use all four bindings on three new requests, in a
  random order, to choose a proposal. Require the usual strict
  20% saving and deadlines at 1.5 times reference. Set all
  deadlines at the anchor. Keep the pilot, costs and common
  confirmation procedure of the [serial test](serial.md).
  A pilot costs 12 executions. For a singleton use just two
  bindings on 26 requests, for a pair four on 13 requests.
  A fresh fair bit selects a control-first template or its
  reversal on each request. Randomize the remainder within
  the template independently of that bit. The nominal cutoffs
  and radius are those of the [range protocol](order-range.md).
  These are the primary decisions. Compare fixed and one-switch
  mappings from the same pilot at their own applicable cutoffs.
  If a mapping is structurally impossible before confirmation,
  do not charge it for data collected only for other mappings.
* Separately and after all decisions, on **every eligible
  non-sham archive** including those with no recommendation,
  take 20 new four-version trials in both orders. Use a fresh
  random template per trial and randomize which of the two
  orders goes first. Assess all recommendations at nominal and
  at the reported endpoint with the same separate and joint
  criteria respectively as in the paired image study. Assess
  each ordering separately and require both. Repeated trials
  concern repeatability on the same input. There is no held-out
  package or unseen caller behind such a claim.
* Cap each invocation at 120 seconds. Log an error, invalid
  output or timeout, stop the affected experiment and never
  substitute another archive, extrapolate a missing time or
  treat failure as evidence of a timing miss. Assessment
  failure does not retract an already issued decision.

### Diagnostics

Compare all targets against always restoring both edits. Report
how often the full patch is fast enough and whether a smaller
intervention also meets the limits. Report after-the-fact
support for any possible full mapping. These counts are not
outcomes from a decision procedure. In addition to the paired
comparison record cases needing different actions across the
four deadline choices. Separate issuance, support, and support
through five percentage points after the decision.

Which single edit should be tried first? At timely signals compare
the projected first rank against the longer live stage, source
order (B first) and the larger sum of squared member sizes
(outer to C, inner to B, breaking ties by outer). Squared sizes
are a proxy for repeated concatenation of growing buffers, not a
model of actual allocation time. Count all-stage and job-only
singletons supported on both assessment orders. Check whether the
first predicted edit gives the larger median saving over the
40 trials when considering singletons only. A timing difference
between these two actions is not an independent root-cause label.
## Data and reproduction

The pinned [registry file](https://s3-us-west-2.amazonaws.com/rubygems-dumps/production/public_postgresql/2026.12.14.21.21.01/public_postgresql.tar)
is 715,342,848 bytes. The manifest records its checksum as well
as each archive's checksum, size, name, release, platform, project
rank and cumulative downloads. The parser checks that checksum,
reads the compressed SQL as text and projects the counts and
package identifiers. It reads 2,060,295 version rows and ranks
199,887 indexed projects. No registry dump, descriptions, gem
contents or per-member file names are redistributed.

All selected packages passed preflight. The top 100 had a combined
size of 17,324,544 bytes. Their 330 outer files contained payloads
with 7,735 regular inner entries. The 60 additional files totaled
231,492,096 bytes. They contained 186 outer and 44,991 inner
entries. Some unrelated project names can distribute the same
dependency. The two largest inner files were both associated
with rdkafka packages. Inputs are workloads, not independent defects.

To check the registry selection and preflight, download
`public_postgresql.tar` to the working directory for the optional
first command. Then use the checksum-pinned files. A Python
environment as in [the language trial](language.md) is required
for the actual measurement and upstream test gates. The toy tests
and archived replay need no C build.

~~~sh
python -I -S scripts/gem_registry.py public_postgresql.tar --verify
python scripts/gem_data.py --fetch
python -m pytest tests/test_gems.py tests/test_live_serial.py
OMP_NUM_THREADS=1 taskset -c 2 python scripts/sandbox_series.py scripts/gem_trial.py
python scripts/gem_study.py
~~~

The controller commits the bit and template before the first
process in the block. A resume replays the journal before any
new timings. A block interrupted after assignment is censored.
A partially written journal line is rejected. The evidence records
the bits used. The replay cannot verify their physical randomness.
For a quick replay without the original packages use the archived
language study as well as the new study.

~~~sh
python scripts/gem_study.py --out results/gems --language results/language --verify
~~~
