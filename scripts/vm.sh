#!/usr/bin/env sh
set -eu

PROJECT_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
export PYTHONPATH="$PROJECT_ROOT/src"
cd "$PROJECT_ROOT"

COMMAND=${1:-serve}
if [ "$COMMAND" = "test" ]; then
  exec python3 -m unittest discover -s tests -v
fi
exec python3 -m vajramesh "$COMMAND"
