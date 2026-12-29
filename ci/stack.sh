#!/usr/bin/env bash
# Run Rohan's first Compose file and the repaired one on a hosted runner, and save every command with its output.
# Folders: first/ (the lab's starting state) and stack/ (the model solution). loader image: ub-loader:1.1.0.
set -uo pipefail
top="$PWD"
mkdir -p "$top/evidence"
OUT=""
file() { OUT="$top/evidence/$1.txt"; : > "$OUT"; }
say() {
    printf '$ %s\n' "$1" >> "$OUT"
    bash -c "$1" >> "$OUT" 2>&1
    printf '[exit %s]\n' "$?" >> "$OUT"
}
ready() {
    for i in $(seq 1 120); do
        docker compose exec -T oracle healthcheck.sh > /dev/null 2>&1 && return 0
        sleep 2
    done
    echo "database never became ready" >> "$OUT"
    return 1
}
ORACLE=gvenzl/oracle-free:23.26.4-slim-faststart@sha256:cebd977833411a42170777d8e9ccf616a028a2bb137ae96498354ab6c7510268

file versions
say "docker version --format 'Engine {{.Server.Version}}'"
say 'docker compose version'
say 'podman --version'
docker pull -q "$ORACLE" > /dev/null
say "docker image inspect --format 'User={{.Config.User}} Volumes={{json .Config.Volumes}} Healthcheck={{json .Config.Healthcheck}}' $ORACLE"

# ----- Rohan's first file -----
cd "$top/first" || exit 1
mkdir -p secrets out
echo 'Practice_App_1' > secrets/app_password.txt
file first
say 'docker compose config -q'
say 'docker compose up -d 2>&1 | grep -v Pull'
for i in $(seq 1 90); do
    [ "$(docker inspect -f '{{.State.Status}}' ub-load-init_schema-1 2>/dev/null)" = exited ] && break
    sleep 1
done
say "docker compose ps -a --format 'table {{.Service}}\t{{.State}}\t{{.ExitCode}}'"
say 'docker compose logs --no-log-prefix init_schema'
say 'docker compose port oracle 1521'
say "docker compose config | grep -i password"
say "docker image inspect --format '{{index .RepoDigests 0}}' gvenzl/oracle-free:23-slim-faststart"
ready
say 'docker compose run --rm init_schema'
say 'python ops/load_order.py feed/feed.jsonl'
say 'docker compose stop oracle'
say 'docker compose start oracle'
ready
say 'python ops/load_order.py --count'
say 'docker compose down 2>&1'
say 'docker compose up -d 2>&1'
ready
say 'python ops/load_order.py --count 2>&1 | grep -E "ORA-|feed_line" | tail -2'
docker compose down -v > /dev/null 2>&1

