# OpenClaw Provisioner — CLAUDE.md

## Project overview

Self-service platform for provisioning OpenClaw AI assistant instances for friends. A Telegram bot walks friends through onboarding (name, timezone, language, Google services), handles OAuth, creates a GitHub config repo, assigns an Anthropic API key from a pool, and spawns an isolated Docker container running OpenClaw.

## Tech stack

- **Python 3.13** with `uv` as package manager (never use pip)
- **python-telegram-bot** for the provisioner bot
- **FastAPI** for the Google OAuth callback handler
- **Docker SDK** for container management
- **PyGithub** for GitHub repo operations
- **Caddy** for reverse proxy with auto-HTTPS
- **Tailscale** for admin VPN access

## Commands

```bash
# Install dependencies
uv pip install -r requirements.txt --python venv/bin/python

# Run tests
./venv/bin/python -m pytest tests/ -v

# Run the app (needs .env configured)
./venv/bin/python main.py
```

## Architecture

- `provisioner/state.py` — JSON file-based state management, API key pool, bot token pool
- `provisioner/github_ops.py` — creates private repos in the `openclaw-hub` GitHub org with templated configs
- `provisioner/docker_ops.py` — spawns/stops containers, each with isolated network and read-only secrets mount
- `provisioner/oauth.py` — FastAPI app handling Google OAuth flow, saves tokens to VPS secrets dir
- `provisioner/engine.py` — orchestrator tying state, GitHub, Docker, and secrets together
- `provisioner/bot.py` — Telegram bot with ConversationHandler for onboarding + admin commands
- `provisioner/monitor.py` — health checker for container status
- `main.py` — wires everything together, runs bot + OAuth server

## Key design decisions

- **Secrets never in GitHub** — Google tokens and API keys live on VPS at `/opt/openclaw/secrets/<friend-id>/` with `0700` permissions
- **One API key per friend** — pre-created pool with `openclaw-pool-XX` naming for cost isolation
- **One Telegram bot per friend** — pre-created bot token pool assigned during provisioning
- **No database** — `state.json` tracks everything, sufficient for <20 friends
- **Template substitution** — `{{PLACEHOLDER}}` patterns in template files replaced during repo creation

## Testing

All modules have unit tests using `unittest.mock` to avoid external dependencies. Tests don't need Docker, GitHub, or Telegram.

## Security priorities

This handles friends' Google data — security is a design pillar:
- Container network isolation (each friend gets own Docker network)
- Secrets mounted read-only into containers
- Only port 443 and SSH exposed publicly
- Dashboards behind Tailscale
- `exec.ask: "on"` in all OpenClaw instances
