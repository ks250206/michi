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

# This intentionally ill-typed consumer must fail for the state mismatch.
if diagnostic=$(cd scripts/fixtures/wrong-state && shiki check 2>&1); then
  echo "wrong state type unexpectedly passed shiki check" >&2
  exit 1
fi
case "$diagnostic" in
  *SHK-T001*"expected Config, found Other"*) echo "state type mismatch rejected" ;;
  *) echo "$diagnostic" >&2; exit 1 ;;
esac
