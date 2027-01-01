#!/bin/sh
set -eu
cd "$(dirname "$0")/.."

# Effect parameters are available in the distributed Stage 2 frontend.
export SHIKI_FRONTEND=stage2
shiki fmt --check effects
if diagnostic=$(cd effects/missing-effect && shiki check 2>&1); then
  echo "missing Database effect unexpectedly passed" >&2
  exit 1
fi
case "$diagnostic" in
  *SHK-E001*"Database effect"*) echo "missing Database effect rejected" ;;
  *) echo "$diagnostic" >&2; exit 1 ;;
esac
sh effects/example/run.sh
echo "effectful HTTP handlers OK"
