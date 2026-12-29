#!/usr/bin/env bash
# The learner's route with a container engine: the starter fails, the solution passes, and its stack runs.
set -uo pipefail
top="$PWD"
mkdir -p evidence
root="$RUNNER_TEMP/p02lab"
cd lab || exit 1
{
  python -B lab.py P02 setup --root "$root"; echo "[setup exit $?]"
  python -B lab.py P02 check --root "$root"; echo "[starter exit $?]"
  bash solutions/p02/solve.sh "$root"; echo "[solve exit $?]"
  python -B lab.py P02 check --root "$root"; echo "[solution exit $?]"
  cd "$root/ub-stack" || exit 1
  docker compose run --rm loader; echo "[loader exit $?]"
  docker compose down -v > /dev/null 2>&1
} 2>&1 | tee "$top/evidence/lab.txt"
