# Beyond the first match in performance regression triage

**Evidence from common-parent builds of the Rust compiler**

[Article PDF](main.pdf) · [Editable sources](editable.zip) ·
[Analysis and data](https://github.com/wtnlwtnl/kernsight-repair/tree/research/rust-rollups/rollups)

The paper follows a Rust performance alert from a bundled merge to
possible source edits. It separates what the public comparisons show
from what happened when the code was actually changed. The first
three questions concern coverage, sensitivity and stopping. The last
two concern diagnosis and tests of potential repairs.

For a short reading path, start with the example in the introduction.
Read the five answers in order, then revisit the comparison behind
the one that matters to you. In the measurement checks, 31 positive
rollups each supply one input. In the repair evaluation, 31 different
inputs all come from a single rollup. The methods and calculations
needed to distinguish them are included here.

## Reading and editing

The master file is `main.tex`. The electronic copy centers the journal's
unchanged type area on a 155 by 235 mm page. For the default A4 PDF set
`\readingcopyfalse` in place of `\readingcopytrue` near the top of the master.
The two modes use the same font sizes, figure dimensions and text area. The numerical inputs in `numbers.tex`
and `experiments.tex` come from the study tables. The comments identify their sources.
All numeric results in the article tables and a growing set of estimates
in the text use these inputs. The command `\rv{gain}` reads one of these
values. The full reproduction
checks that the file matches fresh computations. No data analysis is
required to compile this copy. Each section is a separate input in the
same directory. Figure files are vector PDFs. The BibTeX database is
`rollups.bib` and the compiled bibliography is `main.bbl`. The source
archive has a flat layout. It excludes data, compiler binaries, the
publisher's class files and auxiliary TeX logs. Figure regeneration is
documented in [the replication guide](https://github.com/wtnlwtnl/kernsight-repair/blob/research/rust-rollups/rollups/REPRODUCE.md).

We use the small extended `svjour3` style and `spbasic` author-year
bibliography linked by [Empirical Software Engineering](https://link.springer.com/journal/10664/submission-guidelines).
This is a research manuscript. It has no author byline or publication
status. Before submission the authors must provide their names, affiliations,
corresponding address, applicable funding and competing interests,
contributions and any other statements required by the journal.

## Rebuilding

Use Python 3.11 or later with a TeX Live installation including pdfLaTeX,
BibTeX, the recommended fonts and LaTeX extras. From this directory run

```sh
python build.py --output ../paper-build
```

This downloads [Springer's macro package](https://media.springer.com/full/springer-instructions-for-authors-assets/zip/468198_LaTeX_DL_468198_01072021.zip)
and checks its SHA-256 value before using three files in a temporary
directory. For an offline build use `--kit /path/to/original.zip`.
Use `--editable` to regenerate the source archive as well. If the publisher
updates its package, inspect the new version before changing the digest.

For a manual build put `svjour3.cls`, `svglov3.clo` and `spbasic.bst` from
the original package beside `main.tex`. Compile with `pdflatex main`,
`bibtex main` and run `pdflatex main` until the cross-references settle.
Use `main.tex` as the root document on an online LaTeX editor. The
build script and this guide are for replication and need not be uploaded
to a journal submission system.
