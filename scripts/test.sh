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
