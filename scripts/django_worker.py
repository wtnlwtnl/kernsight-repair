"""One trusted benchmark archive and one trusted Django tree per interpreter."""

from __future__ import annotations

import ast
import gc
import hashlib
import importlib
import inspect
import json
import os
import sqlite3
import sys
import textwrap
import time
import traceback
from contextlib import redirect_stdout
from pathlib import Path


def initialize():
    package, suite = [Path(p).resolve(strict=True) for p in sys.argv[1:]]
    sys.path[:0] = [str(package), str(suite)]
    os.environ["DJANGO_SETTINGS_MODULE"] = "benchmarks.settings"
    import benchmarks
    import django

    if (
        Path(django.__file__).resolve() != package / "django/__init__.py"
        or Path(benchmarks.__file__).resolve() != suite / "benchmarks/__init__.py"
    ):
        raise RuntimeError("Loaded a different package")
    django.setup()
    from django.db import connection

    db = connection.settings_dict
    if db["ENGINE"] != "django.db.backends.sqlite3" or db["NAME"] != ":memory:":
        raise RuntimeError("Only the in-memory SQLite benchmark is supported")
    return {"python": sys.version.split()[0], "django": django.get_version()}


def check(ok):
    if not ok:
        raise ValueError("Incorrect benchmark output")


def database_probe(m, name, case):
    """Observe table postconditions, then exercise selectors on nonempty tables."""
    from django.db.models import Count

    book = m.Book
    objs = book.objects
    if name == "time_query_none":
        rows = list(objs.none())
        check(not rows)
        return rows
    rows = list(objs.order_by("id").values_list("id", "title"))
    if name in ("time_delete", "time_query_delete"):
        check(not rows)
    elif name == "time_save_new":
        check(rows == [(i, "Foo") for i in range(30)])
    elif name == "time_save_existing":
        check(rows == [(1, "Foo")])
    elif name == "time_query_get_or_create":
        for i in range(case.next_id, case.next_id + 3):
            obj, created = objs.get_or_create(id=i, defaults={"title": "again"})
            check(not created and obj.title == "hi")
    elif name in {"time_query_count", "time_query_get"}:
        check(len(rows) == 10 and objs.count() == 10)
        check(objs.get(id=1).title == "foobar_1")
        try:
            objs.get()
        except book.MultipleObjectsReturned:
            pass
        else:
            raise ValueError("Expected multiple records")
    elif name not in {
        "time_aggregate",
        "time_query_exists",
        "time_query_filter",
        "time_query_values",
        "time_query_order_by",
    }:
        raise ValueError("Missing table observation")
    # Some benchmark bodies discard every query result and use empty tables.
    # Exercise the same projection, order and filter APIs with two sentinel rows.
    objs.create(id=10001, title="Zulu")
    objs.create(id=10002, title="A & B")
    q = objs.filter(id__gte=10001)
    observed = list(q.order_by("title").values("id", "title"))
    check([v["id"] for v in observed] == [10002, 10001])
    check(q.filter(id=10001).exists() and not q.filter(id=10003).exists())
    totals = q.aggregate(Count("title"), Count("id"))
    check(totals == {"title__count": 2, "id__count": 2})
    return rows, observed, totals


