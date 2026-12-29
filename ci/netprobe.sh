#!/usr/bin/env bash
# Which addresses reach the database from another container on the Compose network?
for target in oracle:1521 127.0.0.1:1521 127.0.0.1:1522; do
    if timeout 3 bash -c "</dev/tcp/${target%:*}/${target#*:}" 2>/dev/null; then
        echo "$target  connected"
    else
        echo "$target  refused or unreachable"
    fi
done
