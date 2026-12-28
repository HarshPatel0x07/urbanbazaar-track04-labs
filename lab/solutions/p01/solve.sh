#!/usr/bin/env bash
# Usage: bash solve.sh <lab folder>
set -eu
here=$(cd "$(dirname "$0")" && pwd)
cp "$here/Dockerfile" "$1/ub-loader/Dockerfile"
cp "$here/.dockerignore" "$1/ub-loader/.dockerignore"
cp "$here/answers.txt" "$1/answers.txt"
