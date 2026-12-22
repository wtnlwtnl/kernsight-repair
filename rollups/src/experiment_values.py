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
