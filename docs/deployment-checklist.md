# Deployment Checklist

This is the concrete path from the current repo state to a running production instance on a fresh VPS.

## 1. Provision the VPS

On your laptop:

```bash
scp scripts/setup-vps.sh root@<VPS_IP>:/root/
ssh root@<VPS_IP> 'bash /root/setup-vps.sh'
```

Then on the VPS:

```bash
tailscale up
ufw allow in on tailscale0 to any port 18789
```

## 2. Clone the repo onto the VPS

On the VPS:

```bash
cd /opt/openclaw
git clone <YOUR_REPO_URL> provisioner
cd /opt/openclaw/provisioner
```

If this repo is private, make sure the VPS can clone it first.

## 3. Create the production `.env`

Use [`.env.example`](../.env.example) as the source of truth.

On the VPS:

```bash
cd /opt/openclaw/provisioner
cp .env.example .env
```

Required values:

- `PROVISIONER_BOT_TOKEN`: token for the main Telegram provisioner bot
- `ADMIN_TELEGRAM_ID`: your numeric Telegram user id
- `DOMAIN`: public domain pointing at the VPS, for example `openclaw-hub.xyz`
- `GOOGLE_CLIENT_ID`: Google OAuth web client id
- `GOOGLE_CLIENT_SECRET`: Google OAuth web client secret
- `GITHUB_TOKEN`: GitHub token with permission to create repos in the target org
- `GITHUB_ORG`: GitHub organization name, defaults to `openclaw-hub`

Usually keep these defaults unchanged:

- `SECRETS_DIR=/opt/openclaw/secrets`
- `STATE_FILE=/opt/openclaw/state/state.json`
- `BOT_POOL_DIR=/opt/openclaw/secrets/bot-pool`
- `TEMPLATES_DIR=./templates`

Model selection policy:

- `MODEL_POOL_DIR=/opt/openclaw/secrets/model-pool`
- `MODEL_PRIMARY_PROVIDER=anthropic`
- `MODEL_FALLBACK_PROVIDERS=minimax`

Legacy fallback:

- `KEY_POOL_DIR=/opt/openclaw/secrets/key-pool`

If `MODEL_POOL_DIR` has JSON profiles, the controller uses those. If it is empty, the controller falls back to `KEY_POOL_DIR` as an Anthropic-only pool.

## 4. Upload production secrets

The host filesystem must contain these files before first real provisioning:

```text
/opt/openclaw/secrets/google-credentials.json
/opt/openclaw/secrets/model-pool/anthropic-primary.json
/opt/openclaw/secrets/model-pool/minimax-fallback.json
/opt/openclaw/secrets/bot-pool/bot-01
/opt/openclaw/secrets/bot-pool/bot-02
```

Notes:

- `google-credentials.json` is the downloaded Google OAuth client credentials file
- each model-pool JSON file contains one provider credential and one default `model_ref`
- each `bot-*` file contains one friend bot token
- the provisioner bot token belongs in `.env`, not in the bot pool directory
- file examples are documented in [Model pool guide](model-pool.md)

Legacy alternative:

```text
/opt/openclaw/secrets/key-pool/openclaw-pool-01
/opt/openclaw/secrets/key-pool/openclaw-pool-02
```

That older layout still works for Anthropic-only deployments.

Set strict permissions:

```bash
chmod 600 /opt/openclaw/secrets/google-credentials.json
find /opt/openclaw/secrets/model-pool -maxdepth 1 -type f -exec chmod 600 {} +
find /opt/openclaw/secrets/key-pool -maxdepth 1 -type f -exec chmod 600 {} +
find /opt/openclaw/secrets/bot-pool -maxdepth 1 -type f -exec chmod 600 {} +
```

## 5. Verify Google OAuth setup

In Google Cloud Console:

- enable Gmail API
- enable Google Calendar API
- create an External OAuth app
- add your domain as an authorized domain
- add the redirect URI `https://<DOMAIN>/oauth/callback`
- while still in testing mode, add your own email as a test user

## 6. Build the images

The provisioner service image will be built automatically by Compose, but the friend container image must exist locally on the VPS Docker daemon under the expected tag.

On the VPS:

```bash
cd /opt/openclaw/provisioner
docker build -f docker/Dockerfile.openclaw -t openclaw-instance:latest .
```

Optional verification:

```bash
docker image ls | grep openclaw-instance
```

## 7. Start base services

On the VPS:

```bash
cd /opt/openclaw/provisioner/docker
docker compose -f docker-compose.base.yml up -d --build
```

Verify services:

```bash
docker compose -f docker-compose.base.yml ps
docker compose -f docker-compose.base.yml logs --tail=100
```

## 8. Verify public endpoints

From your laptop:

```bash
curl https://<DOMAIN>/health
```

Expected response:

```json
{"status":"ok"}
```

If this fails, check:

- DNS points to the VPS
- ports `80` and `443` are reachable
- Caddy is running
- the provisioner container is healthy

## 9. Verify admin bot control

In Telegram, send these to the provisioner bot from the admin account:

```text
/status
/logs friend-does-not-exist
```

Expected:

- `/status` returns the pool counts and any known friends
- `/logs` should return an error message rather than crash

## 10. Run VPS preflight

On the VPS:

```bash
cd /opt/openclaw/provisioner
bash scripts/preflight-check.sh
```

Expected:

- it exits successfully
- it prints `Preflight OK`

If it fails, fix the reported item before continuing.

## 11. Run first end-to-end onboarding with yourself

Use your own Telegram account and Google account first.

Flow to verify:

1. Start the provisioner bot
2. Complete name, timezone, language, and services
3. Tap the OAuth link and complete Google consent
4. Confirm the callback succeeds in the browser
5. Confirm the provisioner bot sends you a completion message
6. Open the friend bot link and verify it responds

On the VPS, watch logs during the run:

```bash
cd /opt/openclaw/provisioner/docker
docker compose -f docker-compose.base.yml logs -f provisioner
```

Also inspect Docker state:

```bash
docker ps --format '{{.Names}}\t{{.Status}}'
```

You should see a container named like `openclaw-friend-<hash>`.

## 12. Sanity checks after first user

Confirm these artifacts were created:

```text
/opt/openclaw/state/state.json
/opt/openclaw/secrets/<friend-id>/google-tokens.json
/opt/openclaw/secrets/<friend-id>/env-ANTHROPIC_API_KEY
```

If you configured a fallback provider, you should also see:

```text
/opt/openclaw/secrets/<friend-id>/env-MINIMAX_API_KEY
```

Confirm the GitHub repo exists in the configured org.

## 13. Known limits in the current implementation

- health monitoring alerts the admin bot, but it does not perform container repair beyond Docker's `unless-stopped` restart policy
- there is still no true admin web backoffice
- friend dashboard ports are bound to localhost on the VPS, not routed through a polished admin interface yet
- there is still no polished approval or confirmation flow around destructive admin actions like deprovisioning
