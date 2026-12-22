"""Produce the linked offline reading copy from the same typeset journal sources.

The study uses a narrow, checked subset of TeX. Pandoc handles the inline
typography and MathML. Unsupported structure must fail the release checks.
Run with --kit PATH to regenerate, or --check without TeX or Pandoc.
"""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import html
import json
import re
import runpy
import subprocess
import tempfile
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TEX = ROOT / "manuscript"
PAGE = ROOT / "read.html"
TEMPLATE = HERE / "paper_web.html.in"
HOME = "https://github.com/wtnlwtnl/kernsight-repair"
TREE = HOME + "/tree/research/rust-rollups/rollups"
# Pin table, CSV line and source references across later revisions of the branch.
BLOB = HOME + "/blob/983ac3f8c1b93575e455339c1f72071f476ac540/rollups/"
PR = "https://github.com/rust-lang/rust/pull/"
PERF = "https://github.com/rust-lang/rustc-perf/blob/ee091931ffa5a28947ea277053ad1545aaadad9e/"
VALUE = r"\\rv\{([A-Za-z0-9.-]+)\}"
LABEL = r"\\label\{([^}]+)\}"
ESC = html.escape


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def packed(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")


def sources():
    main = (TEX / "main.tex").read_text("utf8")
    names = re.findall(r"\\input\{([^}]+)\}", main)
    files = [TEX / (name + ".tex") for name in names if name not in ("numbers", "experiments")]
    items = {}
    for path in [
        TEX / "main.tex",
        *files,
        TEX / "main.bbl",
        TEX / "main.pdf",
        TEX / "numbers.tex",
        TEX / "experiments.tex",
        ROOT / "number-index.csv",
        ROOT / "figures.html",
        TEMPLATE,
    ]:
        items[str(path.relative_to(ROOT))] = digest(path)
    body = "\n".join(path.read_text("utf8") for path in files)
    abstract = main.split(r"\begin{abstract}", 1)[1].split(r"\end{abstract}", 1)[0]
    return items, main, abstract, body


def inventory():
    with (ROOT / "number-index.csv").open(encoding="utf8", newline="") as f:
        facts = {row["name"]: row for row in csv.DictReader(f)}
    for path in {r["source"] for r in facts.values()}:
        sha = digest(ROOT / path)
        with (ROOT / path).open(encoding="utf8", newline="") as f:
            table = list(csv.DictReader(f))
        for row in (r for r in facts.values() if r["source"] == path):
            require(sha == row["table_sha256"], "stale " + path)
            if row["line"]:
                entry = table[int(row["line"]) - 2]
                require(entry[row["field"]] == row["raw"], row["name"])
                row["entry"] = entry
    atlas = (
        (ROOT / "figures.html")
        .read_text("utf8")
        .split('<script type="application/json" id="frames">', 1)[1]
    )
    return facts, {str(f["n"]): f for f in json.loads(atlas.split("</script>", 1)[0])}


def bibliography():
    entries = {}
    text = (TEX / "main.bbl").read_text("utf8").split(r"\end{thebibliography}")[0]
    for block in text.split(r"\bibitem[")[1:]:
        head, body = " ".join(block.split()).split("}]{", 1)
        key, entry = body.split("}", 1)
        author, year = re.match(r"\{(.+?)\((\d+)\)", head).groups()
        entry = re.sub(r"\\doi\{([^}]+)\}", r"\\href{https://doi.org/\1}{doi:\1}", entry)
        entries[key] = author, year, entry.strip()
    return entries


class Inline:
    """Batch all prose, table cells, bibliography entries and equations in one pass."""

    def __init__(self, labels, facts):
        self.facts = facts
        self.labels = labels
        self.citations = bibliography()
        self.items = []

    def cite(self, m):
        narrative = m[1] == "t"
        links = []
        for key in m[2].split(","):
            author, year, _ = self.citations[key.strip()]
            label = author + " " + ("(" + year + ")" if narrative else year)
            links.append(r"\href{#bib-" + key.strip() + "}{" + label + "}")
        text = ", ".join(links)
        return text if narrative else "(" + text + ")"

    def __call__(self, text):
        if not text.strip():
            return ""
        require("KSPART" not in text, "marker collision")

        def cv(m):
            if r"\rv{" not in m[1]:
                return m[0]
            require(
                re.fullmatch(r"[+% →0-9.\\-]*", re.sub(VALUE, "1", m[1]).replace(r"\to", "→")),
                m[0],
            )
            return m[1].replace(r"\to", " → ")

        text = re.sub(r"\$([^$]*)\$", cv, text)
        text = re.sub(
            VALUE,
            lambda m: r"\href{ksr:" + m[1] + "}{" + self.facts[m[1]]["value"] + "}",
            text,
        )
        text = re.sub(
            r"\\pr\{(\d+)\}",
            lambda m: r"\href{" + PR + m[1] + r"}{\#" + m[1] + "}",
            text,
        )
        text = re.sub(r"\\hyperref\[([^\]]+)\]", r"\\href{#\1}", text)
        text = re.sub(
            r"\\(eq)?ref\{([^}]+)\}",
            lambda m: (
                r"\href{#"
                + m[2]
                + "}{"
                + ("(" + self.labels[m[2]] + ")" if m[1] else self.labels[m[2]])
                + "}"
            ),
            text,
        )
        text = re.sub(r"\\cite([pt])\{([^}]+)\}", self.cite, text)
        for short, address in (("data", BLOB), ("rs", PERF)):
            text = text.replace("\\" + short + "{", r"\href{" + address)
        for macro, rep in [
            (r"\code{", r"\texttt{"),
            (r"\artifact", TREE),
            (r"\gap", "G"),
            (r"\bmax", "M"),
            (r"\enspace", " "),
            (r"\smallskip", " "),
            (r"\noindent", " "),
            (r"\footnotesize", " "),
        ]:
            text = text.replace(macro, rep)
        self.items.append(" ".join(text.split()))
        return f"@@K{len(self.items)}@@"

    def finish(self, doc):
        raw = "\n\n".join(f"KSPART{i}KX {x}" for i, x in enumerate(self.items, 1))
        p = subprocess.run(
            [
                "pandoc",
                "--from=latex",
                "--to=html5",
                "--wrap=none",
                "--mathml",
                "--fail-if-warnings",
            ],
            input=raw,
            check=False,
            capture_output=True,
            encoding="utf8",
        )
        require(p.returncode == 0, p.stderr[:1300])
        main, _, foot = p.stdout.partition('<section id="footnotes" class="footnotes')
        groups = re.split(r"<p>KSPART(\d+)KX ?", main)[1:]
        require(len(groups) == 2 * len(self.items), "incomplete conversion")
        values = {}
        for i, chunk in zip(groups[::2], groups[1::2], strict=True):
            chunk = chunk.strip()
            require(chunk.endswith("</p>") and "<p>" not in chunk, (i, chunk[210:485]))
            chunk = chunk.removesuffix("</p>").strip()
            require(chunk and "KSPART" not in chunk, (i, self.items[int(i) - 1]))
            values[i] = chunk
        out = re.sub(r"@@K(\d+)@@", lambda m: values[m[1]], doc)
        if foot:
            out += '<section id="footnotes" class="footnotes' + foot

        def number(m):
            key = m[1]
            row = self.facts[key]
            line = "#L" + row["line"] if row["line"] else ""
            url = BLOB + row["source"] + line
            return f'<a class="fact" href="{ESC(url)}" data-value="{key}" title="Inspect {key}">'

        return re.sub(r'<a href="ksr:([^"]+)">', number, out)


def journal_table(raw, fmt):
    cap, key = re.search(r"\\caption\{(.*)\}" + LABEL, raw).groups()
    details, notes = re.split(r"\\end\{tabular[x*]\}", raw, maxsplit=1)
    area = details.split(r"\toprule", 1)[1].split(r"\bottomrule", 1)[0]
    result = [
        f'<div class="scroll" tabindex="0" role="region" aria-label="Table {fmt.labels[key]}" id="{key}">',
        "<table><caption><b>Table " + fmt.labels[key] + ".</b> " + fmt(cap) + "</caption><thead>",
    ]
    ncol = None
    heading = True
    for line in area.split(r"\\"):
        if r"\midrule" in line and heading:
            result.append("</thead><tbody>")
            heading = False
        line = re.sub(r"\\(?:midrule|addlinespace|cmidrule\([lr]+\)\{[0-9-]+\})", "", line).strip()
        if not line:
            continue
        n = 0
        result.append("<tr>")
        for value in re.split(r"(?<!\\)&", line):
            value = value.strip()
            match = re.fullmatch(r"\\multicolumn\{(\d+)\}\{(?:@\{\})?[clr]\}\{(.*)\}", value)
            tag = "th" if (heading or n == 0) else "td"
            span = int(match[1]) if match else 1
            attr = f' colspan="{span}"' if match else ""
            if heading:
                attr += ' scope="colgroup"' if match else ' scope="col"'
            elif n == 0:
                attr += ' scope="row"'
            result.append(f"<{tag}{attr}>" + fmt(match[2] if match else value) + f"</{tag}>")
            n += span
        result.append("</tr>")
        if ncol is None:
            ncol = n
        require(ncol == n, (key, ncol, n, line))
    notes = notes.replace(r"\par", "").replace(r"\end{table}", "").strip()
    result.append("</tbody></table></div>")
    if notes:
        result.append('<p class="small">' + fmt(notes) + "</p>")
    return "".join(result)


def illustration(match, fmt, plots):
    number, caption, label = match.groups()
    key = "fig:" + label
    require(fmt.labels[key] == number, "out of order figure " + number)
    chart = plots[number]
    alt = ESC(chart["words"][2])
    lines = f'<figure id="{key}"><a class="zoom" href="{BLOB}{chart["pdf"]}" aria-label="Enlarge Figure {number}">'
    lines += f'<img src="data:image/svg+xml;base64,{chart["img"]}" alt="{alt}"></a>'
    lines += f"<figcaption><b>Figure {number}.</b> {fmt(caption)}</figcaption>"
    lines += "<details><summary>Figure sources</summary>"
    for path in [
        chart["pdf"],
        "src/figures.py#L" + str(chart["line"]),
        *(p[0] for p in chart["files"]),
    ]:
        lines += f'<a href="{BLOB}{ESC(path)}">{ESC(path)}</a>'
    return lines + "</details></figure>"


def manuscript(body, fmt, plots):
    out = []
    nav = []
    lines = iter(body.splitlines())
    sec = sub = equation_no = 0
    appendix = False

    def until(token):
        more = []
        for extra in lines:
            if token in extra:
                require(extra.strip() == token, extra)
                return "\n".join(more)
            more.append(extra)
        raise ValueError("missing " + token)

    for line in lines:
        line = line.strip()
        if not line or line in (r"\begin{samepage}", r"\end{samepage}", r"\clearpage"):
            continue
        if line == r"\appendix":
            appendix = True
            sec = 0
            nav.append("<span>Supplement</span>")
        elif m := re.fullmatch(r"\\(subsection|section\*?)\{([^{}]+)\}(?:" + LABEL + ")?", line):
            level, title, key = m.groups()
            if level.startswith("section"):
                sec += 1
                sub = 0
            else:
                sub += 1
            name = chr(64 + sec) if appendix else str(sec)
            no = (name + ("." + str(sub) if sub else "")) if "*" not in level else ""
            if key:
                require(fmt.labels[key] == no, (key, no, fmt.labels[key]))
            key = key or "part-" + (no or "declarations")
            tag = "h3" if sub else "h2"
            prefix = f"<span>{no}</span> " if no else ""
            heading = fmt(title)
            out.append(f'<{tag} id="{key}">{prefix}{heading}</{tag}>')
            if not sub:
                nav.append(f'<a href="#{key}">{prefix}{heading}</a>')
        elif m := re.fullmatch(r"\\paragraph\{(.*)(?<!\\)\}(.*)", line):
            out.append("<h4>" + fmt(m[1]) + "</h4>")
            if m[2]:
                out.append("<p>" + fmt(m[2]) + "</p>")
        elif m := re.fullmatch(r"\\graphic\{Fig(\d+)\}\{(.+)\}\{([^}]+)\}", line):
            out.append(illustration(m, fmt, plots))
        elif line.startswith(r"\begin{table}"):
            out.append(journal_table(until(r"\end{table}"), fmt))
        elif line in (r"\begin{equation}", r"\begin{align}", r"\["):
            text = until(line.replace(r"\begin", r"\end").replace("[", "]"))
            key = re.search(LABEL, text)
            text = re.sub(LABEL, "", text)
            formulae = text.split(r"\\") if "align" in line else [text]
            for n, s in enumerate(formulae, 1):
                no = ""
                target = ""
                if line != r"\[":
                    equation_no += 1
                    no = f"<span>({equation_no})</span>"
                    if key and n == len(formulae):
                        require(fmt.labels[key[1]] == str(equation_no), "equation " + key[1])
                        target = f' id="{key[1]}"'
                math = fmt(r"\[" + s.replace("&=", "=") + r"\]")
                out.append(f'<div class="eq"{target} tabindex="0">{math}{no}</div>')
        elif line == r"\begin{enumerate}":
            items = until(r"\end{enumerate}").strip().split(r"\item")
            require(not items[0].strip(), items[0])
            out.append("<ol>" + "".join("<li>" + fmt(i) + "</li>" for i in items[1:]) + "</ol>")
        elif m := re.fullmatch(r"\\answer\{([0-9]+)\}\{(.+)\}", line):
            out.append('<p class="answer"><b>Answer to RQ' + m[1] + ".</b> " + fmt(m[2]) + "</p>")
        else:
            require(
                not re.match(r"\\(graphic|begin|end|section|subsection|paragraph|answer)", line),
                line,
            )
            out.append("<p>" + fmt(line) + "</p>")
    nav.append('<a href="#references">References</a>')
    out.append('<h2 id="references">References</h2><ul class="refs">')
    out.extend(
        f'<li id="bib-{key}">{fmt(entry)}</li>' for key, (_, _, entry) in fmt.citations.items()
    )
    out.append("</ul>")
    return "\n".join(nav), "\n".join(out)


def build(aux):
    stamps, main, abstract, body = sources()
    facts, plots = inventory()
    labels = dict(re.findall(r"^\\newlabel\{([^}]+)\}\{\{([^}]*)\}", aux, re.MULTILINE))
    fmt = Inline(labels, facts)
    title = re.search(r"\\title\{([^}]+)\}", main)[1]
    subtitle = re.search(r"\\subtitle\{([^}]+)\}", main)[1]
    brief = [
        '<h1 id="top">' + ESC(title) + '</h1><p class="subtitle">' + ESC(subtitle) + "</p>",
        '<h2 id="abstract">Abstract</h2>',
    ]
    for line in abstract.splitlines():
        if line.startswith(r"\keywords{"):
            words = line[10:-1].split(r"\and")
            brief.append('<p class="small"><b>Keywords</b> ' + fmt(" · ".join(words)) + "</p>")
        elif r"\textit" in line:
            brief.append("<p>" + fmt(line[line.index(r"\textit") :]) + "</p>")
        else:
            require(not line or line.startswith(r"\mbox{}"), line)
    nav, text = manuscript(body, fmt, plots)
    article = fmt.finish(nav + "@@DIVIDE@@" + "\n".join(brief) + "\n" + text)
    nav, text = article.split("@@DIVIDE@@")
    content = TEMPLATE.read_text("utf8")
    for key, value in {
        "TITLE": title,
        "MENU": nav,
        "ARTICLE": text,
        "FACTS": packed(facts),
        "HOME": TREE,
        "SOURCES": packed(stamps),
    }.items():
        content = content.replace("@@" + key + "@@", value)
    require(not re.search(r"@@[A-Z0-9_]+@@", content), "unexpanded keys")
    return content


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.targets = set()
        self.links = []
        self.anchors = Counter()
        self.plots = []
        self.tags = Counter()

    def handle_starttag(self, name, attrs):
        a = dict(attrs)
        self.tags[name] += 1
        if "id" in a:
            require(a["id"] not in self.targets, "duplicate id " + a["id"])
            self.targets.add(a["id"])
        if name == "a":
            self.links.append(a["href"])
            if "data-value" in a:
                self.anchors[a["data-value"]] += 1
        if name == "img" and "src" in a:
            require(
                a["src"].startswith("data:image/svg+xml;base64,") and a.get("alt"),
                "image",
            )
            self.plots.append(
                hashlib.sha256(base64.b64decode(a["src"].split(",", 1)[1], validate=True)).hexdigest()
            )
        require(not (name == "script" and "src" in a), "external script")


def verify(page):
    doc = page.read_text(encoding="utf8")
    tags = Links()
    tags.feed(doc)
    tags.close()
    items, _, abstract, body = sources()
    facts, plots = inventory()
    for key, data in (("facts", facts), ("stamps", items)):
        part = doc.split('<script type="application/json" id="' + key + '">')[1].split(
            "</script>", 1
        )[0]
        require(packed(data) == part, "stale " + key)
    ids = set(re.findall(LABEL, body)) | {
        "fig:" + x for x in re.findall(r"\\graphic\{Fig\d+\}\{.+\}\{([^}]+)\}", body)
    }
    require(ids <= tags.targets, "missing label " + str(ids - tags.targets))
    require(
        tags.anchors == Counter(re.findall(VALUE, abstract + body))
        and set(tags.anchors) == set(facts),
        "numerical links differ from source",
    )
    for link in tags.links:
        if link.startswith("#"):
            require(link[1:] in tags.targets, "missing anchor " + link)
        else:
            require(link.startswith("https://"), "non-HTTPS link " + link)
            if link.startswith(BLOB):
                path = link[len(BLOB) :].partition("#")[0]
                require((ROOT / path).is_file(), path)
    require(
        tags.plots == [p["svgHash"] for p in plots.values()],
        "charts differ from figure index",
    )
    require(
        tags.tags["caption"] == body.count(r"\begin{table}")
        and tags.tags["h3"] == body.count(r"\subsection{")
        and tags.tags["h4"] == body.count(r"\paragraph{"),
        "coverage",
    )
    for k in bibliography():
        require("#bib-" + k in tags.links and "bib-" + k in tags.targets, k)
    print(
        f"Verified {len(tags.plots)} plots, {tags.tags['caption']} tables, "
        f"{tags.tags['math']} formulas, {sum(tags.anchors.values())} numerical links, "
        f"{len(facts)} indexed values, {len(tags.links)} links"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--page", type=Path, default=PAGE)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--kit", type=Path, help="rebuild from the authenticated manuscript class kit")
    modes.add_argument("--check", action="store_true", help="offline source and link audit")
    args = parser.parse_args()
    if args.kit:
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)
            runpy.run_path(str(TEX / "build.py"))["compile_paper"](folder, args.kit)
            for name in ("main.pdf", "main.bbl"):
                require(
                    digest(folder / name) == digest(TEX / name),
                    "rebuild and check manuscript first",
                )
            trial = folder / "read.html"
            trial.write_text(
                build((folder / "main.aux").read_text("utf8")),
                encoding="utf8",
                newline="\n",
            )
            verify(trial)
            args.page.write_bytes(trial.read_bytes())
    else:
        verify(args.page)


if __name__ == "__main__":
    main()
