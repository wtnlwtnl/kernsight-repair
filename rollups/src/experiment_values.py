"""Bind the article's local experimental results to the released measurements."""

from __future__ import annotations

import argparse
from pathlib import Path

from paper_values import Numbers, f2, tenth
from records import ROOT, check


def from_bp(value):
    return f"{float(value) / 100:.3f}"


def grouped_integer(value):
    return f"{int(value):,}"


def increase_count(value):
    """A negative saving is an increase."""
    check(int(value) < 0, "positive saving described as an increase")
    return grouped_integer(-int(value))


def magnitude(value):
    return f"{abs(float(value)):.3f}"


def saving(value):
    check(float(value) < 0, "increase presented as a saving")
    return magnitude(value)


def rise(value):
    check(float(value) > 0, "decrease presented as an increase")
    return magnitude(value)


def parser_edits(m):
    base = "repair/results/"
    cells = base + "contrasts"
    m.group(
        base + "behavior",
        "edit.",
        {"comparisons": ("direct_pairs", grouped_integer)},
        version="ordered",
    )
    for label in ("whole", "ordered", "peek"):
        m.group(
            base + "symbols_by_depth",
            "edit." + label + ".",
            {"self": ("symbol", grouped_integer)},
            version=label,
            input="path8",
        )
    for label in ("ordered", "inline", "peek"):
        m.group(
            cells,
            "edit." + label + ".",
            {"saving": ("delta_pct", saving)},
            version=label,
            input="path8",
        )
    m.group(cells, "edit.", {"short": ("delta_pct", rise)}, version="peek", input="path1")
    m.group(
        base + "summary",
        "edit.file.",
        {"count": "lower", "reduction": ("min_pct", saving)},
        scope="files",
        version="ordered",
    )
    m.group(
        base + "summary",
        "edit.file.",
        {"adverse": "higher", "maximum": ("max_pct", rise)},
        scope="files",
        version="peek",
    )
    for name, input_name in [("path", "path8"), ("debug", "hello_debug"), ("unused", "unused")]:
        m.group(
            base + "five_inputs",
            "edit.both.",
            {name: ("delta_pct", saving if name == "path" else rise)},
            version="both",
            input=input_name,
            baseline="parent",
            mode="link",
        )
    m.group(
        base + "generated_syntax",
        "edit.macro.",
        {"rejections": "distinct_rejections", "differences": "shifted_sources"},
        build="removed",
        family="macro",
    )


def liveness(m):
    base = "repair/liveness/results/"
    for label in ("split", "joint"):
        m.group(
            base + "activation",
            "scan." + label + ".",
            {
                "positive": ("positive", grouped_integer),
                "control": ("control", increase_count if label == "split" else grouped_integer),
            },
            version=label,
            baseline="whole" if label == "split" else "both",
        )
    for key, fields in (
        ("hello_debug", {"debug": ("delta_pct", rise), "least": ("low_pct", rise)}),
        ("hello_opt", {"opt": ("delta_pct", rise), "worst": ("high_pct", rise)}),
        ("unused", {"saving": ("delta_pct", saving)}),
    ):
        m.group(
            base + "five_inputs",
            "scan.joint.",
            fields,
            version="joint",
            baseline="parent",
            input=key,
            mode="link",
        )
    m.group(
        base + "behavior",
        "scan.",
        {"field": "n", "rejected": "both_reject"},
        version="joint",
        baseline="whole",
        suite="field",
    )


def diagnostics(m):
    base = "repair/ui/results/"
    m.group(
        base + "summary",
        "ui.",
        {
            "cases": ("cases", grouped_integer),
            "ok": ("joint_ok", grouped_integer),
            "fail": "joint_failed",
            "ignore": "joint_ignored",
        },
        group="all",
    )
    m.group(
        base + "conditions",
        "ui.",
        {"restored": "cases"},
        label="joint",
        no_link="failed",
        linked="ok",
    )
    m.group(
        base + "summary_linked",
        "ui.",
        {"linked": ("joint_ok", grouped_integer), "remaining": "joint_failed"},
        group="all",
    )
    for name in ("fail", "pass"):
        m.group(
            base + "runtime_selection",
            "ui." + name + ".",
            {"passed": "passed_both_auto"},
            selection=name,
        )


def partitioning(m):
    base = "partition/results/partition_"
    m.group(
        base + "pairs",
        "partition.",
        {k: (k, grouped_integer) for k in ("items", "pairs", "separated", "joined")},
        mode="default",
        before="parent",
        after="163359",
        domain="mode",
    )
    for mode in ("default", "one"):
        m.group(base + "cost", "partition.", {mode: ("median_pct", rise)}, mode=mode)
    m.group(base + "contrast", "partition.", {"min": ("low_pp", rise), "max": ("high_pp", rise)})


