# OpenClaw Provisioner

Self-service platform for provisioning [OpenClaw](https://openclaw.ai) AI assistant instances for friends via Telegram.

Send a friend a Telegram link. They tap start, connect Google, and get their own personal AI assistant in ~20 seconds.

## Architecture

```
┌─────────────────────────────────────────────────────┐
│  Hetzner VPS (CX22, Ubuntu 24.04)                   │
│                                                     │
│  ┌──────────────┐   ┌──────────────────────────┐    │
│  │ Provisioner  │   │ OAuth Handler            │    │
│  │ Telegram Bot │   │ (FastAPI + Caddy HTTPS)  │    │
│  └──────┬───────┘   └──────────┬───────────────┘    │
│         │                      │                    │
│         ▼                      ▼                    │
│  ┌─────────────────────────────────────────────┐    │
│  │  Provisioning Engine                        │    │
│  │  GitHub repo · Docker container · Secrets   │    │
│  └─────────────────────────────────────────────┘    │
│                                                     │
│  ┌────────────┐  ┌────────────┐  ┌────────────┐    │
│  │ Friend A   │  │ Friend B   │  │ Friend C   │    │
│  │ (OpenClaw) │  │ (OpenClaw) │  │ (OpenClaw) │    │
│  └────────────┘  └────────────┘  └────────────┘    │
└─────────────────────────────────────────────────────┘
```

## How it works

1. You send a friend a WhatsApp message with a link to the provisioner Telegram bot
2. Friend taps `/start`, enters their name, timezone, language, and picks Google services
3. Friend taps "Connect Google" — completes OAuth in their browser
4. Provisioner automatically: saves tokens, creates GitHub config repo, assigns model credentials, spawns Docker container
5. Friend gets a message with a link to their personal bot — done

## Operator guide

### What this repo is

This repo is the controller, not the assistant itself.

It runs one central service on your VPS that does three jobs:

- operates the provisioner Telegram bot
- handles Google OAuth callbacks over HTTPS
- provisions and monitors one dedicated OpenClaw container per friend

### How the controller works

When someone onboards through the provisioner bot:

1. The controller stores their pending profile in `state.json`
2. It sends them to Google OAuth
3. Google redirects back to the controller
4. The controller saves that user's Google tokens under `/opt/openclaw/secrets/<friend-id>/`
5. The controller assigns one unused model profile from the model pool
6. The controller optionally assigns fallback model profiles for the same user
7. The controller assigns one unused Telegram bot token from the bot pool
8. The controller creates a GitHub repo for that friend's OpenClaw config
9. The controller starts a Docker container for that friend
10. The controller sends the friend their new bot link

### How you set up the controller

You need one VPS with:

- a public domain for HTTPS and Google OAuth
- Docker
- Caddy
- Tailscale for admin-only host access
- this repo cloned into `/opt/openclaw/provisioner`
- `.env` filled from `.env.example`
- shared and pooled secrets placed in `/opt/openclaw/secrets/`

The exact setup steps are in [Deployment checklist](docs/deployment-checklist.md).

### How you create a new claw

Before onboarding a new person, make sure you still have:

- one unused file in `/opt/openclaw/secrets/model-pool/` or `/opt/openclaw/secrets/key-pool/`
- one unused file in `/opt/openclaw/secrets/bot-pool/`

Then:

1. Send them the provisioner bot link
2. They run `/start`
3. They choose name, timezone, language, and Google services
4. They complete Google OAuth
5. The controller provisions everything automatically

If provisioning succeeds, they receive the direct link to their new bot in Telegram.

### Is there a backoffice?

There is no admin web backoffice yet.

Current operations surface is:

- the provisioner bot admin commands:
  - `/status`
  - `/providers`
  - `/logs <friend-id>`
  - `/friend <friend-id>`
  - `/setmodel <friend-id> <primary-provider> [fallback-provider,...]`
  - `/clearmodel <friend-id>`
  - `/reprovision <friend-id>`
  - `/deprovision <friend-id>`
- Docker on the VPS
- the host filesystem:
  - `/opt/openclaw/state/state.json`
  - `/opt/openclaw/secrets/`
- the GitHub org containing one config repo per friend

### How you manage it after it is running

Think of it as four inventories you maintain:

- controller config in `.env`
- Google OAuth client credentials in `/opt/openclaw/secrets/google-credentials.json`
- model profiles in `/opt/openclaw/secrets/model-pool/` or legacy Anthropic keys in `/opt/openclaw/secrets/key-pool/`
- friend bot token pool in `/opt/openclaw/secrets/bot-pool/`

As long as the controller is healthy and those pools are stocked, onboarding a new claw is just sending someone through the provisioner bot flow.

## Project structure

```
provisioner/          Python application
├── bot.py            Telegram provisioner bot (onboarding flow)
├── oauth.py          FastAPI Google OAuth callback handler
├── engine.py         Orchestrates GitHub, Docker, state, secrets
├── docker_ops.py     Docker container lifecycle management
├── github_ops.py     GitHub repo creation with template substitution
├── monitor.py        Health checks and alerting
└── state.py          JSON-file state management with model/bot pools

templates/            Config templates pushed to each friend's GitHub repo
├── openclaw.json     OpenClaw config with placeholders
├── SOUL.md           Assistant personality
├── USER.md           User profile template
└── skills/           Starter skills (morning briefing)

docker/               Infrastructure
├── Dockerfile.openclaw       Friend container image
├── Dockerfile.provisioner    Provisioner service image
├── Caddyfile                 Reverse proxy config
├── docker-compose.base.yml   Base services
└── entrypoint.sh             Container startup script

tests/                core tests covering provisioning, model pools, templates, and admin helpers
```

## Security model

- **Secrets never touch GitHub** — Google tokens and provider credentials stay on VPS at `/opt/openclaw/secrets/` with `0700` permissions
- **Container isolation** — each friend gets their own Docker network
- **Read-only mounts** — containers can only read their own secrets
- **Tailscale-only dashboards** — admin access via VPN, never public
- **One model credential bucket per friend** — cost isolation and easy revocation
- **Clean deletion** — stop container, delete secrets, archive repo

## Development

```bash
# Setup
uv venv venv
uv pip install -r requirements.txt --python venv/bin/python

# Run tests
./venv/bin/python -m pytest tests/ -v

# Run locally (needs .env)
cp .env.example .env
# Fill in values...
./venv/bin/python main.py
```

## Admin commands

Via the provisioner Telegram bot (admin only):

- `/status` — container health, model profile usage, and localhost dashboard port when available
- `/providers` — provider inventory and free profile counts
- `/logs <friend-id>` — recent logs from a friend's container
- `/friend <friend-id>` — friend status, services, provider override state, GitHub repo, and localhost dashboard port
- `/setmodel <friend-id> <primary-provider> [fallback-provider,...]` — store a model override for that friend
- `/clearmodel <friend-id>` — remove a stored model override and go back to default policy
- `/reprovision <friend-id>` — rebuild config, refresh model credentials, and recreate that friend container
- `/deprovision <friend-id>` — remove a friend container, configs, secrets, and archive their GitHub repo

## Docs

- [Design document](docs/plans/2026-03-15-openclaw-provisioner-design.md)
- [Implementation plan](docs/plans/2026-03-15-openclaw-provisioner-plan.md)
- [Deployment checklist](docs/deployment-checklist.md)
- [Model pool guide](docs/model-pool.md)

## Operator scripts

- [scripts/setup-vps.sh](scripts/setup-vps.sh) — bootstrap a fresh VPS
- [scripts/preflight-check.sh](scripts/preflight-check.sh) — verify the VPS is ready before the first onboarding
