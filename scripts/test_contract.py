"""Check reproducibility, schema, type safety and both clients against Shiki."""
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time

from generate import generate
from openapi_spec_validator import validate
import json

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "examples/contract"


def run(*args, cwd=APP):
    subprocess.run(args, cwd=cwd, check=True, timeout=90)


def test_contract():
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        generate(APP / "api.json", target)
        for f in ["openapi.json", "src/generated.shiki", "sdk.ts"]:
            assert (target / f).read_bytes() == (APP / f).read_bytes(), f
        validate(json.loads((target / "openapi.json").read_text()))
        manifest = (APP / "shiki.toml").read_text().replace("../..", str(ROOT))
        (target / "shiki.toml").write_text(manifest)
        main = (APP / "src/main.shiki").read_text()
        for old, new in [('id: "日本 +"', 'id: 42'), ("input: api.CreateInput", "input: api.RenameInput")]:
            assert old in main
            (target / "src/main.shiki").write_text(main.replace(old, new))
            check = subprocess.run(["shiki", "check"], cwd=target, capture_output=True, text=True)
            assert check.returncode and "SHK-T" in check.stderr + check.stdout, check
        run("shiki", "run", "--policy", "policy.json")
        shutil.copy(APP / "smoke.ts", target)
        run("tsc", "--strict", "--target", "es2022", "--module", "commonjs",
            "sdk.ts", "smoke.ts", cwd=target)
        with subprocess.Popen(["shiki", "run", "--policy", "policy.json", "--", "sdk"], cwd=APP) as p:
            try:
                for _ in range(1800):
                    if p.poll() is not None:
                        raise RuntimeError("server exited before listen")
                    try:
                        with socket.create_connection(("127.0.0.1", 18770), timeout=0.1):
                            break
                    except OSError:
                        time.sleep(0.1)
                else:
                    raise TimeoutError("contract server")
                run("node", "smoke.js", cwd=target)
                assert p.wait(timeout=10) == 0
            finally:
                if p.poll() is None:
                    p.terminate()


if __name__ == "__main__":
    test_contract()