def repeat_checks(m):
    base = "replication/results/"
    for case, mode, margin, fields in (
        ("original", "median", 0, ("three",)),
        ("controlled", "median", 0, ("ba", "two", "three")),
        ("controlled", "range", 0, ("three",)),
        ("archive", "median", 20, ("three",)),
        ("controlled", "median", 20, ("three",)),
        ("controlled", "range", 20, ("three",)),
    ):
        m.group(
            base + "summary",
            f"repeat.{case}.{mode}.{margin}.",
            {k: k for k in fields},
            scope="all",
            condition=case,
            statistic=mode,
            margin_bp=margin,
        )

    m.group(
        base + "workload_sensitivity",
        "repeat.benchmark.",
        {
            "min": ("min_without", tenth),
            "max": ("max_without", tenth),
            "weighted": ("by_name", tenth),
            "count": "names",
            "blob": "events",
            "hit": "numerator",
            "simple": ("by_event", tenth),
        },
        condition="controlled",
        statistic="median",
        margin_bp=20,
        outcome="three",
        benchmark="include-blob",
    )


def transfer(m):
    f = "repair/transfer/results/summary"
    for label in ("whole", "replacement", "both", "joint"):
        settings = dict(group="all", label=label, cap_bp=20)
        prefix = "transfer." + label + "."
        if label == "whole":
            m.group(f, prefix, {"miss": "miss_w"}, mode="median", **settings)
        else:
            m.group(
                f,
                prefix,
                {
                    "passes": "passes",
                    "recovered": "recovered",
                    "new": "new_miss",
                    "adverse": "adverse",
                    "drop": "step_drop",
                },
                mode="median",
                **settings,
            )
            m.group(f, prefix, {"strict": "passes"}, mode="range", **settings)
    for group in ("A", "additional", "unmatched"):
        m.group(
            f,
            "transfer.replacement.",
            {group: "step_drop"},
            group=group,
            label="replacement",
            cap_bp=20,
            mode="range",
        )
    m.group(
        f,
        "transfer.replacement.",
        {"Apr": "recovered"},
        group="A",
        label="replacement",
        cap_bp=20,
        mode="range",
    )
    m.group(
        f, "transfer.joint.", {"half": "passes"}, group="all", label="joint", cap_bp=50, mode="median"
    )
    m.group(
        f, "transfer.joint.", {"one": "passes"}, group="all", label="joint", cap_bp=100, mode="range"
    )
    m.group(
        f,
        "transfer.joint.",
        {"worst": ("worst_parent_bp", from_bp)},
        group="all",
        label="joint",
        cap_bp=20,
        mode="median",
    )
    m.group(
        "repair/transfer/results/combined",
        "transfer.joint.",
        {"rise": ("change_bp", from_bp), "least": ("low_bp", from_bp)},
        cell=282,
        cap_bp=20,
        mode="median",
    )


def matched_checks(m):
    base = "replication/results/"
    for margin, fields in (
        (0, ("both", "b_only", "c_only", "neither", "b_strict")),
        (20, ("three", "b_strict", "c_three")),
    ):
        m.group(
            base + "paired_summary",
            f"repeat.match.{margin}.",
            {k.replace("_", "-"): k for k in fields},
            scope="all",
            condition="controlled",
            statistic="median",
            margin_bp=margin,
        )
    for margin in (0, 20):
        m.group(
            base + "placebo_summary",
            f"repeat.same.{margin}.",
            {"any": "any_both"},
            setting="controlled",
            role="pwab",
            bp=margin,
        )


def paired_repeats(m):
    def add(statistic, first, second, fields):
        m.group(
            "replication/results/intersections",
            "same." + statistic + "." + second.replace("_", "-") + ".",
            fields,
            statistic=statistic,
            margin_bp=20,
            first=first,
            second=second,
        )

    add("median", "archive", "controlled", {"both": "p11", "archive": "p10", "local": "p01"})
    add("range", "archive", "controlled", {"both": "p11", "names": "names_both"})
    for test in ("arm", "cycles", "cycles_flag"):
        add("range", "repeat", test, {"both": "p11"})


def reuse_values(m):
    m.group(
        "results/horizon_reuse_summary",
        "lists.",
        {k: k for k in ("early", "late", "separate", "changed", "extra")},
        scope="all",
    )
    m.group(
        "results/reuse_summary",
        "reuse.",
        {
            k.replace("_", "-"): k
            for k in (
                "gain_enough",
                "amount_enough",
                "union_enough",
                "staged",
                "add_union",
                "add_challenger",
                "minimum",
                "after_sign",
                "pairs",
                "one_cover",
                "nonzero",
                "union_first",
                "total",
            )
        },
        window="main",
        subset="all",
    )
    m.group(
        "results/reuse_summary", "reuse.later.", {"staged": "staged"}, window="later", subset="all"
    )


def test_only_repeats(m):
    source = "replication/results/test_summary"
    m.group(
        source,
        "testrep.",
        dict(members="members", rollups="events", service="both"),
        scope="all",
        mode="archive",
        bp=20,
    )
    m.group(source, "testrep.", dict(positive="both"), scope="all", mode="median", bp=0)
    m.group(source, "testrep.", dict(recur="in_both"), scope="all", mode="range", bp=20)
    m.group(
        source,
        "testrep.",
        dict(other="members", outside="in_both"),
        scope="without_blob",
        mode="range",
        bp=20,
    )


