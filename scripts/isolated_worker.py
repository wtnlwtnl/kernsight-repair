"""Exactly one Django test label in a trusted isolated checkout."""

import json
import os
import runpy
import sys
from contextlib import redirect_stdout
from pathlib import Path


def main():
    label, package, tests = sys.argv[1:]
    if label not in ("forms_tests", "model_fields"):
        raise ValueError("Unsupported test module")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import forms_worker as worker

    runner = runpy.run_path

    def select(path, **kwargs):
        if sys.argv[-2:] != ["forms_tests", "model_fields"]:
            raise ValueError("Different runner")
        sys.argv[-2:] = [label]
        return runner(path, **kwargs)

    runpy.run_path = select
    sys.path[:0] = [package, tests]
    import django

    if Path(django.__file__).resolve() != Path(package) / "django/__init__.py":
        raise ValueError("Unexpected import binding")
    with redirect_stdout(sys.stderr):
        record = worker.observe_suite(Path(tests))
    print(json.dumps(record, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    os.environ["TZ"] = "UTC"
    main()
