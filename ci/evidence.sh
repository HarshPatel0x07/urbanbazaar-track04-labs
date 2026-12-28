#!/usr/bin/env bash
# Runs on a hosted GitHub Actions runner. Every command and its real output go into evidence/*.txt.
# Layout: loader/ is the build context; docker/ holds the image files; everything else stays outside it.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
export TOP="$PWD"
export PY=python:3.14.10-slim-trixie@sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604
export ALPINE=alpine:3.24.4@sha256:f59abe656b692d901e184be3445e084786602108599d2a51d229c0f5a48c71bf
export BUILDKIT_PROGRESS=plain
mkdir -p evidence
OUT="$TOP/evidence/misc.txt"
part() { OUT="$TOP/evidence/$1.txt"; : > "$OUT"; }
say() {  # show a command, run it, keep its output and exit code
    printf '$ %s\n' "$1" >> "$OUT"
    bash -c "$1" >> "$OUT" 2>&1
    printf '[exit %s]\n' "$?" >> "$OUT"
}

part engine
say "docker version --format 'Engine {{.Server.Version}}'"
say "docker info --format '{{.Driver}} {{json .DriverStatus}}'"
say "docker buildx version"

part kernel
say 'head -n 1 /etc/os-release'
say 'uname -r'
say 'docker run --rm $ALPINE uname -r'
say 'docker run --rm $PY uname -r'
say 'docker run --rm $ALPINE head -n 1 /etc/os-release'
say 'docker run --rm $PY head -n 1 /etc/os-release'

part tags
say 'docker pull $PY'
say 'docker pull python:3.14-slim'
say 'docker run --rm python:3.14-slim python --version'
say 'docker run --rm $PY python --version'
say 'docker buildx imagetools inspect python:3.14-slim | head -n 16'
say 'docker buildx imagetools inspect $PY | head -n 16'

# Rohan's folder: the loader, its history, and what a developer's machine leaves lying around.
cd loader || exit 1
git init -q && git add -A && git -c user.name=rohan -c user.email=rohan@example.com commit -qm "Loader 1.1.0"
printf 'UB_LOADER_API_TOKEN=practice-token-not-real\n' > .env
mkdir -p .venv/Scripts src/ub_loader/__pycache__
head -c 1000000 /dev/zero > .venv/Scripts/python.exe
head -c 2000 /dev/urandom > src/ub_loader/__pycache__/cli.cpython-314.pyc
cp "$TOP/docker/first.Dockerfile" Dockerfile

part first_build
say 'docker build -t ub-loader:first .'
part first_look
say 'docker run --rm ub-loader:first 2>/dev/null; echo "loader exit $?"'
say 'docker run --rm ub-loader:first id'
say 'docker run --rm ub-loader:first ls -A /app'
say 'docker run --rm ub-loader:first cat /app/.env'
say 'docker run --rm ub-loader:first python --version'
say "docker image inspect --format 'user=\"{{.Config.User}}\" cmd={{json .Config.Cmd}}' ub-loader:first"

part first_change
cp src/ub_loader/cli.py /tmp/cli.py.orig
say "sed -i 's/Validate a partner order feed\\./Validate a partner order feed, then report./' src/ub_loader/cli.py"
say 'docker run --rm ub-loader:first ub-loader --help | grep partner'
say 'docker build -t ub-loader:first .'
say 'docker run --rm ub-loader:first ub-loader --help | grep partner'
cp /tmp/cli.py.orig src/ub_loader/cli.py

cp "$TOP/docker/Dockerfile" Dockerfile
cp "$TOP/docker/dockerignore" .dockerignore
part good_build
say 'docker build -t ub-loader:good .'
part touched
say 'touch src/ub_loader/cli.py && docker build -t ub-loader:good .'
part good_change
say "echo '# a comment only' >> src/ub_loader/cli.py"
say 'docker build -t ub-loader:good .'
cp /tmp/cli.py.orig src/ub_loader/cli.py
docker build -q -t ub-loader:good . > /dev/null

part good_look
say 'docker run --rm --entrypoint id ub-loader:good'
say 'docker run --rm --entrypoint ls ub-loader:good -A /app'
say 'docker run --rm --entrypoint python ub-loader:good --version'
say "docker run --rm --entrypoint python ub-loader:good -c 'import ub_loader; print(ub_loader.__version__)'"
say 'docker run --rm --entrypoint ls ub-loader:good /app/config'
say 'docker run --rm --entrypoint head ub-loader:good -n 1 /app/.venv/bin/ub-loader'
say "docker image inspect --format 'user={{.Config.User}} entrypoint={{json .Config.Entrypoint}} cmd={{json .Config.Cmd}}' ub-loader:good"
say "docker history --format '{{.Size}}\t{{.CreatedBy}}' ub-loader:good | head -n 9 | cut -c1-90"

part sizes
say 'docker build -q -f ../docker/single.Dockerfile -t ub-loader:single . > /dev/null'
say "docker image ls --format '{{.Repository}}:{{.Tag}} {{.Size}}' | grep -E '^ub-loader|^python' | sort"

