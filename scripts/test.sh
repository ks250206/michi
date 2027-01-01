#!/bin/sh
set -eu
cd "$(dirname "$0")/.."

# The optional effects package requires the v0.14.3 parser.
for dir in src tests examples scripts typed; do shiki fmt --check "$dir"; done
shiki test
shiki lint
# Keep the host interpreter path tested independently of the Stage 2 extension.
export SHIKI_FRONTEND=stage0
shiki check
shiki test
for example in examples/*; do
  if [ "$example" = examples/typed ]; then
    (cd "$example" && SHIKI_FRONTEND=stage2 shiki check)
  else
    (cd "$example" && shiki check)
  fi
done
sh examples/dispatch/run.sh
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

expect_type_mismatch wrong-effect "Random effect" SHK-E001
expect_type_mismatch wrong-state "expected Config, found Other"
expect_type_mismatch wrong-local "expected Int, found String"
expect_type_mismatch wrong-endpoint "expected String, found Int"
SHIKI_FRONTEND=stage2 expect_type_mismatch wrong-json "does not implement michi_json.JsonHandler[main.Flag]" SHK-T007