def confirmed_choices(m):
    for event in (161208, 164609, 167414, 167563, 167769):
        for margin, estimate, tag in [
            (10, "median", "lower"),
            (20, "median", "primary"),
            (20, "ranges", "strict"),
        ]:
            cells = dict(r="r", s="s")
            if tag == "primary":
                cells.update(keys="d", whole="joint")
            m.group(
                "confirmation/results/events",
                f"recheck.{event}.{tag}.",
                cells,
                event=event,
                margin=margin,
                estimate=estimate,
            )
    m.group(
        "confirmation/results/keys",
        "recheck.image.",
        {k: (k + "_bp", from_bp) for k in ("wp", "rp", "sp")},
        event=164609,
        margin=20,
        estimate="median",
    )


def component_checks(m):
    m.group(
        "replication/results/exchange_summary",
        "swap.",
        dict(tasks="tasks", held="range20"),
        contrast="diagonal",
    )
    m.group(
        "replication/results/exchange_contrasts",
        "swap.",
        dict(ctfe=("median_bp", from_bp)),
        event=166924,
        contrast="diagonal",
    )


def later_observations(m):
    base = "repair/indexed/results/later_"
    for role, tag in (("isolated", "alone"), ("batch", "batch")):
        for group, col in (("all_b", "hit"), ("other", "rest")):
            m.group(
                base + "summary",
                "lateredit." + tag + "." + col + ".",
                {"n": "available", "down": "down"},
                role=role,
                group=group,
                bp=0,
            )
    for idx, bp in (("any", 0), ("cut", 20)):
        m.group(
            base + "bounds",
            "lateredit." + idx + ".",
            {"low": ("low_pp", f2), "high": ("high_pp", f2)},
            role="isolated",
            bp=bp,
        )
    for matched, label in [(1, "hit"), (0, "rest")]:
        m.group(
            base + "weighting",
            "lateredit." + label + ".",
            {"mean": ("per_name", tenth)},
            role="isolated",
            bp=0,
            shared_only=1,
            drop_unused=0,
            matched=matched,
        )
        m.group(
            base + "weighting",
            "lateredit." + label + ".",
            {"omit": ("per_name", tenth)},
            role="isolated",
            bp=0,
            shared_only=1,
            drop_unused=1,
            matched=matched,
        )
    m.group(
        base + "names",
        "lateredit.",
        {"unused": "down"},
        role="isolated",
        bp=0,
        benchmark="unused-warnings",
        matched=1,
    )


def transfer_deletions(m):
    folder = "repair/removals/results/"
    m.group(
        folder + "comparison",
        "deletion.",
        {
            "keys": "n",
            "families": "benchmarks",
            "match": "drops",
            "leader": "a_drops",
            "wins": "beats_all",
            "against": "beats_a",
        },
        cap_bp=20,
        mode="median",
        group="additional",
    )
    m.group(
        folder + "comparison",
        "deletion.a.",
        {"dropped": "drops", "total": "n"},
        cap_bp=20,
        mode="median",
        group="leader",
    )
    m.group(
        folder + "comparison",
        "deletion.higher.",
        {"dropped": "drops"},
        cap_bp=50,
        mode="median",
        group="additional",
    )
    for where in ("match", "other"):
        m.group(
            folder + "summary",
            "deletion." + where + ".",
            {"n": "n", "down": "drop"},
            cap_bp=20,
            mode="median",
            relation=where,
            edit="all",
        )
    m.group(
        folder + "summary",
        "deletion.other.",
        {"stable": "drop"},
        cap_bp=20,
        mode="range",
        relation="other",
        edit="all",
    )
    for k, edit in [(300, "C"), (302, "A")]:
        m.group(
            folder + "effects",
            f"deletion.{k}.",
            {"effect": ("over_w_bp", from_bp)},
            cap_bp=20,
            mode="median",
            cell=k,
            edit=edit,
        )
    for rule in ("matched", "codegen"):
        m.group(
            folder + "profile_rule",
            "deletion." + rule + ".",
            {"both": "both", "n": "selected"},
            label="drop-a",
            mode="median",
            scope="all",
            rule=rule,
        )
    m.group(
        folder + "profile_strata",
        "deletion.",
        {"pairs": "pairs"},
        label="drop-a",
        mode="median",
        scope="all",
        stratum="profile_benchmark",
    )
    m.group(
        folder + "summary",
        "deletion.chosen.",
        {"passes": "passes", "miss": "miss"},
        cap_bp=20,
        mode="median",
        relation="combined",
        edit="R-010",
    )


