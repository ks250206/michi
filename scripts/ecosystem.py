"""Run downstream packages with the local michi sources in a temporary workspace."""
import argparse
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
REVISIONS = {
    "kensa": "f5a81e710219eff942d804a4db6fa757c2a32ef0",
    "keiyaku": "ca61ea335e79dfd93522b09aef31c2f6349f2047",
    "shazo": "3b5739c780629f36eacfcc62b94a68aa0b01497b",
    "sekisho": "7e378a1ee3cc8e0a6a35f3cac0fd5aa7b0fdbc89",
    "shiki-examples": "460ab34b90089cb7bf2ba9f5207cdb29cde10186",
}


def run(cwd, *args):
    print(cwd.name, *args, flush=True)
    subprocess.run(args, cwd=cwd, check=True)


def checkout(root, name, revision):
    folder = root / name
    run(root, "git", "init", "-q", name)
    run(folder, "git", "fetch", "--depth=1", "--no-tags",
        f"https://github.com/ks250206/{name}.git", revision)
    run(folder, "git", "checkout", "-q", "--detach", "FETCH_HEAD")
    run(folder, "git", "rev-parse", "HEAD")


def bind(folder, names):
    manifest = folder / "shiki.toml"
    source = manifest.read_text()
    for name in names:
        source, count = re.subn(rf"^{name}\s*=.*$", f'{name} = {{ path = "../{name}" }}',
                                source, flags=re.MULTILINE)
        if count != 1:
            raise ValueError(f"expected one dependency on {name} in {manifest}")
    if set(tomllib.loads(source)["dependencies"]) != set(names):
        raise ValueError(f"review changed dependencies in {manifest}")
    manifest.write_text(source)
    run(folder, "shiki", "lock")
    run(folder, "shiki", "check", "--locked")
    run(folder, "shiki", "test")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--latest", action="store_true", help="test current upstream branches")
    options = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        shutil.copytree(ROOT / "src", root / "michi/src")
        shutil.copy(ROOT / "shiki.toml", root / "michi")
        for name, revision in REVISIONS.items():
            checkout(root, name, "HEAD" if options.latest else revision)
        shutil.copytree(root / "shiki-examples/room-booking/api", root / "api")
        bind(root / "keiyaku", ["kensa"])
        bind(root / "sekisho", ["michi"])
        bind(root / "api", ["michi", "keiyaku", "kensa", "sekisho", "shazo"])


if __name__ == "__main__":
    main()