cd "$TOP" || exit 1
mkdir -p feed && cp loader/tests/data/slice20.jsonl feed/ && chmod 644 feed/slice20.jsonl
part lifecycle
say 'docker run --name nightly -v "$PWD/feed:/data:ro" ub-loader:good /data/slice20.jsonl 2>/dev/null'
say "docker ps --format '{{.Names}} {{.Status}}'"
say "docker ps -a --filter name=nightly --format '{{.Names}}: {{.Status}}'"
say 'docker run --name nightly -v "$PWD/feed:/data:ro" ub-loader:good /data/slice20.jsonl'
say "docker inspect --format '{{.State.ExitCode}}' nightly"
say "docker logs nightly 2>&1 | grep -E 'line_rejected|run_finished'"
say 'docker rm nightly'
say "docker ps -a --filter name=nightly --format '{{.Names}}: {{.Status}}'"

part args
say 'docker run --rm -v "$PWD/feed:/data:ro" ub-loader:good /data/slice20.jsonl --max-bad-share 0.05 2>/dev/null'
say 'docker run --rm -v "$PWD/feed:/data:ro" ub-loader:good /data/slice20.jsonl --max-bad-share 0.02 2>/dev/null'
say 'docker run --rm ub-loader:good | head -n 4'

part settings
say 'docker run --rm -v "$PWD/feed:/data:ro" ub-loader:good /data/slice20.jsonl --config /app/config/dev.toml 2>/dev/null'
say 'docker run --rm -v "$PWD/feed:/data:ro" ub-loader:good /data/slice20.jsonl --config /app/config/prod.toml 2>/dev/null'

part two
say "docker run --name first-copy --entrypoint python ub-loader:good -c \"open('/tmp/note.txt','w').write('x')\""
say 'docker run --name second-copy --entrypoint ls ub-loader:good -A /tmp'
say 'docker diff first-copy'
say 'docker rm first-copy second-copy'

part users
mkdir -p shared && cp loader/tests/data/slice20.jsonl shared/ && chmod 644 shared/slice20.jsonl
say 'docker run --rm -v "$PWD/shared:/data" ub-loader:first touch /data/made-by-first'
say 'ls -ln shared | tail -n +2'
say 'docker run --rm -v "$PWD/shared:/data" --entrypoint touch ub-loader:good /data/made-by-good'
say "docker run --rm --entrypoint sh ub-loader:good -c 'echo x >> /app/config/ub_loader.toml'"

part feed_permission
chmod 600 feed/slice20.jsonl
say 'ls -ln feed | tail -n +2'
say 'docker run --rm -v "$PWD/feed:/data:ro" ub-loader:good /data/slice20.jsonl'
say 'chmod 640 feed/slice20.jsonl'
say 'docker run --rm --group-add "$(id -g)" -v "$PWD/feed:/data:ro" ub-loader:good /data/slice20.jsonl 2>/dev/null'
say 'docker run --rm --group-add "$(id -g)" --entrypoint id ub-loader:good'
chmod 644 feed/slice20.jsonl

part layers
mkdir -p hidden && cp loader/.env hidden/settings.env
cat > hidden/later.Dockerfile <<EOF
FROM $PY
COPY settings.env /tmp/settings.env
RUN python -c "open('/tmp/archive.bin','wb').write(bytes(20_000_000))"
RUN rm /tmp/settings.env /tmp/archive.bin
EOF
cat > hidden/same.Dockerfile <<EOF
FROM $PY
RUN python -c "open('/tmp/archive.bin','wb').write(bytes(20_000_000))" && rm /tmp/archive.bin
EOF
say 'tail -n 3 hidden/later.Dockerfile'
say 'docker build -q -f hidden/later.Dockerfile -t layers:later hidden > /dev/null'
say 'docker build -q -f hidden/same.Dockerfile -t layers:same hidden > /dev/null'
say 'docker run --rm layers:later ls -A /tmp'
say "docker history --format '{{.Size}}\t{{.CreatedBy}}' layers:later | head -n 3 | cut -c1-80"
say "docker history --format '{{.Size}}\t{{.CreatedBy}}' layers:same | head -n 1 | cut -c1-80"
say 'docker save layers:later -o later.tar && mkdir later && tar -xf later.tar -C later'
say 'for blob in later/blobs/sha256/*; do
  if tar -tf "$blob" 2>/dev/null | grep -qx tmp/settings.env; then
    echo "found in layer ${blob##*/}"; tar -xOf "$blob" tmp/settings.env; fi
done'

