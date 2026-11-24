#!/usr/bin/env bash
set -euo pipefail

usage() {
  echo "Usage: $0 deploy|status --target HOST --identity PRIVATE_KEY [--user USER] [--namespace NS] [--version VERSION]" >&2
  exit 2
}

action="${1:-}"
[[ "$action" == "deploy" || "$action" == "status" ]] || usage
shift
target=""; identity=""; ssh_user="ubuntu"; namespace="vajramesh"; version="1.3.0"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --target) target="${2:-}"; shift 2 ;;
    --identity) identity="${2:-}"; shift 2 ;;
    --user) ssh_user="${2:-}"; shift 2 ;;
    --namespace) namespace="${2:-}"; shift 2 ;;
    --version) version="${2:-}"; shift 2 ;;
    *) usage ;;
  esac
done
[[ -n "$target" && -f "$identity" ]] || usage
[[ "$ssh_user" =~ ^[a-z_][a-z0-9_-]{0,31}$ ]] || { echo "Unsafe SSH user." >&2; exit 2; }
[[ "$namespace" =~ ^[a-z0-9]([-a-z0-9]*[a-z0-9])?$ ]] || { echo "Unsafe namespace." >&2; exit 2; }

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
destination="$ssh_user@$target"
ssh_options=(-o BatchMode=yes -o StrictHostKeyChecking=yes -i "$identity")

command -v ssh >/dev/null || { echo "ssh is required." >&2; exit 1; }
if [[ "$action" == "status" ]]; then
  ssh "${ssh_options[@]}" "$destination" "sudo k3s kubectl -n '$namespace' get pods,service,pvc -o wide"
  exit
fi

for tool in scp docker helm; do
  command -v "$tool" >/dev/null || { echo "$tool is required." >&2; exit 1; }
done
docker info >/dev/null 2>&1 || { echo "Docker is installed but the engine is not running." >&2; exit 1; }

temp_root="$(mktemp -d)"
cleanup() { rm -rf -- "$temp_root"; }
trap cleanup EXIT

image="vajramesh/control-plane:$version"
revision="$(git -C "$repo_root" rev-parse --short HEAD 2>/dev/null || printf local)"
docker build --build-arg "SOURCE_REVISION=$revision" --tag "$image" "$repo_root"
docker save --output "$temp_root/control-plane.tar" "$image"
helm template vajramesh "$repo_root/infrastructure/helm/vajramesh-control-plane" \
  --namespace "$namespace" \
  --set-string image.repository=vajramesh/control-plane \
  --set-string "image.tag=$version" \
  --set-string image.pullPolicy=IfNotPresent > "$temp_root/release.yaml"
cat > "$temp_root/namespace.yaml" <<EOF
apiVersion: v1
kind: Namespace
metadata:
  name: $namespace
  labels:
    app.kubernetes.io/part-of: vajramesh
EOF

remote_dir="/tmp/vajramesh-deploy-$(date +%s)"
ssh "${ssh_options[@]}" "$destination" "install -d -m 0700 '$remote_dir'"
scp "${ssh_options[@]}" "$temp_root/control-plane.tar" "$temp_root/release.yaml" "$temp_root/namespace.yaml" "$destination:$remote_dir/"
ssh "${ssh_options[@]}" "$destination" \
  "sudo k3s ctr images import '$remote_dir/control-plane.tar' && sudo k3s kubectl apply -f '$remote_dir/namespace.yaml' && sudo k3s kubectl apply -f '$remote_dir/release.yaml' && sudo k3s kubectl -n '$namespace' rollout status deployment/control-plane --timeout=180s && sudo k3s kubectl -n '$namespace' rollout status deployment/vajramesh-opa --timeout=180s && rm -f '$remote_dir/control-plane.tar' '$remote_dir/release.yaml' '$remote_dir/namespace.yaml' && rmdir '$remote_dir'"

echo "VajraMesh $version deployed to $destination."
echo "Use SSH plus a server-side kubectl port-forward to access the private service."
