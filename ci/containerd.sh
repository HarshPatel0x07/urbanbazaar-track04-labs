#!/usr/bin/env bash
# Which digest is an image's Id with the containerd image store (the Engine 29 default)? Asked on this runner only.
set -uo pipefail
mkdir -p evidence small
OUT=evidence/containerd.txt
: > "$OUT"
say() {
    printf '$ %s\n' "$1" >> "$OUT"
    bash -c "$1" >> "$OUT" 2>&1
    printf '[exit %s]\n' "$?" >> "$OUT"
}
echo '{"features": {"containerd-snapshotter": true}}' | sudo tee /etc/docker/daemon.json > /dev/null
sudo systemctl restart docker
say "docker version --format 'Engine {{.Server.Version}}'"
say "docker info --format '{{json .DriverStatus}}'"
printf 'FROM %s\nRUN echo loader > /tmp/name\n' \
  python:3.14.10-slim-trixie@sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604 > small/Dockerfile
docker run -d -p 127.0.0.1:5000:5000 --name registry registry:2.8.3 > /dev/null 2>&1
for n in 1 2 3 4 5 6 7 8 9 10; do curl -sf http://127.0.0.1:5000/v2/ > /dev/null && break; sleep 1; done
say 'docker build -q -t localhost:5000/small:1 small'
say "docker image inspect --format 'Id {{.Id}}' localhost:5000/small:1"
say 'docker push localhost:5000/small:1'
say "docker image inspect --format '{{index .RepoDigests 0}}' localhost:5000/small:1"
say 'docker buildx imagetools inspect --raw localhost:5000/small:1'