part ignore
mkdir -p ig/src/pkg/__pycache__ ig/__pycache__
touch ig/__pycache__/top.pyc ig/src/pkg/__pycache__/deep.pyc ig/src/pkg/load.py
printf 'FROM %s\nCOPY . /ctx\n' "$PY" > ig.Dockerfile
say "echo '__pycache__' > ig/.dockerignore"
say 'docker build -q -f ig.Dockerfile -t ig:1 ig > /dev/null && docker run --rm ig:1 find /ctx -name "*.pyc"'
say "echo '**/__pycache__' > ig/.dockerignore"
say 'docker build -q -f ig.Dockerfile -t ig:2 ig > /dev/null && docker run --rm ig:2 find /ctx -name "*.pyc" | wc -l'

cd loader || exit 1
part broken
cp .dockerignore /tmp/dockerignore.good
say "echo '*.lock' >> .dockerignore"
say 'docker build -t ub-loader:broken .'
cp /tmp/dockerignore.good .dockerignore
cd "$TOP" || exit 1

part signals
mkdir -p sig && cp docker/slow_load.py sig/
printf 'FROM %s\nCOPY slow_load.py /app/\nWORKDIR /app\nCMD python slow_load.py\n' "$PY" > sig/shell-form.Dockerfile
printf 'FROM %s\nCOPY slow_load.py /app/\nWORKDIR /app\nCMD python slow_load.py | cat\n' "$PY" > sig/piped-form.Dockerfile
printf 'FROM %s\nCOPY slow_load.py /app/\nWORKDIR /app\nCMD ["python", "slow_load.py"]\n' "$PY" > sig/exec-form.Dockerfile
printf 'FROM %s\nCOPY slow_load.py /app/\nWORKDIR /app\nCMD ["python", "slow_load.py", "--handle"]\n' "$PY" > sig/with-handler.Dockerfile
for form in shell-form piped-form exec-form with-handler; do
    docker build -q -f "sig/$form.Dockerfile" -t "sig:$form" sig > /dev/null
    say "docker run -d --name $form sig:$form > /dev/null; sleep 3; docker exec $form cat /proc/1/cmdline | tr '\\0' ' '; echo"
    say "start=\$(date +%s); docker stop $form > /dev/null; echo \"stopped after \$((\$(date +%s)-start)) s\""
    say "docker inspect --format 'exit {{.State.ExitCode}}' $form; docker logs $form | tail -n 2"
    docker rm "$form" > /dev/null
done
say "docker run -d --name unbuffered -e PYTHONUNBUFFERED=1 sig:exec-form > /dev/null; sleep 3; docker stop unbuffered > /dev/null"
say "docker inspect --format 'exit {{.State.ExitCode}}' unbuffered; docker logs unbuffered | tail -n 2"
docker rm unbuffered > /dev/null

part digests
say 'docker save ub-loader:good -o loader.tar && mkdir oci && tar -xf loader.tar -C oci && ls oci'
say 'python3 -m json.tool oci/index.json'
man=$(python3 -c "import json;print(json.load(open('oci/index.json'))['manifests'][0]['digest'].split(':')[1])")
export man
say 'sha256sum oci/blobs/sha256/$man | cut -c1-64'
say 'python3 -m json.tool oci/blobs/sha256/$man | head -n 30'
cfg=$(python3 -c "import json,os;m=json.load(open('oci/blobs/sha256/'+os.environ['man']));print(m.get('config',{}).get('digest','sha256:none').split(':')[1])")
export cfg
say "docker image inspect --format '{{.Id}}' ub-loader:good"
say "python3 -c \"import json,os; c=json.load(open('oci/blobs/sha256/'+os.environ['cfg']))['config']; print('User', c.get('User'), '/ Entrypoint', c.get('Entrypoint'))\""

cd loader || exit 1
part rebuild
say 'docker build --no-cache -q -t ub-loader:once .'
say 'docker build --no-cache -q -t ub-loader:twice .'

part retag
say 'docker tag ub-loader:good ub-loader:1.1.0'
say "docker image inspect --format '{{.Id}}' ub-loader:1.1.0"
say 'docker tag ub-loader:first ub-loader:1.1.0'
say "docker image inspect --format '{{.Id}}' ub-loader:1.1.0"

# A registry that lives only on this runner: nothing leaves it.
docker run -d -p 127.0.0.1:5000:5000 --name registry registry:2.8.3 > /dev/null 2>&1
for n in 1 2 3 4 5 6 7 8 9 10; do curl -sf http://127.0.0.1:5000/v2/ > /dev/null && break; sleep 1; done
part registry
say 'docker tag ub-loader:good localhost:5000/ub-loader:1.1.0'
say 'docker push localhost:5000/ub-loader:1.1.0'
say "docker image inspect --format 'Id {{.Id}}' localhost:5000/ub-loader:1.1.0"
ref=$(docker image inspect --format '{{index .RepoDigests 0}}' localhost:5000/ub-loader:1.1.0)
export ref
say 'echo "$ref"'
docker image rm localhost:5000/ub-loader:1.1.0 > /dev/null
say 'docker pull "$ref"'
say "docker image inspect --format 'Id {{.Id}}' \"\$ref\""
docker rm -f registry > /dev/null
echo "evidence parts:"; ls "$TOP/evidence"
