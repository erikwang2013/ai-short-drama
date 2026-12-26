#!/usr/bin/env bash
# Thin wrapper around the compose stack and the static site image. No secrets stored here.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
COMPOSE_FILE="$ROOT/deploy/compose/docker-compose.yml"
ENV_FILE="$ROOT/deploy/compose/.env"
SITE_IMAGE="${SITE_IMAGE:-ai-short-drama-site}:${IMAGE_TAG:-dev}"
SITE_CONTAINER="${SITE_CONTAINER:-ai-short-drama-site}"
SITE_PORT="${SITE_PORT:-8081}"

compose() {
    if [[ -f "$ENV_FILE" ]]; then
        docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" "$@"
    else
        echo "warning: $ENV_FILE not found; using compose defaults (cp deploy/compose/.env.example deploy/compose/.env first)" >&2
        docker compose -f "$COMPOSE_FILE" "$@"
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
  site                build and (re)start the static site container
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
    site)
        docker build -f "$ROOT/deploy/site/Dockerfile" -t "$SITE_IMAGE" "$ROOT"
        docker rm -f "$SITE_CONTAINER" >/dev/null 2>&1 || true
        docker run -d --name "$SITE_CONTAINER" --restart unless-stopped \
            -p "${SITE_PORT}:80" "$SITE_IMAGE"
        echo "site: http://localhost:${SITE_PORT}/ai-short-drama/"
        ;;
    -h|--help|help) usage ;;
    *) usage >&2; exit 2 ;;
esac
