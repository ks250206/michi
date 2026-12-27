#!/bin/sh
set -eu
cd "$(dirname "$0")/.."

shiki fmt --check .
shiki check
shiki test
shiki lint
for example in examples/*; do
  (cd "$example" && shiki check)
done
(cd examples/loopback && shiki run --policy policy.json)

# Each invalid consumer must fail for the intended type mismatch.
expect_type_mismatch() {
  if diagnostic=$(cd "scripts/fixtures/$1" && shiki check 2>&1); then
    echo "$1 unexpectedly passed shiki check" >&2
    exit 1
  fi
  case "$diagnostic" in
    *"${3:-SHK-T001}"*"$2"*) echo "$1 type mismatch rejected" ;;
    *) echo "$diagnostic" >&2; exit 1 ;;
  esac
}

SHIKI_FRONTEND=stage0 expect_type_mismatch wrong-state "expected Config, found Other"
SHIKI_FRONTEND=stage0 expect_type_mismatch wrong-local "expected Int, found String"
expect_type_mismatch wrong-json "does not implement michi_json.JsonHandler[main.Flag]" SHK-T007