# ----- the repaired file -----
cd "$top/stack" || exit 1
mkdir -p secrets out
printf 'p%s\n' "$(openssl rand -hex 12)" > secrets/oracle_password.txt
printf 'p%s\n' "$(openssl rand -hex 12)" > secrets/app_password.txt
chmod 700 secrets
chmod 644 secrets/*.txt
file health
say 'docker compose config -q'
say 'docker compose up -d oracle 2>&1'
start=$(date +%s)
last=""
for i in $(seq 1 240); do
    now=$(docker inspect -f '{{.State.Health.Status}}' ub-load-oracle-1)
    [ "$now" != "$last" ] && echo "after $(( $(date +%s) - start )) s: $now" >> "$OUT"
    last=$now
    [ "$now" = healthy ] && break
    sleep 1
done
say "docker inspect -f '{{range .State.Health.Log}}exit {{.ExitCode}}; {{end}}' ub-load-oracle-1"
say "docker compose ps oracle --format 'table {{.Service}}\t{{.Status}}'"
say "docker stats --no-stream --format '{{.Name}} uses {{.MemUsage}}' ub-load-oracle-1"
docker compose down -v > /dev/null 2>&1

file run
say 'docker compose run --rm loader'
say "docker compose ps -a --format 'table {{.Service}}\t{{.State}}\t{{.ExitCode}}'"
say 'docker compose logs --no-log-prefix init_schema'
say 'docker compose run --rm loader /data/feed_cut.jsonl'
say 'docker compose up -d --wait 2>&1'
say 'python ops/load_order.py feed/feed.jsonl'
say 'python ops/load_order.py feed/feed.jsonl'

file network
cp "$top/ci/netprobe.sh" ops/
say 'docker compose port oracle 1521'
say "ss -ltn | grep 1522"
say 'docker compose run --rm --no-deps --entrypoint bash init_schema /ops/netprobe.sh'
say "docker compose run --rm --no-deps --entrypoint python loader -c 'import socket; socket.create_connection((\"oracle\", 1521), 3)'"
say "docker network ls --filter name=ub-load --format '{{.Name}} {{.Driver}}'"
rm ops/netprobe.sh

file secrets
say "docker compose run --rm --no-deps --entrypoint bash init_schema -c 'ls -l /run/secrets; env | grep -i pass || echo no password variable'"
say "docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' ub-load-oracle-1 | grep -i password"
say 'docker compose config | grep -iE "password|secrets/"'
say 'chmod 600 secrets/app_password.txt'
say 'docker compose run --rm --no-deps init_schema'
say 'chmod 644 secrets/app_password.txt'
say 'ls -ld secrets; ls -l secrets'

file volume
say 'docker compose down 2>&1'
say "docker volume ls --filter name=ub-load --format '{{.Name}}'"
say 'docker compose up -d --wait oracle 2>&1'
say 'python ops/load_order.py --count'
say 'docker compose down -v 2>&1'
say "docker volume ls --filter name=ub-load --format '{{.Name}}'"
say 'docker compose up -d --wait oracle 2>&1'
say 'python ops/load_order.py --count 2>&1 | grep -E "ORA-|feed_line" | tail -2'

file mounts
chmod 755 out
say 'id'
say 'ls -ld out'
RUN='docker compose run --rm --no-deps --entrypoint python'
REJ='loader /ops/rejects.py /data/feed_cut.jsonl /out/rejects.jsonl'
say "$RUN $REJ"
say "$RUN --user \"\$(id -u):\$(id -g)\" $REJ"
say 'ls -ln out'
rm -f out/rejects.jsonl
say 'sudo chgrp 10100 out'
say 'sudo chmod 2770 out'
say 'ls -ld out'
printf 'services:\n  loader:\n    group_add: ["10100"]\n' > groups.yaml
say 'cat groups.yaml'
say "docker compose -f compose.yaml -f groups.yaml run --rm --no-deps --entrypoint python $REJ"
say 'ls -ln out'
sudo chmod 755 out && sudo chgrp "$(id -g)" out
rm -rf out/rejects.jsonl groups.yaml

file hardening
PROBE='grep -E "CapBnd|NoNewPrivs" /proc/self/status; touch /tmp/x && echo wrote /tmp/x'
say "docker run --rm --entrypoint bash ub-loader:1.1.0 -c '$PROBE'"
say "docker compose run --rm --no-deps --entrypoint bash loader -c '$PROBE'"

file unhealthy
printf 'services:\n  oracle:\n    healthcheck:\n      test: ["CMD", "healthcheck.sh", "NOPDB"]\n      interval: 2s\n      retries: 10\n' > wrong-probe.yaml
docker compose down > /dev/null 2>&1
say 'cat wrong-probe.yaml'
say 'docker compose -f compose.yaml -f wrong-probe.yaml run --rm loader 2>&1'
say "docker compose ps -a --format 'table {{.Service}}\t{{.State}}\t{{.Status}}'"
rm wrong-probe.yaml
docker compose down -v > /dev/null 2>&1

# ----- Podman, rootless, on the same runner -----
file podman
say "podman info --format 'rootless={{.Host.Security.Rootless}}'"
docker save ub-loader:1.1.0 | podman load > /dev/null 2>&1
say "podman images --format '{{.Repository}}:{{.Tag}}' | grep ub-loader"
IMG=docker.io/library/ub-loader:1.1.0
say "docker run --rm -v \"\$PWD/feed:/data:ro\" --entrypoint ls ub-loader:1.1.0 -ln /data"
say "podman run --rm -v \"\$PWD/feed:/data:ro\" --entrypoint ls $IMG -ln /data"
say "podman run --rm --network none -v \"\$PWD/feed:/data:ro\" $IMG /data/feed.jsonl"
mkdir -p pout && chmod 755 pout
P='-v "$PWD/ops:/ops:ro" -v "$PWD/feed:/data:ro" -v "$PWD/pout:/out" --entrypoint python'
say "podman run --rm $P $IMG /ops/rejects.py /data/feed_cut.jsonl /out/rejects.jsonl"
say "podman run --rm --userns=keep-id:uid=10001,gid=10001 $P $IMG /ops/rejects.py /data/feed_cut.jsonl /out/rejects.jsonl"
say 'ls -ln pout'
mkdir -p hc && printf 'FROM %s\nHEALTHCHECK CMD ub-loader --help\n' "$IMG" > hc/Containerfile
say 'cat hc/Containerfile'
say 'podman build -q -t hc:oci hc'
say 'podman build -q --format docker -t hc:docker hc'
say 'podman image inspect hc:oci | grep -c Healthcheck'
say 'podman image inspect hc:docker | grep -A3 Healthcheck'
say 'podman compose version'

# ----- a secret a build needs -----
file buildsecret
mkdir -p "$RUNNER_TEMP/bs" && cd "$RUNNER_TEMP/bs" || exit 1
PY=python:3.14.10-slim-trixie@sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604
printf 'practice-not-a-real-token\n' > token.txt
printf 'FROM %s\nARG TOKEN\nRUN python -c "print(len(\\"$TOKEN\\"), \\"characters of token used\\")"\n' "$PY" > Dockerfile.arg
printf '# syntax=docker/dockerfile:1\nFROM %s\nRUN --mount=type=secret,id=token python -c "print(len(open(\\"/run/secrets/token\\").read().strip()), \\"characters of token used\\")"\n' "$PY" > Dockerfile.secret
say 'sed -n 2,3p Dockerfile.arg'
say 'sed -n 3p Dockerfile.secret'
say 'docker build -q -f Dockerfile.arg --build-arg TOKEN=practice-not-a-real-token -t leak:arg .'
say "docker history --no-trunc --format '{{.CreatedBy}}' leak:arg | head -1"
say 'docker build --progress plain -f Dockerfile.secret --secret id=token,src=token.txt -t leak:secret . 2>&1 | grep "characters of token"'
say "docker history --no-trunc --format '{{.CreatedBy}}' leak:secret | head -1"
say 'docker run --rm leak:secret ls -A /run/secrets'
