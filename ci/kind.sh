#!/usr/bin/env bash
# P03's demonstrations on a disposable kind cluster. Each command and its real output go to evidence/.
set -uo pipefail
top="$PWD"
mkdir -p evidence tools work
export PATH="$top/tools:$PATH"
KIND=v0.33.0
KUBECTL=v1.37.4
NODE=kindest/node:v1.37.0@sha256:a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5
PY=python:3.14.10-slim-trixie@sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604

release=https://github.com/kubernetes-sigs/kind/releases/download/$KIND
curl -fsSLo tools/kind "$release/kind-linux-amd64"
echo "$(curl -fsSL "$release/kind-linux-amd64.sha256sum" | cut -d' ' -f1)  tools/kind" | sha256sum -c - || exit 1
curl -fsSLo tools/kubectl "https://dl.k8s.io/release/$KUBECTL/bin/linux/amd64/kubectl"
echo "$(curl -fsSL "https://dl.k8s.io/release/$KUBECTL/bin/linux/amd64/kubectl.sha256")  tools/kubectl" \
  | sha256sum -c - || exit 1
chmod +x tools/kind tools/kubectl

say() {
    printf '$ %s\n' "$2" >> "evidence/$1.txt"
    bash -c "$2" >> "evidence/$1.txt" 2>&1
    printf '[exit %s]\n' "$?" >> "evidence/$1.txt"
}

# A throwaway registry on this runner, set up as kind's local registry guide describes. Nothing leaves the machine.
docker run -d -p 127.0.0.1:5000:5000 --name kind-registry registry:2.8.3 > /dev/null
kind create cluster --image "$NODE" || exit 1
for node in $(kind get nodes); do
  docker exec "$node" mkdir -p /etc/containerd/certs.d/localhost:5000
  printf '[host."http://kind-registry:5000"]\n' \
    | docker exec -i "$node" cp /dev/stdin /etc/containerd/certs.d/localhost:5000/hosts.toml
done
docker network connect kind kind-registry

say cluster 'kind version'
say cluster 'kubectl version'
say cluster 'kubectl get nodes'

docker build -q -t localhost:5000/ub-loader:1.1.0 loader > /dev/null || exit 1
say image 'docker push localhost:5000/ub-loader:1.1.0'
DIGEST=$(docker image inspect --format '{{index .RepoDigests 0}}' localhost:5000/ub-loader:1.1.0 | cut -d@ -f2)
export DIGEST
echo "$DIGEST" > evidence/digest.txt
say image "docker run --rm -v \"\$PWD/feed:/data:ro\" --entrypoint sh localhost:5000/ub-loader:1.1.0 -c 'ub-loader --config /app/config/prod.toml /data/2028-10-29.jsonl; echo exit \$?; cat /sys/fs/cgroup/memory.peak'"
docker pull -q "$PY" > /dev/null
docker tag "$PY" localhost:5000/python:3.14.10-slim-trixie
docker push -q localhost:5000/python:3.14.10-slim-trixie > /dev/null

