"""Small profiling example using only the two accompanying teaching modules."""

import importlib.util
import json
from pathlib import Path

from kernsight.profiles import capture


def example():
    catalog = list(range(5000))
    wanted = list(reversed(catalog))
    out = Path("runs/preview")
    out.mkdir(parents=True, exist_ok=True)
    for name in ["previous", "current"]:
        root = Path(__file__).resolve().parent / name
        spec = importlib.util.spec_from_file_location("orders", root / "orders.py")
        orders = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(orders)
        values, profile = capture(
            root,
            ["orders.py"],
            "unique-5000-reversed",
            lambda orders=orders: orders.positions(wanted, catalog),
        )
        if values != wanted:
            raise ValueError("Unexpected order on the sample")
        (out / (name + ".json")).write_text(json.dumps(profile, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    example()
