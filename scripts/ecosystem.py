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
    "kensa": "88fca21072e3f5e7cae73b3e76b84921fc6dabcd",
    "keiyaku": "c6cb6f657767ce37810b421d979604c74ff23aee",
    "shazo": "36f38d85d0b0634cd8fa2b896e724dce74cdd762",
    "sekisho": "1ce56025725f35a676218baac9a9ef6c5d631786",
    "tehai": "ab002e5539641066f3dbfe5806f7714a58c070f4",
    "hikyaku": "03566e09b7b4ff44fb8bae261006d466ab3d15e3",
    "kura": "e0c12d864525cc9b82527a42cf9cacf43c049a2a",
    "shiki-ext": "8ea44925e4ab95fea73411e8a1f31b406c1140dd",
    "shiki-examples": "ffa67fe8171609075eff91ac0e37d7f22c9e72a1",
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
        for name in ("observe", "observe_michi"):
            shutil.copytree(root / "shiki-ext" / name, root / name)
        bind(root / "keiyaku", ["kensa"])
        bind(root / "sekisho", ["michi"])
        bind(root / "observe_michi", ["michi", "observe"])
        bind(root / "hikyaku", ["tehai"])
        bind(root / "api", ["michi", "keiyaku", "kensa", "sekisho", "shazo", "tehai",
                             "hikyaku", "kura", "observe", "observe_michi"])


if __name__ == "__main__":
    main()
