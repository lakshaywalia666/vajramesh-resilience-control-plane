#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
compose=(docker compose --project-directory "$repo_root" -f "$repo_root/compose.yaml")
command_name="${1:-start}"

require_docker() {
  command -v docker >/dev/null 2>&1 || { echo "Docker is required." >&2; exit 1; }
  docker info >/dev/null 2>&1 || { echo "Docker is installed but the engine is not running." >&2; exit 1; }
  docker compose version >/dev/null 2>&1 || { echo "Docker Compose v2 is required." >&2; exit 1; }
}

require_docker
case "$command_name" in
  start)
    export SOURCE_REVISION="$(git -C "$repo_root" rev-parse --short HEAD 2>/dev/null || printf local)"
    "${compose[@]}" up --build --detach --wait
    curl --fail --silent --show-error http://127.0.0.1:8080/health
    printf '\nVajraMesh is ready: http://127.0.0.1:8080/\n'
    ;;
  stop)
    "${compose[@]}" down
    echo "VajraMesh stopped. Persistent data was retained."
    ;;
  restart)
    "${compose[@]}" down
    "$0" start
    ;;
  status)
    "${compose[@]}" ps
    curl --fail --silent --show-error http://127.0.0.1:8080/health || true
    ;;
  logs)
    "${compose[@]}" logs --follow --tail 200
    ;;
  test)
    export PYTHONPATH="$repo_root/src"
    if [[ -x "$repo_root/.venv/bin/python" ]]; then
      "$repo_root/.venv/bin/python" -m unittest discover -s "$repo_root/tests" -v
    else
      python3 -m unittest discover -s "$repo_root/tests" -v
    fi
    ;;
  *)
    echo "Usage: $0 {start|stop|restart|status|logs|test}" >&2
    exit 2
    ;;
esac
