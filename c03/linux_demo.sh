#!/usr/bin/env bash
# C03 lesson evidence: real Linux behaviour for permissions, ports, names and signals.
# Each block between @@BEGIN and @@END is shown in the lesson. Synthetic data only.
set -u
export PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
here="$(cd "$(dirname "$0")" && pwd)"
work="$(mktemp -d)"
cp "$here"/*.py "$here"/job.sh "$work"/
cd "$work"
begin() { echo "@@BEGIN $1"; }
end() { echo "@@END"; }
# say SHOWN [RUN]: print the prompt line, then run it in a fresh bash, as a terminal would.
say() { printf '$ %s\n' "$1"; bash -c "${2:-$1}" 2>&1; }

printf '#!/usr/bin/env bash\necho "partner file published"\n' > publish.sh
chmod 644 publish.sh
printf 'internal notes\n' > notes.txt
printf 'order_id,gst\n250000,4.19\n' > feed.csv
mkdir published

begin who
say 'id -un'
say 'sudo -n true && echo "sudo works without a password"'
end

begin exec
say "stat -c '%A %a %n' publish.sh"
say './publish.sh; echo "exit $?"'
say 'chmod u+x publish.sh'
say "stat -c '%A %a %n' publish.sh"
say './publish.sh'
end

begin read
say "stat -c '%A %a %n' notes.txt"
say 'chmod 000 notes.txt'
say 'cat notes.txt; echo "exit $?"'
say 'chmod 640 notes.txt'
say "stat -c '%A %a %n' notes.txt"
end

begin folder
say 'chmod 555 published'
say "stat -c '%A %a %n' published"
say 'cp feed.csv published/; echo "exit $?"'
say 'chmod 755 published && cp feed.csv published/; echo "exit $?"'
say 'chmod 444 published/feed.csv; rm -f published/feed.csv; echo "exit $?"'
end

begin gitbit
(cd "$here" && say "stat -c '%A %a %n' plain.sh marked.sh")
(cd "$here" && say './plain.sh; echo "exit $?"')
(cd "$here" && say './marked.sh; echo "exit $?"')
end

begin lowport
say 'cat /proc/sys/net/ipv4/ip_unprivileged_port_start'
say 'python3 -m http.server 80 --bind 127.0.0.1 2>&1 | tail -n 1' \
    'timeout 10 python3 -m http.server 80 --bind 127.0.0.1 2>&1 | tail -n 1'
end

python3 -m http.server 8750 --bind 127.0.0.1 > first.log 2>&1 &
first=$!
sleep 2
begin twoports
say 'python3 -m http.server 8750 --bind 127.0.0.1 2>&1 | tail -n 1' \
    'timeout 10 python3 -m http.server 8750 --bind 127.0.0.1 2>&1 | tail -n 1'
say "ss -ltnp 'sport = :8750'"
end
kill "$first"
wait "$first" 2> /dev/null

python3 lines_service.py > lines.log 2>&1 &
lines=$!
python3 silent_server.py > silent.log 2>&1 &
silent=$!
sleep 2
begin ladder
say 'python3 probe.py'
end
kill "$lines" "$silent"
wait "$lines" "$silent" 2> /dev/null

begin signals
say 'bash job.sh & sleep 1; kill -TERM $!; wait $!; echo "exit $?"; ls demo.lock'
say 'bash job.sh & sleep 1; kill -KILL $!; wait $!; echo "exit $?"; ls demo.lock'
say 'python3 handler.py & sleep 1; kill -TERM $!; wait $!; echo "exit $?"'
end
