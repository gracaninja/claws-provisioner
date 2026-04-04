# TODO — OpenClaw Provisioner

## Launch goal

Get the first 2 users running with the fewest moving parts.

## What is actually required for the first 2 users

If you want the fastest path, use a single default provider for both users.

- [ ] 1 domain pointing to the VPS
- [ ] 1 Hetzner VPS running the provisioner
- [ ] 1 Google Cloud OAuth app with Gmail + Calendar enabled
- [ ] 1 GitHub token with repo create/write access
- [ ] 1 provisioner Telegram bot token
- [ ] 2 friend Telegram bot tokens
- [ ] 2 model credentials for the default provider
- [ ] production `.env` on the VPS
- [ ] base services running

## Recommended fastest setup

Use Anthropic only for the first 2 users.

- [ ] Create 2 Anthropic API keys
- [ ] Create 2 Anthropic model-pool profiles
- [ ] Set `MODEL_PRIMARY_PROVIDER=anthropic`
- [ ] Leave `MODEL_FALLBACK_PROVIDERS=` empty

This is enough for:

- user 1 with Anthropic
- user 2 with Anthropic

You do **not** need OpenRouter keys for the first 2 users unless you specifically want OpenRouter now.

## Optional fallback setup

Only do this if you want provider failover from day 1.

- [ ] Create 2 fallback-provider keys
- [ ] Create 2 fallback-provider model-pool profiles
- [ ] Set `MODEL_FALLBACK_PROVIDERS=<provider>`

If you want 2 users with:

- primary Anthropic
- fallback OpenRouter

then you need:

- [ ] 2 Anthropic keys
- [ ] 2 OpenRouter keys

That is **4 total credentials**, not 2.

## Infrastructure

- [x] Buy domain
- [x] Create Hetzner VPS
- [x] Point DNS to VPS
- [x] Bootstrap VPS with `scripts/setup-vps.sh`
- [x] Set up Tailscale on VPS
- [ ] Clone latest repo on VPS and pull newest changes
- [ ] Build `openclaw-instance:latest` on VPS
- [ ] Restart `docker-compose.base.yml`
- [ ] Run `scripts/preflight-check.sh`

## Accounts and secrets

- [x] Create Google Cloud project
- [x] Configure OAuth consent screen
- [x] Create OAuth credentials
- [x] Download Google credentials JSON
- [x] Create GitHub org/repo setup
- [ ] Create GitHub fine-grained PAT for the controller
- [ ] Save `GITHUB_TOKEN` in VPS `.env`
- [ ] Create provisioner Telegram bot
- [ ] Create 2 friend Telegram bots
- [ ] Get `ADMIN_TELEGRAM_ID`

## Model pool for launch

### Simplest launch path

- [ ] Create `anthropic-01.json`
- [ ] Create `anthropic-02.json`
- [ ] Upload them to `/opt/openclaw/secrets/model-pool/`

### If using OpenRouter as fallback

- [ ] Create `openrouter-01.json`
- [ ] Create `openrouter-02.json`
- [ ] Add provider config for OpenRouter if you choose this route

## Production config

- [ ] Fill `.env` on VPS from `.env.example`
- [ ] Set `DOMAIN`
- [ ] Set `PROVISIONER_BOT_TOKEN`
- [ ] Set `ADMIN_TELEGRAM_ID`
- [ ] Set `GOOGLE_CLIENT_ID`
- [ ] Set `GOOGLE_CLIENT_SECRET`
- [ ] Set `GITHUB_TOKEN`
- [ ] Set `GITHUB_ORG`
- [ ] Set `MODEL_POOL_DIR=/opt/openclaw/secrets/model-pool`
- [ ] Set `MODEL_PRIMARY_PROVIDER=anthropic`
- [ ] Leave `MODEL_FALLBACK_PROVIDERS=` empty for the fastest launch

## Smoke test

- [ ] `/status` works in the provisioner bot
- [ ] `/providers` shows model inventory
- [ ] Self-onboard one test friend
- [ ] Confirm container starts
- [ ] Confirm friend bot responds
- [ ] Self-onboard second test friend

## Lightweight backoffice

- [x] `/providers`
- [x] `/friend <friend-id>`
- [x] `/setmodel <friend-id> <primary-provider> [fallback-provider,...]`
- [x] `/clearmodel <friend-id>`
- [x] `/reprovision <friend-id>`

## After the first 2 users are stable

- [ ] Add OpenRouter provider support cleanly
- [ ] Add Ollama/OpenClaw cloud model profiles
- [ ] Evaluate `glm-5:cloud` as a default
- [ ] Evaluate `kimi-k2.5:cloud` as a fallback
- [ ] Evaluate `minimax-m2.7:cloud` for cheaper default/fallback
- [ ] Add BYOK for user-supplied provider keys
- [ ] Add friend-safe reprovision/confirmation flow
- [ ] Add a small web backoffice if Telegram becomes limiting

## Nice-to-have later

- [ ] Google app verification
- [ ] Per-friend subdomains
- [ ] Multi-VPS support
- [ ] Dashboard proxying per friend
