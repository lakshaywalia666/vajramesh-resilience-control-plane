#!/usr/bin/env bash
set -euo pipefail

EXPECTED_ADDRESS="${VAJRAMESH_GATEWAY_ADDRESS:-192.168.1.18/24}"
EXPECTED_GATEWAY="${VAJRAMESH_DEFAULT_GATEWAY:-192.168.1.1}"
MIN_MEMORY_MIB="${VAJRAMESH_MIN_MEMORY_MIB:-12000}"
MIN_ROOT_FREE_GIB="${VAJRAMESH_MIN_ROOT_FREE_GIB:-25}"

source /etc/os-release

address=$(ip -4 -o address show dev wlo1 | awk '{print $4}' | head -n 1)
default_gateway=$(ip -4 route show default | awk '{print $3}' | head -n 1)
memory_mib=$(awk '/MemTotal/ {printf "%d", $2 / 1024}' /proc/meminfo)
root_free_gib=$(df -BG --output=avail / | tail -n 1 | tr -dc '0-9')
swap_mib=$(awk '/SwapTotal/ {printf "%d", $2 / 1024}' /proc/meminfo)
cgroup_version=$([ -f /sys/fs/cgroup/cgroup.controllers ] && echo 2 || echo 1)
time_sync=$(timedatectl show -p NTPSynchronized --value 2>/dev/null || echo unknown)

printf 'hostname=%s\n' "$(hostname)"
printf 'os=%s\n' "$PRETTY_NAME"
printf 'kernel=%s\n' "$(uname -r)"
printf 'architecture=%s\n' "$(uname -m)"
printf 'cpu_threads=%s\n' "$(nproc)"
printf 'memory_mib=%s\n' "$memory_mib"
printf 'root_free_gib=%s\n' "$root_free_gib"
printf 'swap_mib=%s\n' "$swap_mib"
printf 'cgroup_version=%s\n' "$cgroup_version"
printf 'ntp_synchronized=%s\n' "$time_sync"
printf 'address=%s\n' "$address"
printf 'default_gateway=%s\n' "$default_gateway"
printf 'internet=%s\n' "$(ping -c 1 -W 2 1.1.1.1 >/dev/null && echo ok || echo failed)"
printf 'dns=%s\n' "$(getent ahostsv4 ubuntu.com >/dev/null && echo ok || echo failed)"
printf 'listening_ports=%s\n' "$(ss -H -lnt | awk '{print $4}' | sed 's/.*://' | sort -nu | paste -sd, -)"

failures=0
if [ "$address" != "$EXPECTED_ADDRESS" ]; then
  printf 'FAIL expected address %s, found %s\n' "$EXPECTED_ADDRESS" "$address" >&2
  failures=$((failures + 1))
fi
if [ "$default_gateway" != "$EXPECTED_GATEWAY" ]; then
  printf 'FAIL expected gateway %s, found %s\n' "$EXPECTED_GATEWAY" "$default_gateway" >&2
  failures=$((failures + 1))
fi
if [ "$memory_mib" -lt "$MIN_MEMORY_MIB" ]; then
  printf 'FAIL memory %s MiB is below target %s MiB\n' "$memory_mib" "$MIN_MEMORY_MIB" >&2
  failures=$((failures + 1))
fi
if [ "$root_free_gib" -lt "$MIN_ROOT_FREE_GIB" ]; then
  printf 'FAIL root free space %s GiB is below target %s GiB\n' "$root_free_gib" "$MIN_ROOT_FREE_GIB" >&2
  failures=$((failures + 1))
fi

if [ "$failures" -gt 0 ]; then
  exit 1
fi
printf 'preflight=passed\n'
