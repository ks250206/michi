#!/bin/sh
set -eu
example=$(cd "$(dirname "$0")" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp "$example/policy.json" "$tmp/"
touch "$tmp/data.db"
(cd "$tmp" && shiki run --target native "$example" --policy policy.json)