def probe(m, case, name):
    """Run the original timed body once outside any timer, then inspect its effects."""
    fn = getattr(case, name)
    check(fn() is None)
    if hasattr(m, "Book"):
        return database_probe(m, name, case)
    if name in ("time_form_validate", "time_form_invalid"):
        f = case.form if name.endswith("validate") else case.invalid_form
        valid = f.is_valid()
        check(valid == (name == "time_form_validate"))
        return valid, f.errors.as_json(), f.cleaned_data
    if name == "time_form_clean":
        check(case.form_clean.cleaned_data == {"title": "hi"})
        return case.form_clean.cleaned_data, case.form_clean.errors.as_json()
    if name == "time_form_create":
        form = m.BookForm({"title": "a"})
        check(form.is_valid() and form.cleaned_data == {"title": "a"})
        return form.cleaned_data, list(form.fields)
    if name in ("time_small_form_render", "time_large_form_render"):
        small = "small" in name
        markup = str(case.form_render_small if small else case.form_render_large)
        check(markup.count("<input") == (1 if small else 10))
        return markup
    if name == "time_selectdatewidget":
        s = case.widget.render("widget", "2020-10-10", {})
        check(s.count("<select") == 3)
        return s
    if name == "time_template_compile":
        tree = ast.parse(textwrap.dedent(inspect.getsource(fn)))
        values = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant)]
        check(len(values) == 1)
        t = m.template.Template(values[0])
        s = t.render(m.template.Context({"vals": ["Z", "a&b"]}))
        check(s.count("Z") == 15 and s.count("a&amp;b") == 15)
        return s
    if name == "time_resolve":
        routes = []
        for path in ("basic/", "fallthroughview/", "replace/1"):
            choice = m.resolve("/url-resolve/" + path)
            routes.append((choice.url_name, choice.kwargs))
        check([a for a, b in routes] == ["basic", "catchall", "vars"])
        return routes
    if name == "time_multi_value_dict":
        # The original body may mutate the nested lists by reference.
        # Include that state in the digest and run the additional checks
        # on a fresh independent input.
        data = m.MultiValueDict(m.copy.deepcopy(case.update))
        check([data[k] for k in "abc"] == list("abc"))
        data.update(case.update)
        other = m.copy.deepcopy(data)
        for k in "abc":
            data[k] = k.upper()
        return case.case, list(data.lists()), list(other.lists())
    raise ValueError("No corresponding output probe")


def digest(data):
    body = json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(body.encode()).hexdigest()


def memory_copy():
    from django.db import connection

    snapshot = sqlite3.connect(":memory:")
    connection.connection.backup(snapshot)
    return snapshot


def restore(snapshot):
    from django.db import connection

    snapshot.backup(connection.connection)


class Runner:
    def __init__(self):
        self.pristine = None
        self.fixture = None
        self.attrs = None

    def load(self, full_name):
        path, cls, self.method = full_name.rsplit(".", 2)
        if self.fixture:
            self.fixture.close()
            self.fixture = None
        self.lib = importlib.import_module("benchmarks." + path)
        self.benchmark = getattr(self.lib, cls)
        if hasattr(self.lib, "Book") and self.method != "time_query_none":
            from django.contrib.contenttypes.models import ContentType
            from django.db import connection

            # The original setup issues one migration. Always start from
            # an empty database, including for subsequent functional probes.
            if self.pristine is None:
                connection.ensure_connection()
                self.pristine = memory_copy()
            restore(self.pristine)
            ContentType.objects.clear_cache()
            initial = self.benchmark()
            initial.setup()
            self.attrs = vars(initial).copy()
            if not all(type(v) is int for v in self.attrs.values()):
                raise ValueError("Unexpected database driver state")
            self.fixture = memory_copy()

    def instance(self):
        case = self.benchmark()
        if self.fixture is not None:
            restore(self.fixture)
            vars(case).update(self.attrs)
        else:
            case.setup()
        return case

    def observation(self, n):
        if type(n) is not int or not 1 <= n <= 1_000_000:
            raise ValueError("Unexpected number of repetitions")
        case = self.instance()
        fn = getattr(case, self.method)
        gc.disable()
        try:
            it = range(n)
            start = time.perf_counter_ns()
            for _ in it:
                fn()
            duration = time.perf_counter_ns() - start
        finally:
            gc.enable()
        return duration

    def execute(self, op, arg):
        if op == "load":
            self.load(arg)
            return arg
        if op == "time":
            return self.observation(arg)
        if op == "probe":
            self.load(arg)
            return [digest(probe(self.lib, self.instance(), self.method)) for _ in range(2)]
        raise ValueError("Unknown local command")


def main():
    with redirect_stdout(sys.stderr):
        info = initialize()
    print(json.dumps(info), flush=True)
    r = Runner()
    for line in sys.stdin:
        op, value = json.loads(line)
        try:
            with redirect_stdout(sys.stderr):
                result = r.execute(op, value)
            reply = {"ok": result}
        except Exception as e:  # noqa: BLE001 - report an upstream failure to the parent
            traceback.print_exc()
            reply = {"error": type(e).__name__}
        print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    main()
