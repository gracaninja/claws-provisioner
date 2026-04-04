#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="${1:-$(pwd)}"
ENV_FILE="${PROJECT_ROOT}/.env"

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "Missing ${ENV_FILE}" >&2
  echo "Create it from .env.example before running preflight." >&2
  exit 1
fi

set -a
source "${ENV_FILE}"
set +a

required_env_vars=(
  PROVISIONER_BOT_TOKEN
  ADMIN_TELEGRAM_ID
  DOMAIN
  GOOGLE_CLIENT_ID
  GOOGLE_CLIENT_SECRET
  GITHUB_TOKEN
  GITHUB_ORG
  SECRETS_DIR
  STATE_FILE
  BOT_POOL_DIR
)

missing=0

echo "==> Checking environment variables"
for var_name in "${required_env_vars[@]}"; do
  if [[ -z "${!var_name:-}" ]]; then
    echo "Missing env var: ${var_name}" >&2
    missing=1
  fi
done

if ! [[ "${ADMIN_TELEGRAM_ID:-}" =~ ^[0-9]+$ ]]; then
  echo "ADMIN_TELEGRAM_ID must be numeric." >&2
  missing=1
fi

echo "==> Checking directories"
required_dirs=(
  "${SECRETS_DIR}"
  "${BOT_POOL_DIR}"
  "$(dirname "${STATE_FILE}")"
)

for dir_path in "${required_dirs[@]}"; do
  if [[ ! -d "${dir_path}" ]]; then
    echo "Missing directory: ${dir_path}" >&2
    missing=1
  fi
done

echo "==> Checking secret files"
if [[ ! -f "${SECRETS_DIR}/google-credentials.json" ]]; then
  echo "Missing ${SECRETS_DIR}/google-credentials.json" >&2
  missing=1
fi

if [[ -n "${MODEL_POOL_DIR:-}" && -d "${MODEL_POOL_DIR}" ]] && compgen -G "${MODEL_POOL_DIR}/*" > /dev/null; then
  :
elif [[ -n "${KEY_POOL_DIR:-}" && -d "${KEY_POOL_DIR}" ]] && compgen -G "${KEY_POOL_DIR}/*" > /dev/null; then
  :
else
  echo "No model profiles found in MODEL_POOL_DIR or KEY_POOL_DIR" >&2
  missing=1
fi

if ! compgen -G "${BOT_POOL_DIR}/*" > /dev/null; then
  echo "No friend bot tokens found in ${BOT_POOL_DIR}" >&2
  missing=1
fi

echo "==> Checking host tools"
for cmd in docker git curl jq; do
  if ! command -v "${cmd}" >/dev/null 2>&1; then
    echo "Missing command: ${cmd}" >&2
    missing=1
  fi
done

if ! systemctl is-active --quiet docker; then
  echo "Docker service is not active." >&2
  missing=1
fi

if command -v caddy >/dev/null 2>&1 && systemctl is-active --quiet caddy; then
  :
elif docker ps --format '{{.Names}}' | grep -q '^docker-caddy-1$'; then
  :
else
  echo "Caddy is neither active as a system service nor running in Docker." >&2
  missing=1
fi

if command -v tailscale >/dev/null 2>&1; then
  if ! tailscale status >/dev/null 2>&1; then
    echo "Tailscale is installed but not connected." >&2
    missing=1
  fi
else
  echo "Missing command: tailscale" >&2
  missing=1
fi

echo "==> Checking OpenClaw image"
if ! docker image inspect openclaw-instance:latest >/dev/null 2>&1; then
  echo "Missing Docker image: openclaw-instance:latest" >&2
  missing=1
fi

echo "==> Checking HTTPS health endpoint"
if ! curl -fsS "https://${DOMAIN}/health" >/dev/null 2>&1; then
  if ! curl -kfsS "https://${DOMAIN}/health" >/dev/null 2>&1; then
    echo "Health check failed for https://${DOMAIN}/health" >&2
    missing=1
  fi
fi

if [[ "${missing}" -ne 0 ]]; then
  echo "" >&2
  echo "Preflight failed. Fix the issues above before onboarding the first friend." >&2
  exit 1
fi

echo ""
echo "Preflight OK. The controller looks ready for a self-onboarding test."
