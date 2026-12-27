#!/usr/bin/env bash
# A long job that cleans up when asked to stop. Usage: bash job.sh
trap 'echo "TERM received: removing demo.lock"; rm -f demo.lock; exit 143' TERM
echo $$ > demo.lock
echo "job started, demo.lock written"
while true; do sleep 1; done
