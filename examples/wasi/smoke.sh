#!/bin/sh
set -eu
cd "$(dirname "$0")"
shiki build --target wasip2 -o handler.wasm
addr=127.0.0.1:18764
case "${1:-wasmtime}" in
  wasmtime) wasmtime serve -S cli=n --addr "$addr" handler.wasm & ;;
  spin) spin up --listen "$addr" & ;;
  *) echo "usage: $0 [wasmtime|spin]" >&2; exit 2 ;;
esac
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" || true' EXIT
i=0
until curl -s -o /dev/null --max-time 2 "http://$addr/health"; do
  kill -0 "$pid"
  i=$((i+1))
  test "$i" -lt 100
  sleep 0.1
done
test "$(curl -fsS --max-time 5 "http://$addr/hello?name=ignored")" = "Hello, world"
test "$(curl -fsS --max-time 5 "http://$addr/hello/michi")" = "Hello, michi"
test "$(curl -sS -o /dev/null --max-time 5 -w '%{http_code}' "http://$addr/missing")" = 404
echo "michi on ${1:-wasmtime} OK"