def shared_scan(m):
    base = "repair/fusion/results/fusion_"
    m.group(
        base + "coverage",
        "walk.",
        {
            "commands": "invocations",
            "configurations": "configurations",
            "nonempty": "nonempty",
            "dual": "dual",
        },
        condition="checked",
    )
    for k, fields in (
        (
            "debug_link",
            {
                "visits": ("before_export", grouped_integer),
                "shared": "shared",
                "exports": "exports",
                "keep": "links",
            },
        ),
        ("dylib", {"reused": ("shared", grouped_integer)}),
    ):
        m.group(base + "matrix", "walk.", fields, name=k, position=1)
    m.group(
        base + "versions", "walk.", {"parser": "syntax", "messages": "diagnostic_tests"}, label="fuse"
    )
    m.group(
        base + "ui_summary",
        "walk.",
        {"ok": ("fuse_ok", grouped_integer), "failed": "fuse_failed", "ignored": "fuse_ignored"},
        mode="compile",
    )
    for k in ("positive", "edition", "panic"):
        m.group(base + "ui_summary", "walk.", {k: "fuse_ok"}, mode=k)
    m.group(
        base + "probes",
        "walk.",
        {"debug": ("parent_bp", from_bp), "debug.high": ("parent_max_bp", from_bp)},
        label="fuse",
        mode="link",
        input="hello_debug",
    )
    m.group(
        base + "probes",
        "walk.",
        {"short": ("parent_bp", from_bp)},
        label="fuse",
        mode="link",
        input="path1",
    )
    m.group(
        base + "interaction",
        "walk.",
        {
            "with": ("with_a", grouped_integer),
            "without": ("without_a", grouped_integer),
            "gap": ("high", increase_count),
        },
        mode="link",
        input="hello_debug",
    )
    m.group(
        base + "score",
        "walk.",
        {"objects": "after_fail"},
        label="fuse",
        mode="object",
        measure="median",
        cap_bp=20,
    )
    m.group(
        base + "score",
        "walk.",
        {"missed": "after_fail"},
        label="walk-w",
        mode="link",
        measure="median",
        cap_bp=20,
    )


def plateau(m):
    for k in (1, 2, 3, 5):
        columns = {"reads": "reads", "errors": "false_negative"}
        if k == 3:
            columns["open"] = "uncertain_sign"
        if k == 5:
            columns = {"reads": "reads", "miss": "missed"}
        m.group(
            "results/plateau_summary", f"stable.{k}.", columns, window="main", rule="cardinality", k=k
        )
    m.group(
        "results/plateau_summary",
        "stable.",
        {"certify": "reads"},
        window="main",
        rule="bound_sign",
        k=0,
    )


def small_panels(m):
    base = "replication/results/small_"
    for n in (162362, 163017, 166551, 167320, 167442, 167679, 162742, 162775, 163111):
        pre = f"light.{n}."
        query = dict(event=n, subset="all")
        m.group(
            base + "panels",
            pre,
            {
                "m": "members",
                "k": "keys",
                "w": "whole",
                "best": "best",
                "all": "union",
                "g20": "gain",
                "lo": "range_low",
                "hi": "range_high",
            },
            bp=20,
            **query,
        )
        for bp in (0, 10, 50):
            m.group(base + "panels", pre, {f"g{bp}": "gain"}, bp=bp, **query)
    m.group(
        base + "totals",
        "light.",
        {
            "keys": "keys",
            "w": "whole",
            "eligible": "eligible",
            "g": "gain",
            "low": "positive_min",
            "high": "positive_max",
        },
        scope="all",
        bp=20,
    )
    m.group(
        base + "totals", "light.absent.", {"eligible": "eligible", "g": "gain"}, scope="absent", bp=20
    )
    for role in ("m163083", "m163108"):
        m.group(
            base + "overlap",
            f"light.{role}.",
            {"service": ("service_bp", from_bp), "local": ("complete_bp", from_bp)},
            role=role,
        )


def fusion_recheck(m):
    base = "repair/fusion/results/"
    for panel in ("original", "additional"):
        m.group(
            base + "fusion_strata",
            "ft." + panel + ".",
            {
                "n": "n",
                "bench": "families",
                "whole": "w_pass",
                "before": "j_pass",
                "after": "f_pass",
                "gain": "recovered",
                "save": "saved",
            },
            panel=panel,
            split="all",
            mode="median",
            cap_bp=20,
        )
        m.group(
            base + "fusion_strata",
            "ft." + panel + ".",
            {"sure": "recovered", "safe": "f_pass", "surebefore": "j_pass", "stable": "saved"},
            panel=panel,
            split="all",
            mode="range",
            cap_bp=20,
        )
    for k in (522, 603, 596, 282):
        m.group(
            base + "fusion_cells",
            f"ft.{k}.",
            {"before": ("joint_bp", from_bp), "after": ("fuse_bp", from_bp)},
            cell=k,
            mode="median",
            cap_bp=20,
        )
    for panel in ("original", "additional"):
        m.group(
            base + "walk_strata",
            "ft." + panel + ".",
            {"reuse": "reused", "lists": "lists", "calls": "tested"},
            kind="all",
            panel=panel,
            mode="median",
            cap_bp=20,
        )
        m.group(
            base + "walk_strata",
            "ft." + panel + ".",
            {"benefit": "saved"},
            kind="reuse",
            panel=panel,
            mode="median",
            cap_bp=20,
        )


def mixed_builds(m):
    folder = "repair/components/results/"
    for measure, t in (("tools_w", "tools"), ("libs_d", "libraries")):
        m.group(
            folder + "summary",
            "hybrid." + t + ".",
            {"wins": "always_saves"},
            member="B",
            effect=measure,
        )
        m.group(
            folder + "effects",
            "hybrid." + t + ".",
            {"key": ("bp", from_bp)},
            cell=284,
            member="B",
            effect=measure,
        )


