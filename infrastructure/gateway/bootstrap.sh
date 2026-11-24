#!/usr/bin/env bash
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "bootstrap must run as root" >&2
  exit 1
fi

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends \
  ca-certificates \
  conntrack \
  curl \
  git \
  jq \
  nfs-common \
  open-iscsi \
  socat

systemctl enable --now iscsid
install -d -o lw -g lw -m 0750 /opt/vajramesh
install -d -o lw -g lw -m 0750 /var/lib/vajramesh

echo "gateway prerequisites installed"
