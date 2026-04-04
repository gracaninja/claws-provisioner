#!/usr/bin/env bash
set -euo pipefail

REPO_URL="${GITHUB_REPO_URL}"
SECRETS_DIR="/secrets"
CONFIG_REPO_DIR="${CONFIG_REPO_DIR:-/config-repo}"

if [ -d "${CONFIG_REPO_DIR}" ] && [ -f "${CONFIG_REPO_DIR}/openclaw.json" ]; then
    echo "=== Using mounted config snapshot ==="
    cp -r "${CONFIG_REPO_DIR}" /home/openclaw/.openclaw-repo
else
    echo "=== Cloning config repo ==="
    git clone "${REPO_URL}" /home/openclaw/.openclaw-repo
fi

echo "=== Setting up OpenClaw workspace ==="
mkdir -p /home/openclaw/.openclaw/workspace/skills

cp /home/openclaw/.openclaw-repo/openclaw.json /home/openclaw/.openclaw/openclaw.json
cp /home/openclaw/.openclaw-repo/SOUL.md /home/openclaw/.openclaw/workspace/SOUL.md
cp /home/openclaw/.openclaw-repo/USER.md /home/openclaw/.openclaw/workspace/USER.md

if [ -d "/home/openclaw/.openclaw-repo/skills" ]; then
    cp -r /home/openclaw/.openclaw-repo/skills/* /home/openclaw/.openclaw/workspace/skills/ 2>/dev/null || true
fi

echo "=== Setting up secrets ==="
mkdir -p /home/openclaw/.openclaw/credentials
if [ -f "${SECRETS_DIR}/google-tokens.json" ]; then
    cp "${SECRETS_DIR}/google-tokens.json" /home/openclaw/.openclaw/credentials/
fi
if [ -f "${SECRETS_DIR}/google-credentials.json" ]; then
    cp "${SECRETS_DIR}/google-credentials.json" /home/openclaw/.openclaw/credentials/
fi

if [ -f "${SECRETS_DIR}/google-credentials.json" ]; then
    gog auth credentials /home/openclaw/.openclaw/credentials/google-credentials.json
fi

echo "=== Injecting API key ==="
if [ -f "${SECRETS_DIR}/anthropic-key" ]; then
    export ANTHROPIC_API_KEY=$(cat "${SECRETS_DIR}/anthropic-key")
fi

for env_file in "${SECRETS_DIR}"/env-*; do
    if [ -f "${env_file}" ]; then
        env_name="$(basename "${env_file}" | sed 's/^env-//')"
        export "${env_name}=$(cat "${env_file}")"
    fi
done

echo "=== Starting OpenClaw gateway ==="
exec openclaw gateway start
