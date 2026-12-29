#!/usr/bin/env bash
# Argo CD Core keeps the CronJob and its settings as this branch declares them. Commands and output go to evidence/.
set -uo pipefail
top="$PWD"
mkdir -p evidence tools
export PATH="$top/tools:$PATH"
KIND=v0.33.0
KUBECTL=v1.37.4
ARGO=v3.6.7
NODE=kindest/node:v1.37.0@sha256:a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5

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
until_status() {  # wait up to 5 minutes for the application to report this sync status
    for _ in $(seq 60); do
        [ "$(kubectl -n argocd get application ub-loader -o jsonpath='{.status.sync.status}')" = "$1" ] && return 0
        sleep 5
    done
}

kind create cluster --image "$NODE" || exit 1
kubectl create namespace argocd > /dev/null
kubectl apply -n argocd --server-side --force-conflicts \
  -f "https://raw.githubusercontent.com/argoproj/argo-cd/$ARGO/manifests/core-install.yaml" > /dev/null || exit 1
kubectl -n argocd rollout status statefulset/argocd-application-controller --timeout=300s
kubectl -n argocd rollout status deployment/argocd-repo-server --timeout=300s
kubectl apply -f argo/project.yaml > /dev/null
kubectl create namespace ub-prod > /dev/null
kubectl -n ub-prod create secret generic ub-loader-token --from-literal=token=practice-token-7f3a > /dev/null

say sync 'kubectl apply -f argo/application.yaml'
until_status Synced
sleep 10
say sync 'kubectl -n argocd get application ub-loader'
say sync "kubectl -n argocd get application ub-loader -o jsonpath='{.status.sync.revision}{\"\\n\"}'"
say sync 'git rev-parse HEAD'
say sync 'kubectl -n ub-prod get cronjob,configmap'

printf 'data:\n  prod.toml: |\n    max_bad_share = 0.05\n    log_level = "INFO"\n' > loose.yaml
say heal 'kubectl -n ub-prod patch configmap ub-loader-settings --type merge --patch-file loose.yaml'
sleep 20
say heal "kubectl -n ub-prod get configmap ub-loader-settings -o jsonpath='{.data.prod\\.toml}'"
say heal "kubectl -n ub-prod patch cronjob ub-loader-nightly -p '{\"spec\":{\"suspend\":true}}'"
sleep 20
say heal 'kubectl -n ub-prod get cronjob'
say heal 'kubectl -n ub-prod delete cronjob ub-loader-nightly'
sleep 20
say heal 'kubectl -n ub-prod get cronjob'
say heal "kubectl -n argocd get events --field-selector involvedObject.name=ub-loader --sort-by=.lastTimestamp -o custom-columns=REASON:.reason,MESSAGE:.message"

say manual "kubectl -n argocd patch application ub-loader --type merge -p '{\"spec\":{\"syncPolicy\":{\"automated\":{\"selfHeal\":false}}}}'"
say manual "kubectl -n ub-prod patch cronjob ub-loader-nightly -p '{\"spec\":{\"suspend\":true}}'"
until_status OutOfSync
sleep 20
say manual 'kubectl -n argocd get application ub-loader'
say manual 'kubectl -n ub-prod get cronjob'
kubectl -n argocd logs statefulset/argocd-application-controller --tail=200 > evidence/controller.log 2>&1
exit 0