def expanded_requirements(m):
    for event, path, lead, condition in (
        (162859, "powerset", "BC", ("cost", "docs", "docs_gains")),
        (164224, "controls/164224", "D", ("cost",)),
        (166613, "controls/166613", "-", ("cost",)),
        (165760, "repair/removals", "A", ("cost",)),
    ):
        for test in condition:
            key = f"protect.{event}.{test.replace('_', '')}."
            base = dict(event=event, condition=test, cap_bp=20, mode="median")
            names = ["none"] if lead == "-" else list(lead)
            for stage in ("first", "union", "all"):
                for label in names if stage == "first" else names[:1]:
                    token = label if stage == "first" else stage
                    m.group(
                        path + "/results/protection",
                        key,
                        {token: "feasible"},
                        leader=label,
                        stage=stage,
                        **base,
                    )
            m.group(
                path + "/results/checklists",
                key,
                {"keys": "minimum", "answers": "distinct"},
                unit="key",
                **base,
            )
            m.group(
                path + "/results/checklists", key, {"families": "minimum"}, unit="benchmark", **base
            )


def matched_subsets(m):
    path = "powerset/results/"
    m.group(
        path + "rank_summary",
        "quads.rank.",
        {"agree": "match_last", "stable": "match_all", "saved": "match_saves"},
        group="matched",
        method="observed",
        bp=20,
        base="original",
    )
    m.group(
        path + "substitutions",
        "quads.swap.",
        {"margin": ("diff", grouped_integer)},
        cell=63,
        i="A",
        j="B",
        background="C",
    )
    m.group(path + "counts", "quads.swap.", {"size": ("mid", grouped_integer)}, cell=63, state="0110")
    m.group(
        path + "critical",
        "quads.",
        {"docs": ("required_bp", from_bp)},
        scope="all",
        condition="docs",
        method="observed",
        state="0111",
    )
    m.group(
        path + "removal_ranks",
        "quads.",
        {"unchanged": ("w_bp", from_bp), "saving": ("saving_B", from_bp)},
        cell=185,
    )
    m.group(
        path + "checklists",
        "quads.",
        {
            "all": ("subsets", grouped_integer),
            "remove": ("same", grouped_integer),
            "certs": "minimum_count",
        },
        condition="cost",
        cap_bp=20,
        mode="median",
        unit="key",
    )
    m.group(
        path + "bisect_summary",
        "quads.split.",
        {"optimal": "optimal", "min": "fewest", "max": "most"},
        method="observed",
        tolerance="0.2%",
    )
    for rule in ("greedy", "ddmin"):
        m.group(
            path + "search",
            "quads." + rule + ".",
            {"q": "roster_queries"},
            scope="all",
            condition="cost",
            tolerance="0.2%",
            method="observed",
            rule=rule,
        )


def interior_effects(m):
    p = "controls/results/interior_check"
    m.group(
        p,
        "inter.",
        {
            "n": "n",
            "escape": "outside",
            "wide": "persistent",
            "spurious": "extra",
            "fails": "failing",
            "states": "states",
            "wrong": "wrong_decision",
        },
        event="all",
        bp=20,
    )
    m.group(p, "inter.small.", {"unseen": "missed", "spurious": "extra"}, event="all", bp=10)
    m.group(
        "powerset/results/bracket_summary", "inter.", {"peak": ("max_bp", from_bp)}, retained="both"
    )
    m.group(
        "controls/results/summary",
        "inter.",
        {"worst": ("max_bp", from_bp)},
        event="162859",
        mode="single",
        track="range",
        tolerance="0.2%",
    )


def bp_saved(value):
    check(float(value) < 0, "cost increase")
    return from_bp(-float(value))


def paired_scan(m):
    p = "repair/indexed/extension/results/scan_"
    for arm in ("index", "split"):
        m.group(
            p + "span",
            "paired." + arm + ".",
            {"low": ("median_max_bp", bp_saved), "high": ("median_min_bp", bp_saved)},
            benchmark="unused-warnings",
            effect=arm,
        )
    m.group(
        p + "span",
        "paired.gap.",
        {"n": "contrasts", "lo": ("lowest_bp", from_bp), "hi": ("highest_bp", from_bp)},
        benchmark="unused-warnings",
        effect="difference",
    )
    m.group(
        p + "span",
        "paired.wide.",
        {"n": "contrasts", "max": ("lowest_bp", bp_saved)},
        benchmark="issue-58319",
        effect="index",
    )
    m.group(
        p + "span",
        "paired.alt.",
        {"max": ("lowest_bp", bp_saved)},
        benchmark="issue-58319",
        effect="split",
    )
    m.group(
        p + "tests",
        "paired.ui.",
        {"size": "tests", "accepted": "accepted"},
        label="split-w",
        reference="1111",
    )


