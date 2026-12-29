#!/usr/bin/env bash
# Usage: bash solve.sh <lab root>
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
repo="$1/ub-stack"
cp "$here/compose.yaml" "$here/gate.py" "$here/.gitignore" "$repo/"
printf '%s\n' "Oracle error the first schema step reported (ORA- and five digits): ORA-12514" \
    "Volumes left after docker compose down: 1" "Volumes left after docker compose down -v: 0" > "$repo/answers.txt"
