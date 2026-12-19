"""One DuckDB release per Python interpreter. Read only identifiers for fixed SQL queries."""

from __future__ import annotations

import importlib.util
import json
import sys
import time
from pathlib import Path

import duckdb


def templates():
    p = Path(__file__).resolve().parents[1] / "kernsight/queries.py"
    module = importlib.util.spec_from_file_location("queries", p)
    source = importlib.util.module_from_spec(module)
    module.loader.exec_module(source)
    return source


def server(out):
    q = templates()
    con = duckdb.connect(
        config={
            "threads": 1,
            "enable_external_access": False,
            "memory_limit": "384MB",
            "max_temp_directory_size": "0B",
        }
    )
    try:
        for stmt in q.DDL:
            con.execute(stmt)
        con.execute("SET enable_progress_bar=false")
        version = con.execute("PRAGMA version").fetchall()
        settings = con.execute(
            """SELECT name,value FROM duckdb_settings() WHERE name IN
            ('threads','memory_limit','max_temp_directory_size','enable_external_access')
            ORDER BY name"""
        ).fetchall()
        out({"version": version[0], "settings": dict(settings)})
        for line in sys.stdin:
            keys, mask, token, timed = json.loads(line)
            if (
                type(mask) is not int
                or type(timed) is not bool
                or not 1 <= len(keys) <= 3
                or not 0 <= mask < 2 ** len(keys)
                or len(set(keys)) != len(keys)
            ):
                raise ValueError("Incorrect arm or workload")
            program = [q.statements(k, token, bool(mask & (1 << j))) for j, k in enumerate(keys)]
            times, values = [], []
            for stage in program:
                rows = []
                start = time.perf_counter_ns() if timed else 0
                for stmt in stage:
                    rows.extend(con.execute(stmt).fetchall())
                elapsed = time.perf_counter_ns() - start if timed else 0
                times.append(elapsed)
                values.append(rows)
            out([times, values])
    finally:
        con.close()


if __name__ == "__main__":
    server(lambda msg: print(json.dumps(msg, allow_nan=False, separators=(",", ":")), flush=True))