def collection_costs(m):
    p = "repair/sites/results/"
    m.group(
        p + "summary",
        "site.",
        {"count": ("min_single", grouped_integer)},
        benchmark="issue-58319",
        effect="inline",
    )
    m.group(
        p + "fixtures", "site.", {"one": ("single", grouped_integer)}, role="verify", name="one-614"
    )
    m.group(
        p + "fixtures",
        "site.",
        {"more": ("multiple", grouped_integer)},
        role="verify",
        name="two-614",
    )
    m.group(p + "diagnostics", "site.", {"ui": "n"}, role="inline")
    for effect in ("collect", "store", "inline", "interaction"):
        columns = {"lo": ("minimum_bp", from_bp), "hi": ("maximum_bp", from_bp)}
        if effect != "interaction":
            columns["n"] = "saves"
        m.group(p + "summary", f"site.{effect}.", columns, benchmark="issue-58319", effect=effect)
    m.group(
        p + "summary",
        "site.unused.",
        {"lo": ("maximum_bp", bp_saved), "hi": ("minimum_bp", bp_saved)},
        benchmark="unused-warnings",
        effect="inline",
    )


def paired_sources(m):
    base = "replication/bridge/results/"
    for u in ("rollup", "addition", "joint"):
        names = {"ci": "ci", "local": "build", "both": "both_retain"}
        if u == "rollup":
            names.update(dict(keys="total", aligned="aligned"))
        if u == "joint":
            names.update(
                dict(
                    original="service",
                    retain="ci_retains",
                    again="build_retains",
                    neither="neither_retains",
                )
            )
        m.group(
            base + "identities",
            "br." if u == "rollup" else "br." + u + ".",
            names,
            unit=u,
            rule="cutoff",
        )
    for rule in ("positive", "20bp"):
        m.group(
            base + "identities",
            "br." + rule + ".",
            {"ci": "ci", "local": "build", "both": "overlap"},
            unit="rollup",
            rule=rule,
        )
    for origin in ("ci", "build"):
        m.group(
            base + "162859-panels",
            "br." + origin + ".",
            {"n": "used", "best": "best", "covered": "union", "extra": "excess"},
            group="all",
            source=origin,
            statistic="median",
            rule="cutoff",
            require_w=1,
        )
        m.group(
            base + "162859-panels",
            "br." + origin + ".",
            {"range": "excess"},
            group="all",
            source=origin,
            statistic="range",
            rule="cutoff",
            require_w=1,
        )
    m.group(
        base + "166613-effects",
        "br.243.",
        {"ci": ("ci_mid_bp", from_bp), "build": ("build_mid_bp", from_bp)},
        cell=243,
        role="w",
    )


def byte_work(m):
    b = "replication/results/"
    for role, model, pre in (("m163108", "binary", "byte.one."), ("w", "both", "byte.all.")):
        for setting, key in (
            ("b30-t30", "full"),
            ("b30-t0", "bin"),
            ("b0-t30", "text"),
            ("utf8", "other"),
        ):
            m.group(
                b + "blob_deltas",
                pre,
                {key: ("adjusted", grouped_integer)},
                role=role,
                setting=setting,
            )
        m.group(
            b + "blob_models",
            pre,
            {"max": ("max_error", grouped_integer), "high": ("max_possible", grouped_integer)},
            role=role,
            model=model,
        )
        m.group(
            b + "blob_models",
            pre,
            {"fixed": ("min_possible", grouped_integer)},
            role=role,
            model="fixed",
        )
    m.group(
        b + "blob_labels",
        "byte.one.",
        {"missing": ("effect", grouped_integer)},
        role="m163108",
        setting="b0-t15",
        metric="adjusted",
        rank=1,
    )
    for role, col, name in (("m163108", "byte_excess", "loop"), ("w", "resize_excess", "growth")):
        m.group(
            b + "loop_full",
            "byte.",
            {name: (col, grouped_integer)},
            event=163111,
            method="ci",
            role=role,
        )
    # Check the subsequent rollup and confirm which loops executed.
    for setting, name in (
        ("b30-t0", "binary"),
        ("b0-t30", "text"),
        ("b30-t30", "together"),
        ("utf8", "replace"),
    ):
        m.group(
            b + "merge_blob_deltas",
            "byte.next.",
            {name: ("adjusted", grouped_integer)},
            method="ci",
            role="w",
            setting=setting,
        )
    m.group(
        b + "merge_blob_models",
        "byte.next.",
        {"max": ("max_error", grouped_integer), "hi": ("max_possible", grouped_integer)},
        method="ci",
        role="w",
        model="text",
    )
    m.group(
        b + "merge_blob_models",
        "byte.next.",
        {"fixed": ("min_possible", grouped_integer)},
        method="ci",
        role="w",
        model="fixed",
    )
    m.group(
        b + "merge_blob_models",
        "byte.local.",
        {"max": ("max_error", grouped_integer)},
        method="build",
        role="w",
        model="fixed",
    )
    m.group(
        b + "loop_full",
        "byte.next.",
        {"label": ("text_excess", grouped_integer)},
        event=166613,
        method="ci",
        role="w",
    )
    m.group(
        b + "position_summary",
        "byte.count.",
        {"steps": ("step", grouped_integer)},
        event=163111,
        role="w",
        axis="binary",
        label="resize",
    )
    for role in ("p", "w"):
        m.group(
            b + "position_summary",
            "byte.trace." + role + ".",
            {"error": "nearest"},
            event=166613,
            role=role,
            before="b0-t0",
        )


