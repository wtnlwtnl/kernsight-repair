# Which Deadlines Require a Second Rollback?

This is an editing copy. It contains the manuscript and supplement,
bibliography, vector plots and the table rows used in both documents.
It requires no Python, external data files or model. The full research
artifact is separate. Its paths are given in the supplement.

## Editing

With an editor that supports a full TeX Live installation, import the
ZIP as one project. Select pdfLaTeX and choose `main.tex` for the paper
or `supplement.tex` for the experimental companion. Keep the two builds
separate. The main paper uses BibTeX. Use the IEEEtran class and
bibliography style supplied with TeX Live. A minimal installation may
need the IEEEtran, Latin Modern, titlesec and other LaTeX packages.

With latexmk on a local machine, run each command from this directory.

~~~sh
latexmk -pdf -no-shell-escape main.tex
latexmk -pdf -no-shell-escape supplement.tex
~~~

Alternatively run pdflatex once on main.tex, bibtex once on main,
and pdflatex twice more on main.tex. Run pdflatex three times on
supplement.tex so the contents page settles. The compiled PDFs use
US Letter. Check the end of the main text and placement of floats
after every change. Do not use the supplementary material to extend
the paper's page limit.

The plots are standalone vector PDFs. Table rows are separate TeX
fragments. To revise an experiment, regenerate its numbers and plots
from the main artifact before creating a new editing copy. Do not
type over a value in an exported table.

## Source credits

The bibliography and individual sections identify the underlying
studies. In particular, the lrzip data illustrated in cube.pdf derive
from Mühlbauer, Sattler, Kaltenecker, Dorn, Apel and Siegmund,
[ICSE 2023](https://doi.org/10.1109/ICSE48619.2023.00176).
We recoded the [workload measurements](https://doi.org/10.5281/zenodo.7504284)
into deadline votes and visualized a configuration subspace. This
derived view is available under the same
[CC BY-SA 4.0 terms](https://creativecommons.org/licenses/by-sa/4.0/).

MongoDB detector comparisons are computed from David Daly's
[MongoDB Performance Test Result Dataset](https://doi.org/10.5281/zenodo.5138516),
MongoDB Inc., 2021. The workflow histories are from Guillaume Cardoen's
[2026 release](https://doi.org/10.5281/zenodo.20340547), linked in part
to [GHARuns](https://doi.org/10.5281/zenodo.23458821) by Aref Talebzadeh
Bardsiri, Tom Mens and Alexandre Decan. These data sources use
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The comparisons use filtered windows and aggregated counts.
No endorsement by any provider is implied.
