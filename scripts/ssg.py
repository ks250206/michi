"""Publish the JSON array from michi.pages.snapshots in a fresh directory."""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from urllib.parse import unquote


def filename(url, flat):
    if url == "/":
        return Path("index.html")
    if not url.startswith("/") or any(c in url for c in "?#\\"):
        raise ValueError(f"invalid page URL {url!r}")
    parts = [unquote(s, errors="strict") for s in url.removesuffix("/")[1:].split("/")]
    if any(not re.fullmatch(r"[\w-][\w.-]*", s) or s.endswith(".") for s in parts):
        raise ValueError(f"unsafe page URL {url!r}")
    base = Path(*parts)
    return base.with_name(base.name + ".html") if flat else base / "index.html"


def publish(pages, output, flat=False):
    files = {}
    for page in pages:
        name = filename(page["path"], flat)
        if name in files:
            raise ValueError(f"duplicate page {name}")
        files[name] = page["html"]
    if os.path.lexists(output):
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        root = Path(tmp) / "pages"
        root.mkdir()
        for name, html in files.items():
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("x", encoding="utf-8", newline="") as handle:
                handle.write(html)
        root.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--flat", action="store_true")
    options = parser.parse_args()
    publish(json.load(sys.stdin), options.output, options.flat)
