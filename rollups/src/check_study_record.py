"""Check the chronology and optionally compare every initial note with local Git history."""

import argparse
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERN = re.compile(
    r"^\| (\d\d \d\d:\d\d:\d\d) \| \[\x60([a-f0-9]{8})\x60\]\("
    r"https://github\.com/wtnlwtnl/kernsight-repair/blob/([a-f0-9]{40})/rollups/([^)]+)\) "
    r"\| ([^|]+) \| \[([^\]]+)\]\(([^)]+)\) \|$",
    re.M,
)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, encoding="utf8").splitlines()


def verify(history):
    doc = (ROOT / "STUDY_RECORD.md").read_text(encoding="utf8")
    entries = PATTERN.findall(doc)
    if not entries or len(entries) != len(re.findall(r"^\| \d", doc, re.M)):
        raise ValueError("unparsed entry")
    if history and git("rev-parse", "--is-shallow-repository") != ["false"]:
        raise ValueError("the optional Git check requires complete branch history")
    last = ""
    seen = set()
    for timestamp, short, commit, name, title, label, target in entries:
        if (
            short != commit[:8]
            or not name == label == target
            or name in seen
            or not re.fullmatch(r"[a-zA-Z0-9/_-]+\.md", name)
            or not (ROOT / name).is_file()
            or timestamp < last
        ):
            raise ValueError("check entry for " + name)
        datetime.strptime("2026-12-" + timestamp, "%Y-%m-%d %H:%M:%S")
        seen.add(name)
        last = timestamp
        if history:
            info = git("log", "--reverse", "--diff-filter=A", "--format=%H %ct", "--", name)
            if not info:
                raise ValueError("no history for " + name)
            first, epoch = info[0].split()
            stamp = datetime.fromtimestamp(int(epoch), timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            if commit != first or stamp != "2026-12-" + timestamp:
                raise ValueError("incorrect origin or date for " + name)
            original = git("show", commit + ":rollups/" + name)[0].removeprefix("# ").strip()
            if original.replace(" | ", ". ") != title:
                raise ValueError("initial title differs for " + name)
    print(
        len(entries),
        "entries verified",
        "against local Git history" if history else "in release order",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--history", action="store_true")
    verify(p.parse_args().history)
