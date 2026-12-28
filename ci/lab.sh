#!/usr/bin/env bash
# The learner's route on a machine with Docker: the starter must fail and the solution must pass.
set -uo pipefail
top="$PWD"
mkdir -p evidence
root="$RUNNER_TEMP/p01lab"
cd lab || exit 1
{
  python -B lab.py P01 setup --root "$root"; echo "[setup exit $?]"
  python -B lab.py P01 check --root "$root"; echo "[starter exit $?]"
  bash solutions/p01/solve.sh "$root"; echo "[solve exit $?]"
  python -B lab.py P01 check --root "$root"; echo "[solution exit $?]"
} 2>&1 | tee "$top/evidence/lab.txt"

# docker run --init: a small init program becomes process 1 and passes the stop signal on.
cd "$top/docker" || exit 1
printf 'FROM %s\nCOPY slow_load.py /app/\nCMD ["python", "/app/slow_load.py"]\n' \
  python:3.14.10-slim-trixie@sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604 > sig.Dockerfile
docker build -q -f sig.Dockerfile -t sig:exec . > /dev/null
{
  echo '$ docker run -d --init --name with-init sig:exec; docker stop with-init'
  docker run -d --init --name with-init sig:exec > /dev/null; sleep 3; docker stop with-init > /dev/null
  docker inspect --format 'exit {{.State.ExitCode}}' with-init
} 2>&1 | tee "$top/evidence/init.txt"
