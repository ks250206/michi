#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
scripts/test.sh
export SHIKI_FRONTEND=stage0
python3 scripts/api_check.py
python3 scripts/test_ssg.py
python3 scripts/test_contract.py
(cd examples/proxy && timeout 60 shiki run --policy policy.json)
(cd examples/pages && shiki run) | python3 scripts/ssg.py "$tmp/pages"
test -s "$tmp/pages/people/mika/index.html"