def native_commands(m):
    p = "repair/native/"
    for series, path in (("one", ""), ("two", "followup/")):
        sub = p + path + "results/"
        m.group(sub + "summary", f"time.{series}.", {"n": ("timed", grouped_integer)})
    m.group(
        p + "results/paired",
        "time.same.",
        {"path": ("median_pct", f2)},
        task="path1",
        contrast="xw",
        metric="elapsed",
    )
    m.group(
        p + "results/paired",
        "time.same.",
        {"cpu": ("median_pct", f2)},
        task="path1",
        contrast="xw",
        metric="cpu",
    )
    m.group(
        p + "followup/results/paired",
        "time.same.",
        {"again": ("median_pct", f2)},
        task="path1",
        contrast="xw",
        metric="elapsed",
    )
    for name, task in (("debug", "hello_debug"), ("opt", "hello_opt")):
        m.group(
            p + "followup/results/paired",
            "time.scan.",
            {name: ("median_pct", f2)},
            task=task,
            metric="elapsed",
            contrast="fj",
        )
    m.group(p + "installs/results/counts", "time.more.", {"n": ("timed", grouped_integer)})
    for when in ("before", "after"):
        m.group(
            p + "installs/results/summary",
            "time.copy.",
            {when: ("median_pct", f2)},
            metric="elapsed",
            task="hello_debug",
            contrast="xw",
            subset=when,
        )
    for short, t in (
        ("deb", "hello_debug"),
        ("opt", "hello_opt"),
        ("unused", "unused"),
        ("docs", "derive_doc"),
        ("long", "path8"),
        ("mid", "path4"),
        ("one", "path1"),
    ):
        for metric in ("elapsed", "cpu"):
            for contrast in ("xw", "jw", "fj", "fw"):
                m.group(
                    p + "installs/results/summary",
                    f"duration.{short}.{metric}.",
                    {contrast: ("median_pct", f2)},
                    metric=metric,
                    task=t,
                    contrast=contrast,
                    subset="all",
                )


def reexport_costs(m):
    p = "repair/reexports/results/"
    m.group(p + "validation", "rex.drop.", {"docs": "documents"}, label="1011")
    for a, label in [
        ("base", "1111"),
        ("drop", "1011"),
        ("pair", "together"),
        ("borrow", "borrow"),
        ("tail", "tail"),
    ]:
        scope = "control" if label in ("borrow", "tail") else "protected"
        m.group(
            p + "decisions",
            f"rex.{a}.",
            {"ok": "passed", "cap": ("required_bp", from_bp)},
            label=label,
            scope=scope,
            tolerance="0.2%",
            mode="median",
        )
        m.group(
            p + "decisions",
            f"rex.{a}.",
            {"upper": ("required_bp", from_bp)},
            label=label,
            scope=scope,
            tolerance="0.2%",
            mode="range",
        )
    for cell in (184, 185):
        for area in ("total", "resolver", "unknown"):
            m.group(
                p + "trace_areas",
                f"rex.t{cell}.",
                {area: ("change", grouped_integer)},
                version="together",
                cell=cell,
                area=area,
            )
    for part in ("all", "libc", "driver"):
        m.group(
            p + "trace_states",
            "rex.net.",
            {part: ("change", grouped_integer)},
            version="together",
            image=part,
            subset="all",
        )
    m.group(
        p + "cache_sensitivity",
        "rex.malloc.",
        {"seven": ("seven", grouped_integer), "off": ("off", grouped_integer)},
        version="together",
        image="libc",
        subset="all",
    )
    for n, suffix in [(7, "with"), (0, "without")]:
        m.group(
            p + "cache_files",
            "rex.print.",
            {suffix: ("change", grouped_integer)},
            setting=n,
            version="together",
            cell=184,
            image="all",
            subset="all",
        )
    for label in ("1111", "together"):
        for cell in (184, 295):
            m.group(
                p + "cells",
                f"rex.{label}.k{cell}.",
                {"p": ("vs_p_bp", from_bp)},
                label=label,
                cell=cell,
            )


def scale_test(m):
    p = "repair/scaling/results/scaling_"
    for name, number in [("empty", 0), ("named", 4096), ("ordinary", 4096)]:
        m.group(
            p + "cells",
            f"scale.{name}.",
            {"saved": ("saved", grouped_integer), "shared": ("shared", grouped_integer)},
            family=name,
            amount=number,
            mode="link",
        )
    m.group(
        p + "cells",
        "scale.explicit.",
        {"pct": ("pct", f2), "visits": ("after", grouped_integer)},
        family="named",
        amount=4096,
        mode="link",
    )
    for k, comparison, mode in [
        ("total", "named vs empty", "link"),
        ("same", "named vs ordinary", "link"),
        ("object", "named vs ordinary", "obj"),
        ("net", "named vs ordinary", "link minus obj"),
    ]:
        m.group(
            p + "contrasts",
            f"scale.{k}.",
            {
                "mid": ("mid", grouped_integer),
                "low": ("low", grouped_integer),
                "high": ("high", grouped_integer),
            },
            n=4096,
            contrast=comparison,
            mode=mode,
        )


