#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

exec conda run -n LangC --no-capture-output python indexer.py "$@"
