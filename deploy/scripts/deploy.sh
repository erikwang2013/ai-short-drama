#!/usr/bin/env bash
# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
# Thin wrapper around the compose stack. No secrets stored here.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
COMPOSE_FILE="$ROOT/deploy/compose/docker-compose.yml"
ENV_FILE="$ROOT/deploy/compose/.env"

compose() {
    if [[ -f "$ENV_FILE" ]]; then
        docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" "$@"
    else
        echo "error: $ENV_FILE not found; run deploy/scripts/install.sh or copy deploy/compose/.env.example to deploy/compose/.env and replace every change-me secret" >&2
        exit 1
    fi
}

usage() {
    cat <<'EOF'
Usage: deploy/scripts/deploy.sh <command> [args]

  install             one-click install (env + build + start + migrate + seed)
  up [services...]    build and start the stack in the background
  down [args...]      stop and remove containers (pass -v to delete volumes)
  ps                  show service status and health
  logs [services...]  follow container logs
  build [services...] build images without starting
EOF
}

cmd="${1:-}"
shift || true
case "$cmd" in
    install) exec "$ROOT/deploy/scripts/install.sh" "$@" ;;
    up)    compose up -d --build "$@" ;;
    down)  compose down "$@" ;;
    ps)    compose ps "$@" ;;
    logs)  compose logs -f --tail=100 "$@" ;;
    build) compose build "$@" ;;
    -h|--help|help) usage ;;
    *) usage >&2; exit 2 ;;
esac
