#!/usr/bin/env bash
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "K3s preparation must run as root" >&2
  exit 1
fi

FSTAB_BACKUP=/etc/fstab.vajramesh-before-k3s
if [ ! -e "$FSTAB_BACKUP" ]; then
  cp -a /etc/fstab "$FSTAB_BACKUP"
fi

if grep -qE '^[[:space:]]*[^#].*[[:space:]]swap[[:space:]]' /etc/fstab; then
  sed -ri '/^[[:space:]]*[^#].*[[:space:]]swap[[:space:]]/ s|^|# VajraMesh disabled for Kubernetes: |' /etc/fstab
fi
swapoff -a

cat >/etc/modules-load.d/vajramesh-k3s.conf <<'EOF'
overlay
br_netfilter
EOF
modprobe overlay
modprobe br_netfilter

cat >/etc/sysctl.d/90-vajramesh-k3s.conf <<'EOF'
net.ipv4.ip_forward = 1
net.bridge.bridge-nf-call-iptables = 1
net.bridge.bridge-nf-call-ip6tables = 1
EOF
sysctl --system >/dev/null

if command -v ufw >/dev/null 2>&1 && ufw status | grep -q '^Status: active'; then
  ufw allow from 192.168.1.0/24 to any port 6443 proto tcp comment 'VajraMesh K3s API'
  ufw allow from 10.42.0.0/16 comment 'VajraMesh pod network'
  ufw allow from 10.43.0.0/16 comment 'VajraMesh service network'
fi

test "$(cat /proc/sys/net/ipv4/ip_forward)" = "1"
if [ "$(awk '/SwapTotal/ {print $2}' /proc/meminfo)" -ne 0 ]; then
  echo "swap remains active after swapoff" >&2
  exit 1
fi

echo "K3s host preparation complete"
