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
    "kensa": "2b01c38ccba37c76d56241f3348d01b8eff2c96a",
    "keiyaku": "5810ea7df360a79122f45a6de4206c52ba91272c",
    "shazo": "054fafabeddf2ee058605e733efaf339f983ddaa",
    "sekisho": "c1d305e2888dff8c22ac76956bdc01d0f92e5679",
    "tehai": "62e5581ca8ff4ea906b1b22e1a765ef6aa1ee8a0",
    "hikyaku": "e2e2a7d35395329c06434f150a773ee18135c1dc",
    "kura": "249e9f73a0b99465c7498f601e94ea3f27843c78",
    "shiki-ext": "139d903879975ee970a5f82ebf2e3b7859e6b712",
    "shiki-examples": "5d13193b6b39b6fe95342978a96d413dda8b9b0b",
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
