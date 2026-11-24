#!/usr/bin/env bash
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "K3s verification must run as root" >&2
  exit 1
fi

for attempt in $(seq 1 60); do
  if k3s kubectl get --raw=/readyz >/dev/null 2>&1; then
    break
  fi
  if [ "$attempt" -eq 60 ]; then
    systemctl --no-pager --full status k3s || true
    journalctl -u k3s --no-pager -n 100 || true
    echo "K3s API did not become ready" >&2
    exit 1
  fi
  sleep 2
done

systemctl is-active --quiet k3s
k3s kubectl wait --for=condition=Ready node/gateway --timeout=120s
for deployment in coredns local-path-provisioner metrics-server; do
  k3s kubectl -n kube-system rollout status "deployment/${deployment}" --timeout=180s
done
k3s kubectl get nodes -o wide
k3s kubectl get pods -A -o wide
k3s --version
echo "K3s verification passed"
