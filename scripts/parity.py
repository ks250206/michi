"""Compare the same Router implementation across four HTTP runtimes."""
import http.client
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
ADDR = "127.0.0.1:18771"
CASES = [
    ("GET", "/docs/missing", {}, 404, b"No such page"),
    ("POST", "/legacy/item?q=1", {"x-http-method-override": "PATCH"}, 200, b"PATCH /item?q=1"),
    ("GET", "/hello", {}, 200, b"Hello, world"),
    ("GET", "/welcome/michi?n=2", {}, 200, b"Hello, michi #2"),
    ("GET", "/items/42", {}, 200, b"42"),
    ("POST", "/hello", {}, 405, b""),
    ("GET", "/missing", {}, 404, b"Not Found"),
    ("GET", "/private", {}, 401, b""),
    ("GET", "/private", {"authorization": "Bearer demo-only"}, 200, b"accepted"),
]
# Only the transport entry point differs. Append this adapter to the WASI source.
ADAPTER = """
async fn call(req: http.Request) -> Result[http.Response,String] effects { Async, Clock, Network, Console } {
  await handle(req, "http", req.header("host").unwrap_or("127.0.0.1:18771"))
}
async fn main() -> Result[Unit,String] effects { Async, Clock, Network, Console } {
  let server = await Http.listen("127.0.0.1:18771")?
  defer { let _ = await Http.close(server) }
  await web.serve_async(server, call, CASE_COUNT)
}
"""


def exercise(root, name, command):
    rows = []
    with subprocess.Popen(command, cwd=root) as process:
        try:
            for method, path, headers, code, body in CASES:
                for _ in range(1800):
                    if process.poll() is not None:
                        raise RuntimeError(f"{name} exited early")
                    conn = http.client.HTTPConnection(ADDR, timeout=10)
                    try:
                        conn.request(method, path, headers=headers)
                        break
                    except ConnectionRefusedError:
                        time.sleep(0.1)
                else:
                    raise TimeoutError(name)
                res = conn.getresponse()
                data = res.read()
                row = (res.status, data, res.getheader("x-michi"), res.getheader("allow"),
                       res.getheader("www-authenticate"), res.getheader("content-type"))
                conn.close()
                assert row[:3] == (code, body, "router"), (name, path, row)
                rows.append(row)
            print(name, "OK", flush=True)
            return rows
        finally:
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=10)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        src = ROOT / "examples/wasi"
        (root / "src").mkdir()
        (root / "shiki.toml").write_text((src / "shiki.toml").read_text().replace("../..", str(ROOT)))
        (root / "policy.json").write_text(json.dumps({"listen": [ADDR]}))
        shutil.copy(src / "spin.toml", root)
        source = (src / "src/main.shiki").read_text()
        main_file = root / "src/main.shiki"
        main_file.write_text("import std.web\n" + source + ADAPTER.replace("CASE_COUNT", str(len(CASES))))
        expected = exercise(root, "interpreter", ["shiki", "run", "--policy", "policy.json"])
        subprocess.run(["shiki", "build", "--target", "native", "-o", "parity"], cwd=root, check=True)
        assert exercise(root, "native", ["./parity", "--policy", "policy.json"]) == expected
        main_file.write_text(source)
        subprocess.run(["shiki", "build", "--target", "wasip2", "-o", "handler.wasm"], cwd=root, check=True)
        assert exercise(root, "wasmtime", ["wasmtime", "serve", "-O", "pooling-allocator=n",
                        "-S", "cli=n", "--addr", ADDR, "handler.wasm"]) == expected
        assert exercise(root, "spin", ["spin", "up", "--disable-pooling", "--listen", ADDR]) == expected


if __name__ == "__main__":
    main()