sed -i "s/sha256:DIGEST/$DIGEST/g; s/sha256:0\{64\}/$DIGEST/g" cluster/*.yaml k8s/*.yaml
awk '/^---$/{n++; next} /^#/{next} {print > ("work/doc" n ".yaml")}' n=0 cluster/extras.yaml
for f in work/doc*.yaml; do mv "$f" "work/$(awk '/^  name:/{print $2; exit}' "$f").yaml"; done

kubectl create namespace practice > /dev/null
kubectl config set-context --current --namespace=practice > /dev/null

deliver() {  # the partner's two files arrive on the claim in namespace $1
    kubectl -n "$1" apply -f work/ub-feed.yaml -f work/feed-delivery.yaml > /dev/null
    kubectl -n "$1" wait --for=condition=Ready pod/feed-delivery --timeout=180s > /dev/null
    for day in 2028-10-28 2028-10-29; do kubectl -n "$1" cp "feed/$day.jsonl" "feed-delivery:/data/$day.jsonl"; done
    kubectl -n "$1" exec feed-delivery -- ls -ln /data >> "evidence/delivery.txt" 2>&1
    kubectl -n "$1" delete pod feed-delivery --wait=true > /dev/null
}
deliver practice
say secret 'kubectl create secret generic ub-loader-token --from-literal=token=practice-token-7f3a'

say pod 'kubectl apply -f cluster/pod.yaml'
kubectl wait --for=jsonpath='{.status.phase}'=Succeeded pod/try-loader --timeout=120s > /dev/null
say pod 'kubectl get pods'
say pod 'kubectl logs try-loader'
say pod 'kubectl describe pod try-loader'
say pod 'kubectl delete pod try-loader'
say pod 'kubectl get pods'

say deploy 'kubectl apply -f k8s/first.yaml'
sleep 15; say deploy 'kubectl get pods'
sleep 30; say deploy 'kubectl get pods'
sleep 50; say deploy 'kubectl get pods'
say deploy 'kubectl describe pod -l app=ub-loader'
say deploy 'kubectl logs deploy/ub-loader --previous'
say deploy 'kubectl get deployment ub-loader'
say deploy 'kubectl delete pod -l app=ub-loader'
sleep 8; say deploy 'kubectl get pods'
say deploy 'kubectl delete deployment ub-loader'

job() {  # job NAME FEED [policy]: a Job file made from cluster/jobs.yaml
    sed "s/load-NAME/load-$1/; s/FEED/$2/" cluster/jobs.yaml > "work/load-$1.yaml"
    if [ "${3:-}" ]; then sed -i '/^  backoffLimit:/r cluster/policy.yaml' "work/load-$1.yaml"; fi
}
job once 2028-10-28.jsonl
say job 'kubectl apply -f work/load-once.yaml'
kubectl wait --for=condition=complete job/load-once --timeout=120s > /dev/null
say job 'kubectl get jobs'
say job 'kubectl get pods'
say job 'kubectl logs job/load-once'

job bad 2028-10-29.jsonl
job policy 2028-10-29.jsonl policy
job missing 2028-10-27.jsonl policy
for j in bad policy missing; do say retry "kubectl apply -f work/load-$j.yaml"; done
for j in bad policy missing; do kubectl wait --for=condition=failed "job/load-$j" --timeout=240s > /dev/null; done
say retry 'kubectl get jobs'
for j in bad policy missing; do say retry "kubectl get pods -l job-name=load-$j"; done
for j in bad policy missing; do
  say retry "kubectl get job load-$j -o jsonpath='{range .status.conditions[*]}{.type}: {.reason}: {.message}{\"\\n\"}{end}'"
done
say retry 'kubectl logs job/load-policy'
say retry 'kubectl logs job/load-missing'

rerun() {  # rerun NAMESPACE NAME DAY: a Job from the CronJob, with the day set
    echo "kubectl create job -n $1 --from=cronjob/ub-loader-nightly $2 --dry-run=client -o yaml" \
      "| kubectl set env --local -f - FEED_DAY=$3 -o yaml | kubectl apply -n $1 -f -"
}
say cron 'kubectl apply -f k8s/settings.yaml -f k8s/cronjob.yaml'
say cron 'kubectl get cronjob'
say cron "$(rerun practice rerun-1028 2028-10-28)"
say cron "$(rerun practice rerun-1029 2028-10-29)"
kubectl wait --for=condition=complete job/rerun-1028 --timeout=180s > /dev/null
kubectl wait --for=condition=failed job/rerun-1029 --timeout=180s > /dev/null
say cron 'kubectl get jobs'
say cron 'kubectl get pods -l job-name=rerun-1029'
say cron 'kubectl logs job/rerun-1028'
say cron 'kubectl logs job/rerun-1029'
say cron "kubectl get job rerun-1029 -o jsonpath='{.status.conditions[?(@.type==\"Failed\")].reason}{\"\\n\"}'"
say cron "kubectl get pod -l job-name=rerun-1028 -o jsonpath='{.items[0].status.qosClass}{\"\\n\"}'"
say cron 'kubectl apply -f work/every-minute.yaml'
sleep 75
say cron 'kubectl get cronjob'
say cron 'kubectl get jobs'
say cron 'kubectl delete cronjob every-minute'

cat > work/clock.sh <<'EOF'
T=$(TZ=Asia/Kolkata date -d '2028-10-30 02:00' +%s)
echo "nightly start on the pod's clock: $(date -d @$T)"
echo "yesterday on the pod's clock:     $(date -d @$((T - 86400)) +%F)"
echo "yesterday in India:               $(TZ=Asia/Kolkata date -d @$((T - 86400)) +%F)"
EOF
say clock 'kubectl run clock --image=localhost:5000/ub-loader@$DIGEST --restart=Never --command -- sh -c "$(cat work/clock.sh)"'
kubectl wait --for=jsonpath='{.status.phase}'=Succeeded pod/clock --timeout=120s > /dev/null
say clock 'kubectl logs clock'

say secret 'kubectl get secret ub-loader-token -o yaml'
say secret "kubectl get secret ub-loader-token -o jsonpath='{.data.token}' | base64 -d; echo"
say rbac 'kubectl create serviceaccount intern'
say rbac 'kubectl create role run-pods --verb=create,get,list,watch --resource=pods,pods/log'
say rbac 'kubectl create rolebinding intern-runs-pods --role=run-pods --serviceaccount=practice:intern'
say rbac 'kubectl auth can-i get secrets --as=system:serviceaccount:practice:intern'
say rbac 'kubectl --as=system:serviceaccount:practice:intern get secret ub-loader-token'
say rbac 'kubectl --as=system:serviceaccount:practice:intern create -f work/peek.yaml'
kubectl wait --for=jsonpath='{.status.phase}'=Succeeded pod/peek --timeout=60s > /dev/null
say rbac 'kubectl --as=system:serviceaccount:practice:intern logs peek'

printf 'data:\n  prod.toml: |\n    max_bad_share = 0.05\n    log_level = "INFO"\n' > work/loose.yaml
say drift 'kubectl patch configmap ub-loader-settings --type merge --patch-file work/loose.yaml'
say drift "$(rerun practice retry-1029 2028-10-29)"
kubectl wait --for=condition=complete job/retry-1029 --timeout=180s > /dev/null
say drift 'kubectl logs job/retry-1029'
say drift 'kubectl diff -f k8s/settings.yaml'
say drift 'kubectl apply -f k8s/settings.yaml'
say drift 'kubectl diff -f k8s/settings.yaml'

for m in 20 24 32 48; do sed "s/MEM/$m/g" work/oom-MEM.yaml > "work/oom-$m.yaml"; kubectl apply -f "work/oom-$m.yaml" > /dev/null; done
sleep 40
say limits 'kubectl get pods -l demo=oom'
for m in 20 24 32 48; do say limits "kubectl get pod oom-$m -o jsonpath='{.status.containerStatuses[0].state}{\"\\n\"}'"; done
say limits 'kubectl apply -f work/too-big.yaml'
sleep 8
say limits 'kubectl get pod too-big'
say limits 'kubectl describe pod too-big'
say badimage 'kubectl apply -f work/bad-image.yaml'
say asroot 'kubectl apply -f work/as-root.yaml'
sleep 30
say badimage 'kubectl get pod bad-image'
say badimage 'kubectl describe pod bad-image'
say asroot 'kubectl get pod as-root'
say asroot 'kubectl describe pod as-root'

kubectl create namespace ub-prod > /dev/null
say psa 'kubectl label namespace ub-prod pod-security.kubernetes.io/enforce=restricted pod-security.kubernetes.io/warn=restricted'
say psa 'kubectl -n ub-prod apply -f k8s/first.yaml'
sleep 12
say psa 'kubectl -n ub-prod get deployment,pods'
say psa 'kubectl -n ub-prod get events --field-selector reason=FailedCreate'
say psa 'kubectl -n ub-prod delete deployment ub-loader'
deliver ub-prod
kubectl -n ub-prod create secret generic ub-loader-token --from-literal=token=practice-token-7f3a > /dev/null
say psa 'kubectl apply --dry-run=server -n ub-prod -f k8s/settings.yaml -f k8s/cronjob.yaml'
say psa 'kubectl apply -n ub-prod -f k8s/settings.yaml -f k8s/cronjob.yaml'
say psa "$(rerun ub-prod rerun-1028 2028-10-28)"
kubectl -n ub-prod wait --for=condition=complete job/rerun-1028 --timeout=180s > /dev/null
say psa 'kubectl -n ub-prod get jobs,pods'
say psa 'kubectl -n ub-prod logs job/rerun-1028'

python3 -m venv work/venv && work/venv/bin/pip install -q pendulum==3.1.0 jinja2==3.1.6
say airflow 'work/venv/bin/python airflow_day.py'
exit 0
