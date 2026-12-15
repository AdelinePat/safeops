#!/usr/bin/env bash
# Runs the integration tests against a throwaway container of the production image, then removes it.
#
#   tests/integration/run.sh              build vampi:ci, run everything
#   SKIP_BUILD=1 tests/integration/run.sh reuse the existing vampi:ci image
#   tests/integration/run.sh -k books     extra arguments go to pytest
#
# Needs Docker, openssl and a Python with requirements-dev.txt installed.
set -euo pipefail

cd "$(dirname "$0")/../.."

# fresh secrets for this run only: never the ones of your .env
SECRET_KEY="$(openssl rand -hex 32)"
ADMIN_PASSWORD="$(openssl rand -hex 16)"
export SECRET_KEY ADMIN_PASSWORD
export ADMIN_USERNAME=admin
export IT_PORT="${IT_PORT:-5011}"
export APP_URL="http://127.0.0.1:$IT_PORT"
export APP_IMAGE=vampi:ci

PYTHON="${PYTHON:-python3}"
# own project, container, port and volume: never touches your vampi-secure or its database
COMPOSE=(docker compose -p safeops-it -f tests/integration/docker-compose.it.yaml)

if curl -s -o /dev/null "$APP_URL/"; then
  echo "Something already answers on $APP_URL . Stop it, or pick another port: IT_PORT=5012 tests/integration/run.sh" >&2
  exit 1
fi

if [ "${SKIP_BUILD:-0}" != "1" ]; then
  docker build -t "$APP_IMAGE" .
fi

cleanup() { "${COMPOSE[@]}" down -v > /dev/null 2>&1 || true; }
trap cleanup EXIT

start_app() {
  RATE_LIMIT_ENABLED="$1" "${COMPOSE[@]}" up -d --no-build --force-recreate vampi-it
  for _ in $(seq 1 30); do
    if curl -fs -o /dev/null "$APP_URL/"; then return 0; fi
    sleep 1
  done
  echo "App did not start" >&2
  "${COMPOSE[@]}" logs vampi-it >&2
  exit 1
}

status=0

# 1. the suite, limiter off: it logs in far more than 5 times a minute
start_app false
RATE_LIMIT_ENABLED=false "$PYTHON" -m pytest tests/integration -m "not ratelimit" "$@" || status=$?

# 2. the rate limit test (#13), alone, on a fresh container with the limiter on
start_app true
# exit code 5 = nothing selected (e.g. with -k), not a failure
RATE_LIMIT_ENABLED=true "$PYTHON" -m pytest tests/integration -m ratelimit "$@" || { rc=$?; [ "$rc" -eq 5 ] || status=$rc; }

exit "$status"
