"""Reviewable API snapshot using the pinned Shiki public documentation format."""
import difflib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "docs/public-api.json"


def signatures(doc):
    return json.dumps({
        group: {entry.get("qualifiedName", entry["name"]): entry["signature"] for entry in doc[group]
                if entry["signature"].startswith("pub ")}
        for group in ("types", "functions", "reexports", "constants")
    }, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


if __name__ == "__main__":
    doc = json.loads(subprocess.check_output(["shiki", "doc", "--format", "json"], cwd=ROOT))
    current = signatures(doc)
    if sys.argv[1:] == ["--update"]:
        SNAPSHOT.write_text(current)
    elif current != SNAPSHOT.read_text():
        print("".join(difflib.unified_diff(SNAPSHOT.read_text().splitlines(True),
                                           current.splitlines(True), "baseline", "current")))
        raise SystemExit("public API changed; review before updating the snapshot")
