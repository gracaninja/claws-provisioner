# OpenClaw Provisioner — Design Document

**Date:** 2026-03-15
**Status:** Approved
**Design pillars:** Dead simple for friends. Secure by default.

---

## Overview

A self-service OpenClaw provisioning platform where friends tap a Telegram link, connect Google, and get their own AI assistant in ~20 seconds.

## Architecture

```
┌─────────────────────────────────────────────────────┐
│  Hetzner VPS (CX22, Ubuntu 24.04)                   │
│                                                     │
│  ┌──────────────┐   ┌──────────────────────────┐    │
│  │ Provisioner  │   │ OAuth Handler            │    │
│  │ Telegram Bot │   │ (FastAPI, port 8080)     │    │
│  │ (Python)     │   │ behind Caddy reverse     │    │
│  └──────┬───────┘   │ proxy with auto-HTTPS    │    │
│         │           └──────────┬───────────────┘    │
│         │                      │                    │
│         ▼                      ▼                    │
│  ┌─────────────────────────────────────────────┐    │
│  │  Provisioning Engine                        │    │
│  │  - Creates GitHub repo (org: openclaw-hub)  │    │
│  │  - Pushes template configs                  │    │
│  │  - Stores secrets to /opt/openclaw/secrets/ │    │
│  │  - Assigns API key from pool                │    │
│  │  - Spawns Docker container                  │    │
│  └─────────────────────────────────────────────┘    │
│                                                     │
│  ┌────────────┐  ┌────────────┐  ┌────────────┐    │
│  │ Friend A   │  │ Friend B   │  │ Friend C   │    │
│  │ container  │  │ container  │  │ container  │    │
│  │ (OpenClaw) │  │ (OpenClaw) │  │ (OpenClaw) │    │
│  └────────────┘  └────────────┘  └────────────┘    │
│                                                     │
│  /opt/openclaw/secrets/<id>/  ← 0700 permissions    │
│  (Google tokens, API keys — never in GitHub)        │
│                                                     │
│  Caddy ← auto-HTTPS, Tailscale-only dashboards     │
└─────────────────────────────────────────────────────┘
```

## Friend Onboarding Flow

1. You send friend a WhatsApp message with a Telegram link to the provisioner bot
2. Friend opens Telegram, hits `/start`
3. Bot greets them, shows a "Connect Google" inline button
4. Friend taps, sees Google OAuth consent screen (with "unverified app" warning — you walk them through it)
5. Friend selects services (Calendar, Gmail, or both) and clicks Allow
6. OAuth callback hits the server:
   - Tokens saved to `/opt/openclaw/secrets/<friend-id>/`
   - GitHub repo created in `openclaw-hub` org with template configs
   - API key assigned from pre-created pool
   - Docker container spawns and starts
7. Bot messages friend: "You're all set! Talk to your assistant here: t.me/FriendBot"
8. ~20 seconds total wait

## Security Model

### Secrets isolation
- `/opt/openclaw/secrets/<friend-id>/` — permissions `0700`, owned by root
- Each container only mounts its own secrets directory (read-only)
- Containers run as non-root user inside

### Network isolation
- Each container gets its own Docker network
- Only Caddy and the provisioner can talk to containers
- Dashboards only accessible via Tailscale IP
- Only port 443 (HTTPS) and SSH exposed publicly

### API key management
- Pre-created Anthropic API key pool with `openclaw-pool-XX` naming
- One key per friend, tracked in `state.json`
- Keys stored in `/opt/openclaw/secrets/key-pool/` until assigned
- Per-key usage visible in Anthropic dashboard

### Friend boundaries
- Cannot access other friends' containers, secrets, or dashboards
- Cannot see infrastructure or know other users exist
- OpenClaw `exec.ask: "on"` stays enabled

### Revocation & deletion
- Google tokens revocable per friend
- Deleting a friend = stop container, delete secrets dir, archive GitHub repo
- No data lingers after removal

## Tech Stack

### Dependencies
- Python 3.12+ with `python-telegram-bot`, `fastapi`, `docker` SDK, `PyGithub`
- Docker + Docker Compose on VPS
- Caddy for reverse proxy + auto-HTTPS
- Tailscale for admin access

### Repo structure
```
openclaw-provisioner/
├── provisioner/
│   ├── bot.py                 ← Telegram provisioner bot
│   ├── oauth.py               ← FastAPI OAuth callback handler
│   ├── engine.py              ← provisioning logic
│   └── monitor.py             ← health checks, /status, /logs
├── templates/
│   ├── openclaw.json          ← base config (from wife's setup)
│   ├── SOUL.md
│   ├── USER.md
│   └── skills/                ← starter skills
├── docker/
│   ├── Dockerfile.openclaw    ← OpenClaw container image
│   ├── Caddyfile              ← reverse proxy config
│   └── docker-compose.base.yml
├── scripts/
│   └── setup-vps.sh           ← VPS bootstrap script
├── state.json                 ← friend state (no database)
├── .env.example
└── README.md
```

### GitHub
- Org: `openclaw-hub`
- One repo per friend: config files only (SOUL.md, USER.md, openclaw.json, skills)
- No secrets in repos — ever

## Monitoring

- `/status` bot command: container health, uptime, key pool usage
- Telegram alerts if a container goes down
- `/logs <friend>` bot command for quick log inspection
- Dashboards proxied by Caddy, accessible via Tailscale only

## Infrastructure

- **VPS:** Hetzner CX22 (2 vCPU, 4GB RAM), upgrade to CX32 at ~5 friends
- **Domain:** Cheap domain (Cloudflare Registrar or Namecheap)
- **State:** `state.json` file — no database needed for <20 friends
- **Starter config:** Cloned from wife's OpenClaw setup

## Future Work

- BYOK (bring your own Anthropic key)
- Per-friend subdomains
- Google app verification (if scaling beyond close friends)
- Multi-VPS support
