import json
import unittest

from ui_results import (
    EDITION,
    EXCLUDED,
    HERE,
    IGNORED_DIR,
    PREFIX,
    batches,
    command,
    cross_check,
    evaluate,
    failure_comparison,
    panic_files,
    panic_options,
    read,
    stream,
)


def example():
    records = [dict(type="suite", event="started", test_count=3)]
    for note, op in (("a.rs", "ok"), ("b.rs#one", "failed"), ("b.rs#two", "ignored")):
        records.append(dict(type="test", event="started", name=PREFIX + note))
        records.append(dict(type="test", event=op, name=PREFIX + note, stdout="scratch path"))
    records.append(dict(type="suite", event="failed", passed=1, failed=1, ignored=1, exec_time=42.0))
    return stream("\n".join(json.dumps(x) for x in records))


class DriverTests(unittest.TestCase):
    def test_failure_footer(self):
        messages = [
            dict(type="suite", event="started", test_count=1),
            dict(type="test", event="started", name=PREFIX + "a.rs"),
            dict(type="test", event="failed", name=PREFIX + "a.rs", stdout="bad\u2028data"),
            dict(type="suite", event="failed", passed=0, ignored=0, failed=1),
        ]
        source = "\n".join(json.dumps(v, ensure_ascii=False) for v in messages)
        parsed = stream(source + "\nSome tests failed in compiletest suite=ui mode=ui\n")
        self.assertEqual(evaluate(["a.rs"], parsed, 1), {"a.rs": "failed"})
        self.assertRaises(ValueError, stream, source + "\nUnknown text")
        self.assertRaises(
            ValueError,
            stream,
            source.replace('"event": "failed"', '"event": "ok"')
            + "\nSome tests failed in compiletest suite=ui mode=ui",
        )

    def test_revision_and_suppression(self):
        records = example()
        self.assertEqual(
            evaluate(["a.rs", "b.rs"], records, 1),
            {"a.rs": "ok", "b.rs#one": "failed", "b.rs#two": "ignored"},
        )
        self.assertNotIn("scratch path", str(records))
        self.assertNotIn("exec_time", str(records))
        self.assertEqual(len(records[4]["output_sha256"]), 64)

    def test_incomplete_or_inconsistent(self):
        data = example()
        for missing in range(len(data)):
            with self.assertRaises(ValueError):
                evaluate(["a.rs", "b.rs"], data[:missing] + data[missing + 1 :], 1)
        with self.assertRaises(ValueError):
            evaluate(["a.rs"], data, 1)
        with self.assertRaises(ValueError):
            evaluate(["a.rs", "b.rs"], data, 0)
        with self.assertRaises(ValueError):
            evaluate(["a.rs", "b.rs"], data[:-1] + [dict(data[-1], ignored=0)], 1)

    def test_failure_only_comparison(self):
        key = "b.rs#one"
        failures = {("whole", key): "a"}
        self.assertEqual(failure_comparison(failures, key), "")
        for digest, verdict in (("a", "same"), ("b", "different")):
            failures["joint", key] = digest
            self.assertEqual(failure_comparison(failures, key), verdict)
        events = example()
        events[4].pop("output_sha256")
        with self.assertRaises(ValueError):
            evaluate(["a.rs", "b.rs"], events, 1)

    def test_link_and_execution_have_distinct_denominators(self):
        first = dict(file="r.rs", revision="a", whole="failed", joint="failed")
        second = dict(file="r.rs", revision="b", whole="failed", joint="ok")
        started = [first, second]
        linked = [dict(first, whole="ok", joint="ok"), second]
        controls = [
            dict(test="r.rs#b", whole="failed", joint="ok", run_whole="ok", run_joint="failed")
        ]
        rows = cross_check(started, linked, controls, controls)
        self.assertEqual(sum(r["cases"] for r in rows), 4)
        self.assertEqual(sum(r["cases"] for r in rows if r["linked_auto"] == "not_run"), 2)
        self.assertIn(
            dict(
                label="joint",
                no_link="ok",
                linked="ok",
                no_link_auto="failed",
                linked_auto="failed",
                cases=1,
            ),
            rows,
        )
        for broken in (
            [],
            controls + controls,
            [dict(controls[0], test="r.rs#absent")],
            [dict(controls[0], whole="ok")],
        ):
            with self.assertRaises(ValueError):
                cross_check(started, linked, controls, broken)
        with self.assertRaises(ValueError):
            cross_check(started, linked[::-1], controls, controls)
        with self.assertRaises(ValueError):
            cross_check(started[:1], linked[:1], controls, controls)

    def test_fixed_menu(self):
        spec = read(HERE)
        names = [name for _, batch in batches(spec["files"]) for name in batch]
        self.assertEqual(len(names), 2110)
        self.assertEqual(sorted(set(names)), spec["files"])
        self.assertNotIn(EXCLUDED, names)
        skipped = [name for name in names if name.startswith(IGNORED_DIR)]
        self.assertEqual(len(skipped), 6)
        self.assertEqual(len(evaluate(["a.rs", "b.rs", *skipped], example(), 1)), 3)
        with self.assertRaises(ValueError):
            evaluate(["a.rs", "b.rs", "other.rs"], example(), 1)
        self.assertFalse(any("/auxiliary/" in n for n in names))
        options = command(spec)
        self.assertIn("--run=never", options)
        self.assertIn("--exact", options)
        self.assertNotIn("--bless", options)
        self.assertEqual(len(panic_files()), 20)
        self.assertEqual(len(EDITION.keys() | panic_files().keys()), 22)
        self.assertTrue(EDITION.keys() < set(names))
        auto = panic_options(spec)
        self.assertIn("--run=auto", auto)
        self.assertEqual(len(set(auto) ^ set(options)), 2)
