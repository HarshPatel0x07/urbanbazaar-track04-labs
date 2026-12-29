#!/usr/bin/env bash
# Scan the loader image and its bases with pinned, verified scanners on a hosted runner.
set -uo pipefail
top="$PWD"
mkdir -p evidence/json tools
OUT=""
file() { OUT="$top/evidence/$1.txt"; : > "$OUT"; }
say() {
    printf '$ %s\n' "$1" >> "$OUT"
    bash -c "$1" >> "$OUT" 2>&1
    printf '[exit %s]\n' "$?" >> "$OUT"
}
TV=0.77.0
GV=0.124.0
CV=3.1.7
cd tools || exit 1
base=https://github.com
curl -sSLfO $base/aquasecurity/trivy/releases/download/v$TV/trivy_${TV}_Linux-64bit.tar.gz
curl -sSLfO $base/aquasecurity/trivy/releases/download/v$TV/trivy_${TV}_Linux-64bit.tar.gz.sigstore.json
curl -sSLfO $base/sigstore/cosign/releases/download/v$CV/cosign-linux-amd64
curl -sSLfO $base/anchore/grype/releases/download/v$GV/grype_${GV}_linux_amd64.tar.gz
cat > pins.sha256 <<EOF
c9504e6ff8184b91e8e7266c84ad8538f76347f1e5488e07cb083855883cd9a6  trivy_${TV}_Linux-64bit.tar.gz
51c91de4d1a42872db0067b48518175e8cb08f6c1d53c21bdc8cb1c552f53afe  cosign-linux-amd64
eac3d7bfde660dcf286c32da3e470e1dd957fe5fe31bf4b32967587b35fb28fe  grype_${GV}_linux_amd64.tar.gz
EOF
file tools
say 'sha256sum -c pins.sha256'
chmod +x cosign-linux-amd64
say "./cosign-linux-amd64 verify-blob --certificate-identity-regexp 'https://github\.com/aquasecurity/' --certificate-oidc-issuer https://token.actions.githubusercontent.com --bundle trivy_${TV}_Linux-64bit.tar.gz.sigstore.json trivy_${TV}_Linux-64bit.tar.gz"
tar -xzf trivy_${TV}_Linux-64bit.tar.gz trivy
tar -xzf grype_${GV}_linux_amd64.tar.gz grype
export PATH="$PWD:$PATH"
cd "$top" || exit 1

OLD=python:3.14.0-slim-trixie@sha256:0aecac02dc3d4c5dbb024b753af084cafe41f5416e02193f1ce345d671ec966e
BASE=python:3.14.10-slim-trixie@sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604
ORACLE=gvenzl/oracle-free:23.26.4-slim-faststart@sha256:cebd977833411a42170777d8e9ccf616a028a2bb137ae96498354ab6c7510268
trivy image --quiet --download-db-only
file versions
say 'trivy --version'
say 'grype version | grep -E "^(Version|Application)"'
for pair in "old $OLD" "base $BASE" "loader ub-loader:1.1.0" "oracle $ORACLE"; do
    set -- $pair
    [ "$1" = loader ] || docker pull -q "$2" > /dev/null
    trivy image --quiet --scanners vuln --format json -o "evidence/json/$1.json" "$2"
    echo "trivy $1 exit $?"
done
grype ub-loader:1.1.0 -q -o json > evidence/json/grype-loader.json
grype "$BASE" -q -o json > evidence/json/grype-base.json
file counts
say "python3 ci/summarize.py evidence/json/old.json evidence/json/base.json evidence/json/loader.json evidence/json/oracle.json"
say "python3 ci/summarize.py evidence/json/grype-loader.json evidence/json/grype-base.json"

file gate
say 'trivy image --quiet --scanners vuln --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 --format json -o gate.json ub-loader:1.1.0'
say "python3 ci/gate.py gate.json --today 2026-12-29"
say 'trivy image --quiet --scanners vuln --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 --format json -o old-gate.json '"$OLD"
say "python3 ci/gate.py old-gate.json --today 2026-12-29 | tail -4"
cp gate.json old-gate.json evidence/json/

file nopip
mkdir -p nopip
printf 'FROM ub-loader:1.1.0\nUSER 0\nRUN /usr/local/bin/python -m pip uninstall -q -y pip\nUSER 10001:10001\n' > nopip/Dockerfile
say 'cat nopip/Dockerfile'
say 'docker build -q -t ub-loader:nopip nopip > /dev/null'
say 'trivy image --quiet --scanners vuln --format json -o nopip.json ub-loader:nopip'
say 'python3 ci/summarize.py nopip.json'
say 'python3 ci/gate.py nopip.json --today 2026-12-29 | tail -1'
say 'docker run --rm -v "$PWD/loader/tests/data:/data:ro" ub-loader:nopip /data/slice20.jsonl --max-bad-share 0.05 2>/dev/null'
cp nopip.json evidence/json/

file secretscan
mkdir -p sec
printf 'UB_LOADER_API_TOKEN=practice-not-a-real-token\n' > sec/loader.env
printf 'GITHUB_TOKEN=ghp_%s\n' "$(openssl rand -hex 18)" > sec/ci.env
printf 'FROM %s\nCOPY loader.env ci.env /app/\n' "$BASE" > sec/Dockerfile
docker build -q -t sec:demo sec > /dev/null
say 'trivy image --quiet --scanners secret sec:demo'
