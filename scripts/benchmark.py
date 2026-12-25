"""Measure table lookup, middleware dispatch and loopback HTTP separately."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import http.client
import json
import math
import os
from pathlib import Path
import platform
import socket
import statistics
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "examples/bench"
ADDR = "127.0.0.1:18772"
CMD = ["shiki", "run", "--policy", "policy.json", "--"]
MATRIX = [(n, size) for n in (1, 8) for size in (16, 16384)]
WARMUP = 10


def request(payload):
    start = time.perf_counter_ns()
    client = http.client.HTTPConnection(ADDR, timeout=10)
    try:
        client.request("POST", "/echo", payload)
        res = client.getresponse()
        ok = res.status == 200 and res.read() == payload
    except (OSError, http.client.HTTPException):
        ok = False
    finally:
        client.close()
    return (time.perf_counter_ns() - start) / 1e6, ok


def http_run(worker_count, size, count, process):
    payload = b"x" * size
    with ThreadPoolExecutor(worker_count) as pool:
        if not all(ok for _, ok in pool.map(request, [payload] * WARMUP)):
            raise RuntimeError("HTTP warmup failed")
        start = time.perf_counter()
        tasks = [pool.submit(request, payload) for _ in range(count)]
        peak = 0
        while not all(t.done() for t in tasks):
            status = Path(f"/proc/{process.pid}/status")
            if status.exists():
                for line in status.read_text().splitlines():
                    if line.startswith("VmRSS:"):
                        peak = max(peak, int(line.split()[1]))
            time.sleep(0.001)
        duration = time.perf_counter() - start
        results = [t.result() for t in tasks]
    ms = sorted(t for t, _ in results)
    stats = {f"p{q}_ms": round(ms[math.ceil(q * count / 100) - 1], 3) for q in [50, 95, 99]}
    return dict(stats, rps=round(count / duration, 2), peak_rss_kib=peak,
                error_rate=sum(not ok for _, ok in results) / count)


def trial(count):
    output = subprocess.check_output(CMD + ["routes", str(count)], cwd=APP, text=True, timeout=300)
    routing = {key: int(ns) for key, ns in (row.split() for row in output.splitlines())}
    assert len(routing) == 24
    total = (count + WARMUP) * len(MATRIX)
    with subprocess.Popen(CMD + ["serve", str(total)], cwd=APP) as proc:
        try:
            for _ in range(600):
                if proc.poll() is not None:
                    raise RuntimeError("server exited early")
                try:
                    with socket.create_connection(("127.0.0.1", 18772), timeout=0.1):
                        break
                except OSError:
                    time.sleep(0.1)
            else:
                raise TimeoutError(ADDR)
            rows = {f"{n}/{size}": http_run(n, size, count, proc) for n, size in MATRIX}
            if proc.wait(timeout=10):
                raise RuntimeError("server failed")
        finally:
            if proc.poll() is None:
                proc.terminate()
    return {"routing_ns": routing, "http": rows}


def detect(trials, baseline):
    issues = []
    for key in trials[0]["routing_ns"]:
        def cost(rows):
            return statistics.median(t["routing_ns"][key] for t in rows)
        if cost(trials) > 1.25 * cost(baseline):
            issues.append(f"{key} routing")
    for key in trials[0]["http"]:
        for field in ("p95_ms", "rps", "peak_rss_kib"):
            def metric(rows):
                return statistics.median(t["http"][key][field] for t in rows)
            ratio = metric(trials) / max(metric(baseline), 0.001)
            if (ratio < 0.8 if field == "rps" else ratio > 1.25):
                issues.append(f"{key} {field}")
    return issues


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--against", type=Path)
    opts = parser.parse_args()
    if opts.count < 1 or opts.trials < 1:
        parser.error("expected positive counts")
    baseline = json.loads(opts.against.read_text()) if opts.against else None
    result = dict(target="Interpreter", platform=platform.platform(), cpu_count=os.cpu_count(),
                  cpu=next((s.split(":")[-1].strip() for s in Path("/proc/cpuinfo").read_text().splitlines()
                            if s.startswith("model name")), platform.machine()),
                  version=subprocess.check_output(["shiki", "--version"], text=True).strip(),
                  python=platform.python_version(), count=opts.count, http_warmup=WARMUP,
                  routing_warmup=5, trials=[trial(opts.count) for _ in range(opts.trials)])
    opts.output.write_text(json.dumps(result, indent=2) + "\n")
    if any(m["error_rate"] for t in result["trials"] for m in t["http"].values()):
        raise SystemExit("HTTP errors")
    if baseline:
        problems = detect(result["trials"], baseline["trials"])
        if problems:
            raise SystemExit("check regressions: " + ", ".join(problems))
