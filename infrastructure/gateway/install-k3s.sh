#!/usr/bin/env bash
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "K3s installation must run as root" >&2
  exit 1
fi

K3S_VERSION="${K3S_VERSION:-v1.36.2+k3s1}"
RELEASE_BASE="https://github.com/k3s-io/k3s/releases/download/${K3S_VERSION}"
WORK_DIRECTORY=$(mktemp -d)
trap 'rm -rf "$WORK_DIRECTORY"' EXIT

curl -fsSLo "$WORK_DIRECTORY/k3s" "$RELEASE_BASE/k3s"
curl -fsSLo "$WORK_DIRECTORY/sha256sum-amd64.txt" "$RELEASE_BASE/sha256sum-amd64.txt"
expected=$(awk '$2 == "k3s" {print $1}' "$WORK_DIRECTORY/sha256sum-amd64.txt")
if [ -z "$expected" ]; then
  echo "K3s checksum was not present in the signed release asset list" >&2
  exit 1
fi
printf '%s  %s\n' "$expected" "$WORK_DIRECTORY/k3s" | sha256sum -c -
install -o root -g root -m 0755 "$WORK_DIRECTORY/k3s" /usr/local/bin/k3s

install -d -o root -g root -m 0755 /etc/rancher/k3s
cat >/etc/rancher/k3s/config.yaml <<'EOF'
node-name: gateway
node-ip: 192.168.1.18
advertise-address: 192.168.1.18
tls-san:
  - 192.168.1.18
secrets-encryption: true
disable:
  - traefik
  - servicelb
write-kubeconfig-mode: "0600"
EOF
chmod 0600 /etc/rancher/k3s/config.yaml

curl -fsSLo "$WORK_DIRECTORY/install.sh" "https://raw.githubusercontent.com/k3s-io/k3s/${K3S_VERSION}/install.sh"
chmod 0755 "$WORK_DIRECTORY/install.sh"
INSTALL_K3S_SKIP_DOWNLOAD=true \
INSTALL_K3S_VERSION="$K3S_VERSION" \
INSTALL_K3S_EXEC=server \
  "$WORK_DIRECTORY/install.sh"

echo "K3s ${K3S_VERSION} installed"