def width_test(m):
    p = "repair/sites/width/results/"
    for n in [8, 64, 256, 614]:
        for name in ("one", "two", "ordinary"):
            m.group(
                p + "measurements",
                f"width.{name}.{n}.",
                {"saved": ("saved", grouped_integer), "pct": ("pct", three_places)},
                shape=name,
                width=n,
            )
    m.group(
        p + "change",
        "width.",
        {k.replace("_", ""): (k, grouped_integer) for k in ("gap_small", "gap_large", "change")},
        large=614,
        primary=1,
    )
    m.group(
        p + "inspections",
        "width.bytes.",
        {"source": ("source_bytes", grouped_integer), "one": ("stderr_bytes", grouped_integer)},
        shape="one",
        width=614,
    )
    m.group(
        p + "inspections",
        "width.bytes.",
        {"two": ("stderr_bytes", grouped_integer)},
        shape="two",
        width=614,
    )
    m.group(
        p + "quiet_change",
        "width.quiet.",
        {"change": ("change", grouped_integer)},
        large=614,
        primary=1,
    )
    for name in ("one", "two"):
        m.group(
            p + "quiet_measurements",
            "width.quiet.",
            {name: ("saved", grouped_integer if name == "one" else increase_count)},
            shape=name,
            width=614,
        )


def three_places(value):
    return f"{float(value):.3f}"


def earlier_sites(m):
    m.group(
        "repair/sites/early/results/boundary_comparisons",
        "retest.",
        {"gap": ("high_bp", from_bp)},
        cell=603,
        base="F",
        role="R",
    )
    p = "repair/sites/early/results/early_"
    m.group(
        p + "summary", "early.issue.", {"saved": "saved"}, group="tuple", cap_bp=20, mode="median"
    )
    for k in (201, 283, 292, 596):
        names = ["inline"] if k in (283, 292) else ["fuse", "inline"]
        m.group(
            p + "effects",
            f"early.key{k}.",
            {s: (s + "_bp", from_bp) for s in names},
            cell=k,
            mode="median",
            cap_bp=20,
        )
    for k in (201, 596, 603):
        for label in "FRI":
            m.group(
                "repair/sites/early/results/boundary_comparisons",
                f"retest.{k}.{label}.",
                {v: (v + "_bp", from_bp) for v in ("low", "mid", "high")},
                cell=k,
                role=label,
                base="P",
            )
    for group in ("leader", "overlap", "additional", "unmatched", "all"):
        m.group(
            p + "groups",
            "early." + group + ".",
            {k: k for k in ("flagged", "tested", "whole", "joint", "fuse", "inline")},
            group=group,
            mode="median",
        )
    m.group(
        p + "groups",
        "early.range.",
        {k: k for k in ("whole", "joint", "fuse", "inline")},
        group="all",
        mode="range",
    )
    m.group(
        p + "status",
        "early.",
        {"diagnostics": "diagnostic_inputs", "syntax": "syntax"},
        repeated_fuse=1,
    )
    for profile in ("debug", "opt"):
        m.group(
            p + "probes",
            "early.",
            {profile: ("parent_bp", from_bp)},
            mode="object",
            input="hello_" + profile,
        )
    m.group(
        p + "ui_summary",
        "early.ui.",
        {"n": ("revisions", grouped_integer), "shared": "same_output", "skip": "inline_ignored"},
        mode="compile",
    )
    m.group(
        p + "summary",
        "early.doc.",
        {"n": "cells", "fuse": "fuse_pass", "inline": "inline_pass"},
        group="rustdoc",
        mode="median",
        cap_bp=20,
    )
    m.group(
        p + "summary",
        "early.compiler.",
        {"n": "cells", "fuse": "fuse_pass", "inline": "inline_pass"},
        group="rustc",
        mode="median",
        cap_bp=20,
    )


def report():
    m = Numbers()
    for name in ("hello_debug", "hello_opt", "unused", "derive_doc", "path8", "path1"):
        fields = {k: (k + "_bp", from_bp) for k in ("last", "min", "max")}
        fields["parent"] = ("parent_add_bp", from_bp)
        if not name.startswith("path"):
            fields["service"] = ("service_add_bp", from_bp)
        m.group(
            "factorial/results/correspondence",
            "context." + name.replace("_", "-") + ".",
            fields,
            input=name,
            mode="link" if name.startswith("hello") else "shared",
        )
    parser_edits(m)
    liveness(m)
    diagnostics(m)
    partitioning(m)
    repeat_checks(m)
    transfer(m)
    matched_checks(m)
    paired_repeats(m)
    reuse_values(m)
    test_only_repeats(m)
    confirmed_choices(m)
    component_checks(m)
    later_observations(m)
    transfer_deletions(m)
    shared_scan(m)
    plateau(m)
    small_panels(m)
    fusion_recheck(m)
    mixed_builds(m)
    expanded_requirements(m)
    matched_subsets(m)
    interior_effects(m)
    paired_scan(m)
    collection_costs(m)
    paired_sources(m)
    byte_work(m)
    native_commands(m)
    reexport_costs(m)
    scale_test(m)
    width_test(m)
    earlier_sites(m)
    return m


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=ROOT / "manuscript/experiments.tex")
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    numbers = report()
    data = numbers.tex(header=False).encode()
    if args.verify:
        check(args.output.read_bytes() == data, "stale article measurements")
    else:
        args.output.write_bytes(data)
    print(len(numbers.rows), "local measurements", args.output)
