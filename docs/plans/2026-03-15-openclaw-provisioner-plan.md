# OpenClaw Provisioner — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build a self-service platform where friends tap a Telegram link, connect Google, and get their own OpenClaw AI assistant in ~20 seconds.

**Architecture:** A single Hetzner VPS runs a Python provisioner (Telegram bot + FastAPI OAuth handler) that orchestrates Docker containers — one per friend. Friend configs live in GitHub repos (no secrets), secrets stay on VPS filesystem with strict permissions. Caddy handles HTTPS and dashboard proxying.

**Tech Stack:** Python 3.12+, python-telegram-bot, FastAPI, Docker SDK, PyGithub, Caddy, Tailscale

---

## Phase 1: Infrastructure Setup (Manual — on your laptop + Hetzner console)

These tasks are done manually through web UIs and SSH. They set up the foundation everything else runs on.

---

### Task 1: Buy Domain & Configure DNS

**Why:** Google OAuth needs a real domain for the callback URL. Caddy needs it for auto-HTTPS.

**Step 1: Buy the domain**

Go to [Cloudflare Registrar](https://dash.cloudflare.com) or [Namecheap](https://www.namecheap.com).
Pick something cheap (`.xyz`, `.click`, `.dev` — ~€2-3/year).
Example: `openclaw-hub.xyz`

**Step 2: Note the domain**

You'll configure DNS after creating the VPS (need the IP first).

**Step 3: Done — move to Task 2**

---

### Task 2: Create Hetzner VPS

**Step 1: Create the server**

Go to [Hetzner Cloud Console](https://console.hetzner.cloud).
- Type: CX22 (2 vCPU, 4GB RAM, 40GB disk)
- Image: Ubuntu 24.04
- Location: Same region as your other VPSes (likely `fsn1` or `nbg1`)
- SSH key: Add your public key
- Name: `openclaw-hub`

**Step 2: Note the IP**

Copy the public IP (e.g., `65.21.x.x`). You'll need it for DNS.

**Step 3: Point domain to VPS**

Go back to your domain registrar's DNS settings.
Add an A record:
```
Type: A
Name: @ (or empty — means root domain)
Value: <VPS IP>
TTL: 300
```

**Step 4: Verify DNS propagation**

```bash
dig +short openclaw-hub.xyz
# Should return your VPS IP
```

**Step 5: Commit a note**

No code yet — just verify you can SSH in:
```bash
ssh root@<VPS IP>
```

---

### Task 3: Bootstrap VPS with setup script

**Files:**
- Create: `scripts/setup-vps.sh`

**Step 1: Write the VPS bootstrap script**

```bash
#!/usr/bin/env bash
set -euo pipefail

# ============================================================
# OpenClaw Hub — VPS Bootstrap Script
# Run as root on a fresh Ubuntu 24.04 Hetzner CX22
# Usage: curl -sL <raw-github-url> | bash
# ============================================================

echo "=== Updating system ==="
apt-get update && apt-get upgrade -y

echo "=== Installing essentials ==="
apt-get install -y \
  curl git ufw fail2ban jq \
  ca-certificates gnupg

echo "=== Installing Docker ==="
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | \
  gpg --dearmor -o /etc/apt/keyrings/docker.gpg
chmod a+r /etc/apt/keyrings/docker.gpg

echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
  https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" | \
  tee /etc/apt/sources.list.d/docker.list > /dev/null

apt-get update
apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin

echo "=== Installing Caddy ==="
apt-get install -y debian-keyring debian-archive-keyring apt-transport-https
curl -1sLf 'https://dl.cloudflare.com/content/deb/key.gpg' | \
  gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg 2>/dev/null || true
curl -1sLf 'https://dl.cloudflare.com/content/deb/stable/deb/debian/deb.deb' > /dev/null 2>&1 || true

# Use official Caddy install
curl -1sLf 'https://dl.cloudflare.com/content/deb/key.gpg' > /dev/null 2>&1 || true
apt-get install -y caddy || {
  # Fallback: install from GitHub releases
  CADDY_VERSION="2.8.4"
  curl -Lo /tmp/caddy.deb "https://github.com/caddyserver/caddy/releases/download/v${CADDY_VERSION}/caddy_${CADDY_VERSION}_linux_amd64.deb"
  dpkg -i /tmp/caddy.deb
  rm /tmp/caddy.deb
}

echo "=== Installing Tailscale ==="
curl -fsSL https://tailscale.com/install.sh | sh

echo "=== Installing Node.js 22 (needed inside containers, but also useful on host) ==="
curl -fsSL https://deb.nodesource.com/setup_22.x | bash -
apt-get install -y nodejs

echo "=== Installing Python 3.12 + pip ==="
apt-get install -y python3 python3-pip python3-venv

echo "=== Creating directory structure ==="
mkdir -p /opt/openclaw/secrets/key-pool
mkdir -p /opt/openclaw/state
mkdir -p /opt/openclaw/provisioner

# Secrets directory: root-only
chmod 0700 /opt/openclaw/secrets
chmod 0700 /opt/openclaw/secrets/key-pool

echo "=== Configuring firewall ==="
ufw default deny incoming
ufw default allow outgoing
ufw allow ssh
ufw allow 443/tcp  # HTTPS for OAuth callback
# Dashboard access via Tailscale only (added after tailscale up)
ufw --force enable

echo "=== Enabling fail2ban ==="
systemctl enable --now fail2ban

echo "=== Done! ==="
echo ""
echo "Next steps:"
echo "  1. Run: tailscale up"
echo "  2. Allow dashboard port via Tailscale:"
echo "     ufw allow in on tailscale0 to any port 18789"
echo "  3. Clone the provisioner repo to /opt/openclaw/provisioner"
echo "  4. Set up .env and start services"
```

**Step 2: Copy to VPS and run**

```bash
scp scripts/setup-vps.sh root@<VPS IP>:/root/
ssh root@<VPS IP> 'bash /root/setup-vps.sh'
```

**Step 3: Set up Tailscale**

```bash
ssh root@<VPS IP>
tailscale up
# Follow the auth URL it prints
ufw allow in on tailscale0 to any port 18789
```

**Step 4: Verify everything**

```bash
ssh root@<VPS IP>
docker --version        # Should show 24.x+
caddy version           # Should show 2.x
tailscale status        # Should show connected
node --version          # Should show v22.x
python3 --version       # Should show 3.12+
ufw status              # Should show SSH + 443 + tailscale rules
ls -la /opt/openclaw/   # Should show secrets/ state/ provisioner/
```

**Step 5: Commit**

```bash
git add scripts/setup-vps.sh
git commit -m "feat: add VPS bootstrap script"
```

---

### Task 4: Set Up Google Cloud OAuth Credentials

**Why:** Friends need to authorize Google access. You need a Google Cloud project with OAuth credentials.

**Step 1: Create Google Cloud project**

1. Go to [Google Cloud Console](https://console.cloud.google.com)
2. Create new project: "OpenClaw Hub"
3. Enable APIs:
   - Gmail API
   - Google Calendar API

**Step 2: Configure OAuth consent screen**

1. Go to APIs & Services → OAuth consent screen
2. User type: External
3. App name: "OpenClaw Hub"
4. Support email: your email
5. Authorized domains: your domain (e.g., `openclaw-hub.xyz`)
6. Scopes: add Gmail readonly + Calendar full access
7. Test users: add your two friends' emails (while app is in testing mode)

**Step 3: Create OAuth credentials**

1. Go to APIs & Services → Credentials
2. Create OAuth 2.0 Client ID
3. Application type: Web application
4. Name: "OpenClaw Hub Provisioner"
5. Authorized redirect URI: `https://yourdomain.com/oauth/callback`
6. Download the JSON — save as `credentials.json`

**Step 4: Upload credentials to VPS**

```bash
scp credentials.json root@<VPS IP>:/opt/openclaw/secrets/google-credentials.json
chmod 600 /opt/openclaw/secrets/google-credentials.json
```

**Note:** While the app is in "Testing" mode, only emails you add as test users can authorize. This avoids the scary "unverified" warning for your first friends.

---

### Task 5: Create GitHub Organization & Token

**Step 1: Create the org**

1. Go to [github.com/organizations/new](https://github.com/organizations/new)
2. Plan: Free
3. Name: `openclaw-hub` (or similar)

**Step 2: Create a fine-grained Personal Access Token**

1. Go to Settings → Developer Settings → Personal Access Tokens → Fine-grained tokens
2. Name: "openclaw-provisioner"
3. Resource owner: `openclaw-hub` (the org)
4. Repository access: All repositories
5. Permissions:
   - Repository: Contents (Read and Write), Metadata (Read)
   - Organization: Members (Read) — optional
6. Generate and copy the token

**Step 3: Save token on VPS**

```bash
ssh root@<VPS IP>
echo "ghp_your_token_here" > /opt/openclaw/secrets/github-token
chmod 600 /opt/openclaw/secrets/github-token
```

---

### Task 6: Create Telegram Bots

**Why:** You need one provisioner bot + one bot per friend.

**Step 1: Create the provisioner bot**

1. Open Telegram, message [@BotFather](https://t.me/BotFather)
2. Send `/newbot`
3. Name: "OpenClaw Setup" (or similar)
4. Username: `OpenClawSetupBot` (must be unique)
5. Copy the bot token

**Step 2: Create friend bots (2 for now)**

Repeat with BotFather:
- Friend A bot: name it something personal (e.g., "Alex's Assistant")
- Friend B bot: same pattern

**Step 3: Save tokens on VPS**

```bash
ssh root@<VPS IP>

# Provisioner bot
echo "BOT_TOKEN_HERE" > /opt/openclaw/secrets/provisioner-bot-token
chmod 600 /opt/openclaw/secrets/provisioner-bot-token

# Friend bot tokens (pool)
mkdir -p /opt/openclaw/secrets/bot-pool
echo "FRIEND_A_BOT_TOKEN" > /opt/openclaw/secrets/bot-pool/bot-01
echo "FRIEND_B_BOT_TOKEN" > /opt/openclaw/secrets/bot-pool/bot-02
chmod 600 /opt/openclaw/secrets/bot-pool/*
```

---

### Task 7: Create Anthropic API Key Pool

**Step 1: Create keys**

1. Go to [console.anthropic.com](https://console.anthropic.com)
2. Settings → API Keys
3. Create 2 keys:
   - Name: `openclaw-pool-01`
   - Name: `openclaw-pool-02`

**Step 2: Save keys on VPS**

```bash
ssh root@<VPS IP>
echo "sk-ant-..." > /opt/openclaw/secrets/key-pool/openclaw-pool-01
echo "sk-ant-..." > /opt/openclaw/secrets/key-pool/openclaw-pool-02
chmod 600 /opt/openclaw/secrets/key-pool/*
```

---

## Phase 2: OpenClaw Container Image

Build the Docker image that each friend's container will run.

---

### Task 8: Create the OpenClaw Dockerfile

**Files:**
- Create: `docker/Dockerfile.openclaw`

**Step 1: Write the Dockerfile**

```dockerfile
# Base image: Ubuntu 24.04 with Node.js 22
FROM ubuntu:24.04

ARG DEBIAN_FRONTEND=noninteractive

# Install system dependencies
RUN apt-get update && apt-get install -y \
    curl git jq ca-certificates gnupg \
    && rm -rf /var/lib/apt/lists/*

# Install Node.js 22
RUN curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
    && apt-get install -y nodejs \
    && rm -rf /var/lib/apt/lists/*

# Install Go (for gog CLI)
RUN curl -fsSL https://go.dev/dl/go1.22.5.linux-amd64.tar.gz | tar -C /usr/local -xzf -
ENV PATH="/usr/local/go/bin:/root/go/bin:${PATH}"

# Install gog CLI
RUN git clone https://github.com/steipete/gogcli.git /tmp/gogcli \
    && cd /tmp/gogcli && make build \
    && cp bin/gog /usr/local/bin/ \
    && rm -rf /tmp/gogcli

# Install OpenClaw
RUN npm install -g openclaw

# Create non-root user
RUN useradd -m -s /bin/bash openclaw

# Switch to openclaw user
USER openclaw
WORKDIR /home/openclaw

# OpenClaw config will be mounted at ~/.openclaw
# Secrets will be mounted read-only

# Expose dashboard port
EXPOSE 18789

# Entrypoint script
COPY --chown=openclaw:openclaw docker/entrypoint.sh /home/openclaw/entrypoint.sh
RUN chmod +x /home/openclaw/entrypoint.sh

ENTRYPOINT ["/home/openclaw/entrypoint.sh"]
```

**Step 2: Write the entrypoint script**

Create: `docker/entrypoint.sh`

```bash
#!/usr/bin/env bash
set -euo pipefail

REPO_URL="${GITHUB_REPO_URL}"
SECRETS_DIR="/secrets"

echo "=== Cloning config repo ==="
git clone "${REPO_URL}" /home/openclaw/.openclaw-repo

echo "=== Setting up OpenClaw workspace ==="
mkdir -p /home/openclaw/.openclaw/workspace/skills

# Copy config files from repo
cp /home/openclaw/.openclaw-repo/openclaw.json /home/openclaw/.openclaw/openclaw.json
cp /home/openclaw/.openclaw-repo/SOUL.md /home/openclaw/.openclaw/workspace/SOUL.md
cp /home/openclaw/.openclaw-repo/USER.md /home/openclaw/.openclaw/workspace/USER.md

# Copy skills if they exist
if [ -d "/home/openclaw/.openclaw-repo/skills" ]; then
    cp -r /home/openclaw/.openclaw-repo/skills/* /home/openclaw/.openclaw/workspace/skills/ 2>/dev/null || true
fi

echo "=== Setting up secrets ==="
# Copy Google credentials
mkdir -p /home/openclaw/.openclaw/credentials
if [ -f "${SECRETS_DIR}/google-tokens.json" ]; then
    cp "${SECRETS_DIR}/google-tokens.json" /home/openclaw/.openclaw/credentials/
fi
if [ -f "${SECRETS_DIR}/google-credentials.json" ]; then
    cp "${SECRETS_DIR}/google-credentials.json" /home/openclaw/.openclaw/credentials/
fi

# Set up gog with Google account
if [ -f "${SECRETS_DIR}/google-credentials.json" ]; then
    gog auth credentials /home/openclaw/.openclaw/credentials/google-credentials.json
fi

echo "=== Injecting API key ==="
# Read Anthropic key from secrets mount
if [ -f "${SECRETS_DIR}/anthropic-key" ]; then
    export ANTHROPIC_API_KEY=$(cat "${SECRETS_DIR}/anthropic-key")
fi

echo "=== Starting OpenClaw gateway ==="
exec openclaw gateway start
```

**Step 3: Build the image locally for testing**

```bash
docker build -f docker/Dockerfile.openclaw -t openclaw-instance .
```

**Step 4: Commit**

```bash
git add docker/Dockerfile.openclaw docker/entrypoint.sh
git commit -m "feat: add OpenClaw container image and entrypoint"
```

---

### Task 9: Create Template Configs (from wife's setup)

**Files:**
- Create: `templates/openclaw.json`
- Create: `templates/SOUL.md`
- Create: `templates/USER.md`
- Create: `templates/skills/morning-briefing/SKILL.md`

**Step 1: Create base openclaw.json**

```json
{
  "model": {
    "provider": "anthropic",
    "name": "claude-sonnet-4-5-20250929"
  },
  "channel": {
    "type": "telegram",
    "token": "{{TELEGRAM_BOT_TOKEN}}"
  },
  "exec": {
    "ask": "on"
  },
  "gateway": {
    "bind": "0.0.0.0",
    "port": 18789
  },
  "env": {
    "vars": {
      "GOG_ACCOUNT": "{{USER_EMAIL}}"
    }
  },
  "cron": {
    "jobs": [
      {
        "id": "morning-briefing",
        "schedule": "0 8 * * *",
        "message": "Good morning! Give me my morning briefing.",
        "deliver": true,
        "channel": "last"
      }
    ]
  }
}
```

Note: `{{TELEGRAM_BOT_TOKEN}}` and `{{USER_EMAIL}}` are placeholders replaced by the provisioning engine.

**Step 2: Create template SOUL.md**

```markdown
You are a helpful personal AI assistant. You communicate in a friendly, concise style.

- Be proactive: suggest next steps when relevant
- Default to short answers unless asked for detail
- Use the user's preferred language (check USER.md)
- For calendar and email tasks, use the gog CLI
- Always ask before running commands (exec.ask is on)
- Date format: DD/MM/YYYY
- Time format: 24h
```

**Step 3: Create template USER.md**

```markdown
# About {{USER_NAME}}

- Name: {{USER_NAME}}
- Email: {{USER_EMAIL}}
- Timezone: {{USER_TIMEZONE}}
- Language: {{USER_LANGUAGE}}

## Google Services
- {{GOOGLE_SERVICES}}

## Notes
This is your personal AI assistant. You can customize this file to add more context about yourself — the more the assistant knows, the more personalized its help will be.
```

**Step 4: Create morning briefing skill**

```markdown
---
name: morning-briefing
description: When the user asks for a morning briefing or when triggered by cron, provide a summary of today's calendar events and recent important emails.
---

# Morning Briefing

When asked for a morning briefing:

1. Fetch today's calendar events:
   ```bash
   gog calendar events primary --from $(date -u +%Y-%m-%dT00:00:00Z) --to $(date -u +%Y-%m-%dT23:59:59Z)
   ```

2. Fetch recent unread emails (last 12 hours):
   ```bash
   gog gmail search 'is:unread newer_than:12h'
   ```

3. Present a summary:
   - Calendar: list events chronologically with times
   - Email: group by urgency (action needed / FYI / skip)
   - If a meeting is in the next 2 hours, highlight it

Keep the briefing under 10 lines unless there's a lot to report.
```

**Step 5: Commit**

```bash
git add templates/
git commit -m "feat: add OpenClaw template configs and starter skills"
```

---

## Phase 3: Provisioner Application

The Python application that ties everything together.

---

### Task 10: Project setup and state management

**Files:**
- Create: `provisioner/__init__.py`
- Create: `provisioner/state.py`
- Create: `tests/__init__.py`
- Create: `tests/test_state.py`
- Create: `requirements.txt`
- Create: `.env.example`

**Step 1: Create requirements.txt**

```
python-telegram-bot==21.6
fastapi==0.115.0
uvicorn==0.32.0
docker==7.1.0
PyGithub==2.5.0
google-auth==2.36.0
google-auth-oauthlib==1.2.1
google-auth-httplib2==0.2.0
httpx==0.28.0
python-dotenv==1.0.1
pytest==8.3.0
pytest-asyncio==0.24.0
```

**Step 2: Create .env.example**

```bash
# Telegram
PROVISIONER_BOT_TOKEN=          # From BotFather — the setup bot
ADMIN_TELEGRAM_ID=              # Your Telegram user ID (for /status, /logs)

# Domain
DOMAIN=openclaw-hub.xyz

# Google OAuth
GOOGLE_CLIENT_ID=               # From Google Cloud Console
GOOGLE_CLIENT_SECRET=           # From Google Cloud Console

# GitHub
GITHUB_TOKEN=                   # Fine-grained PAT for openclaw-hub org
GITHUB_ORG=openclaw-hub

# Paths (defaults work on VPS)
SECRETS_DIR=/opt/openclaw/secrets
STATE_FILE=/opt/openclaw/state/state.json
KEY_POOL_DIR=/opt/openclaw/secrets/key-pool
BOT_POOL_DIR=/opt/openclaw/secrets/bot-pool
```

**Step 3: Write the failing test for state management**

```python
# tests/test_state.py
import json
import os
import tempfile
import pytest
from provisioner.state import StateManager


@pytest.fixture
def state_file():
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump({"friends": {}}, f)
        path = f.name
    yield path
    os.unlink(path)


@pytest.fixture
def state_manager(state_file):
    return StateManager(state_file)


def test_empty_state_has_no_friends(state_manager):
    assert state_manager.list_friends() == {}


def test_add_friend(state_manager):
    state_manager.add_friend(
        friend_id="friend-abc123",
        name="Alex",
        email="alex@gmail.com",
        telegram_user_id=12345,
        telegram_bot_token="bot-token-01",
        github_repo="openclaw-hub/friend-abc123",
        anthropic_key_name="openclaw-pool-01",
        google_services=["calendar", "gmail"],
    )
    friends = state_manager.list_friends()
    assert "friend-abc123" in friends
    assert friends["friend-abc123"]["name"] == "Alex"
    assert friends["friend-abc123"]["status"] == "provisioning"


def test_update_friend_status(state_manager):
    state_manager.add_friend(
        friend_id="friend-abc123",
        name="Alex",
        email="alex@gmail.com",
        telegram_user_id=12345,
        telegram_bot_token="bot-token-01",
        github_repo="openclaw-hub/friend-abc123",
        anthropic_key_name="openclaw-pool-01",
        google_services=["calendar"],
    )
    state_manager.update_status("friend-abc123", "active")
    friend = state_manager.get_friend("friend-abc123")
    assert friend["status"] == "active"


def test_get_available_api_key(state_manager):
    # No keys assigned yet, pool has keys
    key_pool_dir = tempfile.mkdtemp()
    with open(os.path.join(key_pool_dir, "openclaw-pool-01"), "w") as f:
        f.write("sk-ant-fake-key-01")
    with open(os.path.join(key_pool_dir, "openclaw-pool-02"), "w") as f:
        f.write("sk-ant-fake-key-02")

    state_manager.key_pool_dir = key_pool_dir
    key_name, key_value = state_manager.get_available_api_key()
    assert key_name.startswith("openclaw-pool-")
    assert key_value.startswith("sk-ant-")


def test_no_available_key_raises(state_manager):
    key_pool_dir = tempfile.mkdtemp()  # empty
    state_manager.key_pool_dir = key_pool_dir
    with pytest.raises(RuntimeError, match="No available API keys"):
        state_manager.get_available_api_key()


def test_get_available_bot_token(state_manager):
    bot_pool_dir = tempfile.mkdtemp()
    with open(os.path.join(bot_pool_dir, "bot-01"), "w") as f:
        f.write("fake-bot-token-01")

    state_manager.bot_pool_dir = bot_pool_dir
    bot_name, bot_token = state_manager.get_available_bot_token()
    assert bot_name == "bot-01"
    assert bot_token == "fake-bot-token-01"


def test_state_persists_to_disk(state_file):
    sm1 = StateManager(state_file)
    sm1.add_friend(
        friend_id="friend-xyz",
        name="Bob",
        email="bob@gmail.com",
        telegram_user_id=67890,
        telegram_bot_token="bot-token-02",
        github_repo="openclaw-hub/friend-xyz",
        anthropic_key_name="openclaw-pool-02",
        google_services=["calendar", "gmail"],
    )

    # New instance reads from same file
    sm2 = StateManager(state_file)
    assert "friend-xyz" in sm2.list_friends()


def test_remove_friend(state_manager):
    state_manager.add_friend(
        friend_id="friend-del",
        name="Charlie",
        email="charlie@gmail.com",
        telegram_user_id=11111,
        telegram_bot_token="bot-token-03",
        github_repo="openclaw-hub/friend-del",
        anthropic_key_name="openclaw-pool-01",
        google_services=["calendar"],
    )
    state_manager.remove_friend("friend-del")
    assert "friend-del" not in state_manager.list_friends()
```

**Step 4: Run tests to verify they fail**

```bash
python -m pytest tests/test_state.py -v
# Expected: FAIL — provisioner.state module doesn't exist
```

**Step 5: Write the implementation**

```python
# provisioner/__init__.py
```

```python
# tests/__init__.py
```

```python
# provisioner/state.py
import json
import os
from datetime import datetime, timezone


class StateManager:
    """Manages friend provisioning state via a JSON file."""

    def __init__(self, state_file: str, key_pool_dir: str = "", bot_pool_dir: str = ""):
        self.state_file = state_file
        self.key_pool_dir = key_pool_dir
        self.bot_pool_dir = bot_pool_dir
        self._load()

    def _load(self):
        if os.path.exists(self.state_file):
            with open(self.state_file, "r") as f:
                self._state = json.load(f)
        else:
            self._state = {"friends": {}}

    def _save(self):
        with open(self.state_file, "w") as f:
            json.dump(self._state, f, indent=2)

    def list_friends(self) -> dict:
        return self._state["friends"]

    def get_friend(self, friend_id: str) -> dict:
        return self._state["friends"][friend_id]

    def add_friend(
        self,
        friend_id: str,
        name: str,
        email: str,
        telegram_user_id: int,
        telegram_bot_token: str,
        github_repo: str,
        anthropic_key_name: str,
        google_services: list[str],
    ):
        self._state["friends"][friend_id] = {
            "name": name,
            "email": email,
            "telegram_user_id": telegram_user_id,
            "telegram_bot_token": telegram_bot_token,
            "github_repo": github_repo,
            "anthropic_key_name": anthropic_key_name,
            "google_services": google_services,
            "status": "provisioning",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        self._save()

    def update_status(self, friend_id: str, status: str):
        self._state["friends"][friend_id]["status"] = status
        self._save()

    def remove_friend(self, friend_id: str):
        del self._state["friends"][friend_id]
        self._save()

    def get_available_api_key(self) -> tuple[str, str]:
        """Returns (key_name, key_value) for an unassigned API key."""
        assigned_keys = {
            f["anthropic_key_name"]
            for f in self._state["friends"].values()
        }
        for filename in sorted(os.listdir(self.key_pool_dir)):
            if filename not in assigned_keys:
                path = os.path.join(self.key_pool_dir, filename)
                with open(path, "r") as f:
                    return filename, f.read().strip()
        raise RuntimeError("No available API keys in pool")

    def get_available_bot_token(self) -> tuple[str, str]:
        """Returns (bot_name, bot_token) for an unassigned bot."""
        assigned_bots = {
            f["telegram_bot_token"]
            for f in self._state["friends"].values()
        }
        for filename in sorted(os.listdir(self.bot_pool_dir)):
            path = os.path.join(self.bot_pool_dir, filename)
            with open(path, "r") as f:
                token = f.read().strip()
            if token not in assigned_bots:
                return filename, token
        raise RuntimeError("No available bot tokens in pool")
```

**Step 6: Run tests to verify they pass**

```bash
python -m pytest tests/test_state.py -v
# Expected: all PASS
```

**Step 7: Commit**

```bash
git add provisioner/ tests/ requirements.txt .env.example
git commit -m "feat: add state management with API key and bot token pools"
```

---

### Task 11: GitHub repo provisioning

**Files:**
- Create: `provisioner/github_ops.py`
- Create: `tests/test_github_ops.py`

**Step 1: Write the failing test**

```python
# tests/test_github_ops.py
import os
import tempfile
import pytest
from unittest.mock import MagicMock, patch
from provisioner.github_ops import GitHubProvisioner


@pytest.fixture
def templates_dir():
    d = tempfile.mkdtemp()
    with open(os.path.join(d, "openclaw.json"), "w") as f:
        f.write('{"channel": {"token": "{{TELEGRAM_BOT_TOKEN}}"}}')
    with open(os.path.join(d, "SOUL.md"), "w") as f:
        f.write("You are a helpful assistant.")
    with open(os.path.join(d, "USER.md"), "w") as f:
        f.write("# About {{USER_NAME}}\n- Email: {{USER_EMAIL}}")
    os.makedirs(os.path.join(d, "skills", "morning-briefing"), exist_ok=True)
    with open(os.path.join(d, "skills", "morning-briefing", "SKILL.md"), "w") as f:
        f.write("---\nname: morning-briefing\n---\nBriefing skill")
    return d


@patch("provisioner.github_ops.Github")
def test_create_repo(mock_github_cls, templates_dir):
    mock_github = MagicMock()
    mock_github_cls.return_value = mock_github
    mock_org = MagicMock()
    mock_github.get_organization.return_value = mock_org
    mock_repo = MagicMock()
    mock_repo.full_name = "openclaw-hub/friend-abc123"
    mock_org.create_repo.return_value = mock_repo

    provisioner = GitHubProvisioner(
        token="fake-token",
        org="openclaw-hub",
        templates_dir=templates_dir,
    )
    repo_name = provisioner.create_friend_repo(
        friend_id="friend-abc123",
        name="Alex",
        email="alex@gmail.com",
        telegram_bot_token="bot-token-01",
        timezone="Europe/Lisbon",
        language="English",
        google_services=["calendar", "gmail"],
    )

    mock_org.create_repo.assert_called_once()
    assert repo_name == "openclaw-hub/friend-abc123"


@patch("provisioner.github_ops.Github")
def test_template_substitution(mock_github_cls, templates_dir):
    mock_github = MagicMock()
    mock_github_cls.return_value = mock_github
    mock_org = MagicMock()
    mock_github.get_organization.return_value = mock_org
    mock_repo = MagicMock()
    mock_repo.full_name = "openclaw-hub/friend-abc123"
    mock_org.create_repo.return_value = mock_repo

    provisioner = GitHubProvisioner(
        token="fake-token",
        org="openclaw-hub",
        templates_dir=templates_dir,
    )
    provisioner.create_friend_repo(
        friend_id="friend-abc123",
        name="Alex",
        email="alex@gmail.com",
        telegram_bot_token="bot-token-01",
        timezone="Europe/Lisbon",
        language="English",
        google_services=["calendar", "gmail"],
    )

    # Check that create_file was called with substituted content
    calls = mock_repo.create_file.call_args_list
    filenames = [call[0][0] for call in calls]
    assert "openclaw.json" in filenames
    assert "SOUL.md" in filenames
    assert "USER.md" in filenames

    # Check USER.md has substituted values
    user_md_call = [c for c in calls if c[0][0] == "USER.md"][0]
    content = user_md_call[0][1]  # second positional arg is content
    assert "Alex" in content
    assert "alex@gmail.com" in content
```

**Step 2: Run tests to verify they fail**

```bash
python -m pytest tests/test_github_ops.py -v
# Expected: FAIL
```

**Step 3: Write the implementation**

```python
# provisioner/github_ops.py
import os
from github import Github


class GitHubProvisioner:
    """Creates and manages friend config repos in the GitHub org."""

    def __init__(self, token: str, org: str, templates_dir: str):
        self.github = Github(token)
        self.org_name = org
        self.templates_dir = templates_dir

    def create_friend_repo(
        self,
        friend_id: str,
        name: str,
        email: str,
        telegram_bot_token: str,
        timezone: str,
        language: str,
        google_services: list[str],
    ) -> str:
        """Creates a GitHub repo with templated config files. Returns full repo name."""
        org = self.github.get_organization(self.org_name)
        repo = org.create_repo(
            name=friend_id,
            private=True,
            description=f"OpenClaw config for {name}",
            auto_init=False,
        )

        substitutions = {
            "{{USER_NAME}}": name,
            "{{USER_EMAIL}}": email,
            "{{TELEGRAM_BOT_TOKEN}}": telegram_bot_token,
            "{{USER_TIMEZONE}}": timezone,
            "{{USER_LANGUAGE}}": language,
            "{{GOOGLE_SERVICES}}": ", ".join(google_services),
        }

        self._push_templates(repo, substitutions)
        return repo.full_name

    def _push_templates(self, repo, substitutions: dict):
        """Push all template files to the repo with substitutions applied."""
        for root, dirs, files in os.walk(self.templates_dir):
            for filename in files:
                filepath = os.path.join(root, filename)
                rel_path = os.path.relpath(filepath, self.templates_dir)

                with open(filepath, "r") as f:
                    content = f.read()

                for placeholder, value in substitutions.items():
                    content = content.replace(placeholder, value)

                repo.create_file(
                    path=rel_path,
                    message=f"Add {rel_path}",
                    content=content,
                )

    def delete_repo(self, friend_id: str):
        """Archive and delete a friend's repo."""
        org = self.github.get_organization(self.org_name)
        repo = org.get_repo(friend_id)
        repo.edit(archived=True)
```

**Step 4: Run tests to verify they pass**

```bash
python -m pytest tests/test_github_ops.py -v
# Expected: all PASS
```

**Step 5: Commit**

```bash
git add provisioner/github_ops.py tests/test_github_ops.py
git commit -m "feat: add GitHub repo provisioning with template substitution"
```

---

### Task 12: Docker container management

**Files:**
- Create: `provisioner/docker_ops.py`
- Create: `tests/test_docker_ops.py`

**Step 1: Write the failing test**

```python
# tests/test_docker_ops.py
from unittest.mock import MagicMock, patch
import pytest
from provisioner.docker_ops import DockerProvisioner


@patch("provisioner.docker_ops.docker.from_env")
def test_spawn_container(mock_docker_from_env):
    mock_client = MagicMock()
    mock_docker_from_env.return_value = mock_client
    mock_network = MagicMock()
    mock_client.networks.create.return_value = mock_network
    mock_container = MagicMock()
    mock_container.name = "openclaw-friend-abc123"
    mock_container.status = "running"
    mock_client.containers.run.return_value = mock_container

    provisioner = DockerProvisioner(
        image="openclaw-instance:latest",
        secrets_base_dir="/opt/openclaw/secrets",
    )
    container_name = provisioner.spawn(
        friend_id="friend-abc123",
        github_repo_url="https://github.com/openclaw-hub/friend-abc123.git",
        anthropic_key="sk-ant-fake",
        telegram_bot_token="fake-bot-token",
    )

    assert container_name == "openclaw-friend-abc123"
    mock_client.containers.run.assert_called_once()
    # Verify secrets dir is mounted read-only
    call_kwargs = mock_client.containers.run.call_args[1]
    volumes = call_kwargs["volumes"]
    secrets_mount = volumes["/opt/openclaw/secrets/friend-abc123"]
    assert secrets_mount["mode"] == "ro"


@patch("provisioner.docker_ops.docker.from_env")
def test_stop_and_remove(mock_docker_from_env):
    mock_client = MagicMock()
    mock_docker_from_env.return_value = mock_client
    mock_container = MagicMock()
    mock_client.containers.get.return_value = mock_container

    provisioner = DockerProvisioner(
        image="openclaw-instance:latest",
        secrets_base_dir="/opt/openclaw/secrets",
    )
    provisioner.stop_and_remove("friend-abc123")

    mock_container.stop.assert_called_once()
    mock_container.remove.assert_called_once()


@patch("provisioner.docker_ops.docker.from_env")
def test_get_container_status(mock_docker_from_env):
    mock_client = MagicMock()
    mock_docker_from_env.return_value = mock_client
    mock_container = MagicMock()
    mock_container.status = "running"
    mock_container.attrs = {"State": {"StartedAt": "2026-03-15T10:00:00Z"}}
    mock_client.containers.get.return_value = mock_container

    provisioner = DockerProvisioner(
        image="openclaw-instance:latest",
        secrets_base_dir="/opt/openclaw/secrets",
    )
    status = provisioner.get_status("friend-abc123")

    assert status["running"] is True
    assert "started_at" in status
```

**Step 2: Run tests to verify they fail**

```bash
python -m pytest tests/test_docker_ops.py -v
# Expected: FAIL
```

**Step 3: Write the implementation**

```python
# provisioner/docker_ops.py
import os
import docker


class DockerProvisioner:
    """Manages Docker containers for friend OpenClaw instances."""

    def __init__(self, image: str, secrets_base_dir: str):
        self.client = docker.from_env()
        self.image = image
        self.secrets_base_dir = secrets_base_dir

    def spawn(
        self,
        friend_id: str,
        github_repo_url: str,
        anthropic_key: str,
        telegram_bot_token: str,
    ) -> str:
        """Spawn a new OpenClaw container for a friend. Returns container name."""
        container_name = f"openclaw-{friend_id}"
        secrets_dir = os.path.join(self.secrets_base_dir, friend_id)

        # Create isolated network for this friend
        network_name = f"net-{friend_id}"
        self.client.networks.create(network_name, driver="bridge")

        container = self.client.containers.run(
            self.image,
            name=container_name,
            detach=True,
            restart_policy={"Name": "unless-stopped"},
            environment={
                "GITHUB_REPO_URL": github_repo_url,
                "ANTHROPIC_API_KEY": anthropic_key,
                "TELEGRAM_BOT_TOKEN": telegram_bot_token,
            },
            volumes={
                secrets_dir: {"bind": "/secrets", "mode": "ro"},
            },
            network=network_name,
            ports={"18789/tcp": None},  # Random host port, Caddy will proxy
        )

        return container.name

    def stop_and_remove(self, friend_id: str):
        """Stop and remove a friend's container and network."""
        container_name = f"openclaw-{friend_id}"
        network_name = f"net-{friend_id}"

        container = self.client.containers.get(container_name)
        container.stop(timeout=10)
        container.remove()

        try:
            network = self.client.networks.get(network_name)
            network.remove()
        except docker.errors.NotFound:
            pass

    def get_status(self, friend_id: str) -> dict:
        """Get status of a friend's container."""
        container_name = f"openclaw-{friend_id}"
        try:
            container = self.client.containers.get(container_name)
            return {
                "running": container.status == "running",
                "status": container.status,
                "started_at": container.attrs["State"]["StartedAt"],
            }
        except docker.errors.NotFound:
            return {"running": False, "status": "not_found", "started_at": None}

    def get_logs(self, friend_id: str, tail: int = 50) -> str:
        """Get recent logs from a friend's container."""
        container_name = f"openclaw-{friend_id}"
        container = self.client.containers.get(container_name)
        return container.logs(tail=tail).decode("utf-8")

    def list_all(self) -> list[dict]:
        """List all OpenClaw containers and their status."""
        containers = self.client.containers.list(
            all=True,
            filters={"name": "openclaw-"},
        )
        return [
            {
                "name": c.name,
                "friend_id": c.name.removeprefix("openclaw-"),
                "status": c.status,
            }
            for c in containers
        ]
```

**Step 4: Run tests to verify they pass**

```bash
python -m pytest tests/test_docker_ops.py -v
# Expected: all PASS
```

**Step 5: Commit**

```bash
git add provisioner/docker_ops.py tests/test_docker_ops.py
git commit -m "feat: add Docker container management for friend instances"
```

---

### Task 13: OAuth handler

**Files:**
- Create: `provisioner/oauth.py`
- Create: `tests/test_oauth.py`

**Step 1: Write the failing test**

```python
# tests/test_oauth.py
import pytest
from unittest.mock import patch, MagicMock, AsyncMock
from fastapi.testclient import TestClient
from provisioner.oauth import create_oauth_app


@pytest.fixture
def app():
    return create_oauth_app(
        client_id="fake-client-id",
        client_secret="fake-client-secret",
        redirect_uri="https://example.com/oauth/callback",
        secrets_dir="/tmp/test-secrets",
        on_oauth_complete=AsyncMock(),
    )


@pytest.fixture
def client(app):
    return TestClient(app)


def test_oauth_start_redirects(client):
    response = client.get(
        "/oauth/start?state=friend-abc123&services=calendar,gmail",
        follow_redirects=False,
    )
    assert response.status_code == 307 or response.status_code == 302
    location = response.headers["location"]
    assert "accounts.google.com" in location
    assert "fake-client-id" in location


def test_oauth_callback_missing_code(client):
    response = client.get("/oauth/callback?state=friend-abc123")
    assert response.status_code == 400


@patch("provisioner.oauth.httpx.AsyncClient")
@pytest.mark.asyncio
async def test_oauth_callback_exchanges_code(mock_httpx_cls, app):
    mock_client_instance = AsyncMock()
    mock_httpx_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client_instance)
    mock_httpx_cls.return_value.__aexit__ = AsyncMock(return_value=False)
    mock_client_instance.post.return_value = MagicMock(
        status_code=200,
        json=lambda: {
            "access_token": "fake-access",
            "refresh_token": "fake-refresh",
            "token_type": "Bearer",
            "expires_in": 3600,
        },
    )

    from fastapi.testclient import TestClient
    client = TestClient(app)
    response = client.get(
        "/oauth/callback?code=fake-code&state=friend-abc123",
    )
    # Should succeed (or redirect to success page)
    assert response.status_code in [200, 302]
```

**Step 2: Run tests to verify they fail**

```bash
python -m pytest tests/test_oauth.py -v
# Expected: FAIL
```

**Step 3: Write the implementation**

```python
# provisioner/oauth.py
import json
import os
from typing import Callable, Awaitable
from urllib.parse import urlencode

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse


GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"

SCOPES = {
    "calendar": "https://www.googleapis.com/auth/calendar",
    "gmail": "https://www.googleapis.com/auth/gmail.readonly",
}


def create_oauth_app(
    client_id: str,
    client_secret: str,
    redirect_uri: str,
    secrets_dir: str,
    on_oauth_complete: Callable[[str, dict], Awaitable[None]],
) -> FastAPI:
    """Create the FastAPI app that handles Google OAuth flow."""

    app = FastAPI(title="OpenClaw OAuth Handler")

    @app.get("/oauth/start")
    async def oauth_start(state: str, services: str = "calendar"):
        """Redirect user to Google's OAuth consent screen."""
        service_list = [s.strip() for s in services.split(",")]
        scope = " ".join(SCOPES[s] for s in service_list if s in SCOPES)

        params = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": scope,
            "access_type": "offline",
            "prompt": "consent",
            "state": f"{state}:{services}",
        }
        url = f"{GOOGLE_AUTH_URL}?{urlencode(params)}"
        return RedirectResponse(url)

    @app.get("/oauth/callback")
    async def oauth_callback(request: Request, code: str = None, state: str = None):
        """Handle Google's OAuth callback."""
        if not code:
            return JSONResponse(
                {"error": "Missing authorization code"},
                status_code=400,
            )

        # Parse state: "friend-id:services"
        parts = state.split(":", 1) if state else ["unknown", "calendar"]
        friend_id = parts[0]
        services = parts[1] if len(parts) > 1 else "calendar"

        # Exchange code for tokens
        async with httpx.AsyncClient() as http_client:
            response = await http_client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "code": code,
                    "grant_type": "authorization_code",
                    "redirect_uri": redirect_uri,
                },
            )

        if response.status_code != 200:
            return JSONResponse(
                {"error": "Failed to exchange code for tokens"},
                status_code=500,
            )

        tokens = response.json()

        # Save tokens to secrets directory
        friend_secrets_dir = os.path.join(secrets_dir, friend_id)
        os.makedirs(friend_secrets_dir, mode=0o700, exist_ok=True)

        tokens_path = os.path.join(friend_secrets_dir, "google-tokens.json")
        with open(tokens_path, "w") as f:
            json.dump(tokens, f)
        os.chmod(tokens_path, 0o600)

        # Trigger the rest of provisioning
        await on_oauth_complete(friend_id, {
            "tokens": tokens,
            "services": services.split(","),
        })

        return HTMLResponse(
            "<html><body><h1>All set!</h1>"
            "<p>You can close this window and go back to Telegram.</p>"
            "</body></html>"
        )

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    return app
```

**Step 4: Run tests to verify they pass**

```bash
python -m pytest tests/test_oauth.py -v
# Expected: all PASS
```

**Step 5: Commit**

```bash
git add provisioner/oauth.py tests/test_oauth.py
git commit -m "feat: add Google OAuth handler with token storage"
```

---

### Task 14: Provisioning engine (orchestrator)

**Files:**
- Create: `provisioner/engine.py`
- Create: `tests/test_engine.py`

**Step 1: Write the failing test**

```python
# tests/test_engine.py
import os
import json
import tempfile
import pytest
from unittest.mock import MagicMock, patch, AsyncMock
from provisioner.engine import ProvisioningEngine


@pytest.fixture
def engine_deps():
    state_file = tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False)
    json.dump({"friends": {}}, state_file)
    state_file.close()

    key_pool_dir = tempfile.mkdtemp()
    with open(os.path.join(key_pool_dir, "openclaw-pool-01"), "w") as f:
        f.write("sk-ant-fake-01")

    bot_pool_dir = tempfile.mkdtemp()
    with open(os.path.join(bot_pool_dir, "bot-01"), "w") as f:
        f.write("fake-bot-token-01")

    templates_dir = tempfile.mkdtemp()
    with open(os.path.join(templates_dir, "openclaw.json"), "w") as f:
        f.write('{"channel": {"token": "{{TELEGRAM_BOT_TOKEN}}"}}')
    with open(os.path.join(templates_dir, "SOUL.md"), "w") as f:
        f.write("You are helpful.")
    with open(os.path.join(templates_dir, "USER.md"), "w") as f:
        f.write("# {{USER_NAME}}")

    secrets_dir = tempfile.mkdtemp()

    return {
        "state_file": state_file.name,
        "key_pool_dir": key_pool_dir,
        "bot_pool_dir": bot_pool_dir,
        "templates_dir": templates_dir,
        "secrets_dir": secrets_dir,
    }


@patch("provisioner.engine.DockerProvisioner")
@patch("provisioner.engine.GitHubProvisioner")
def test_provision_friend(mock_github_cls, mock_docker_cls, engine_deps):
    mock_github = MagicMock()
    mock_github_cls.return_value = mock_github
    mock_github.create_friend_repo.return_value = "openclaw-hub/friend-abc123"

    mock_docker = MagicMock()
    mock_docker_cls.return_value = mock_docker
    mock_docker.spawn.return_value = "openclaw-friend-abc123"

    engine = ProvisioningEngine(
        github_token="fake-token",
        github_org="openclaw-hub",
        docker_image="openclaw-instance:latest",
        **engine_deps,
    )

    result = engine.provision(
        friend_id="friend-abc123",
        name="Alex",
        email="alex@gmail.com",
        telegram_user_id=12345,
        timezone="Europe/Lisbon",
        language="English",
        google_services=["calendar", "gmail"],
    )

    assert result["status"] == "active"
    assert result["github_repo"] == "openclaw-hub/friend-abc123"
    assert result["container"] == "openclaw-friend-abc123"
    mock_github.create_friend_repo.assert_called_once()
    mock_docker.spawn.assert_called_once()


@patch("provisioner.engine.DockerProvisioner")
@patch("provisioner.engine.GitHubProvisioner")
def test_deprovision_friend(mock_github_cls, mock_docker_cls, engine_deps):
    mock_github = MagicMock()
    mock_github_cls.return_value = mock_github
    mock_github.create_friend_repo.return_value = "openclaw-hub/friend-abc123"

    mock_docker = MagicMock()
    mock_docker_cls.return_value = mock_docker
    mock_docker.spawn.return_value = "openclaw-friend-abc123"

    engine = ProvisioningEngine(
        github_token="fake-token",
        github_org="openclaw-hub",
        docker_image="openclaw-instance:latest",
        **engine_deps,
    )

    # First provision
    engine.provision(
        friend_id="friend-abc123",
        name="Alex",
        email="alex@gmail.com",
        telegram_user_id=12345,
        timezone="Europe/Lisbon",
        language="English",
        google_services=["calendar"],
    )

    # Then deprovision
    engine.deprovision("friend-abc123")

    mock_docker.stop_and_remove.assert_called_once_with("friend-abc123")
    mock_github.delete_repo.assert_called_once_with("friend-abc123")
```

**Step 2: Run tests to verify they fail**

```bash
python -m pytest tests/test_engine.py -v
# Expected: FAIL
```

**Step 3: Write the implementation**

```python
# provisioner/engine.py
import os
import shutil

from provisioner.state import StateManager
from provisioner.github_ops import GitHubProvisioner
from provisioner.docker_ops import DockerProvisioner


class ProvisioningEngine:
    """Orchestrates the full provisioning flow for a friend."""

    def __init__(
        self,
        github_token: str,
        github_org: str,
        docker_image: str,
        state_file: str,
        key_pool_dir: str,
        bot_pool_dir: str,
        templates_dir: str,
        secrets_dir: str,
    ):
        self.state = StateManager(
            state_file=state_file,
            key_pool_dir=key_pool_dir,
            bot_pool_dir=bot_pool_dir,
        )
        self.github = GitHubProvisioner(
            token=github_token,
            org=github_org,
            templates_dir=templates_dir,
        )
        self.docker = DockerProvisioner(
            image=docker_image,
            secrets_base_dir=secrets_dir,
        )
        self.github_org = github_org
        self.secrets_dir = secrets_dir

    def provision(
        self,
        friend_id: str,
        name: str,
        email: str,
        telegram_user_id: int,
        timezone: str,
        language: str,
        google_services: list[str],
    ) -> dict:
        """Run the full provisioning sequence. Returns result dict."""

        # 1. Assign API key from pool
        key_name, key_value = self.state.get_available_api_key()

        # 2. Assign bot token from pool
        bot_name, bot_token = self.state.get_available_bot_token()

        # 3. Create GitHub repo with templated configs
        github_repo = self.github.create_friend_repo(
            friend_id=friend_id,
            name=name,
            email=email,
            telegram_bot_token=bot_token,
            timezone=timezone,
            language=language,
            google_services=google_services,
        )

        # 4. Save API key to friend's secrets dir
        friend_secrets = os.path.join(self.secrets_dir, friend_id)
        os.makedirs(friend_secrets, mode=0o700, exist_ok=True)
        key_path = os.path.join(friend_secrets, "anthropic-key")
        with open(key_path, "w") as f:
            f.write(key_value)
        os.chmod(key_path, 0o600)

        # 5. Spawn Docker container
        repo_url = f"https://github.com/{github_repo}.git"
        container_name = self.docker.spawn(
            friend_id=friend_id,
            github_repo_url=repo_url,
            anthropic_key=key_value,
            telegram_bot_token=bot_token,
        )

        # 6. Record in state
        self.state.add_friend(
            friend_id=friend_id,
            name=name,
            email=email,
            telegram_user_id=telegram_user_id,
            telegram_bot_token=bot_token,
            github_repo=github_repo,
            anthropic_key_name=key_name,
            google_services=google_services,
        )
        self.state.update_status(friend_id, "active")

        return {
            "status": "active",
            "github_repo": github_repo,
            "container": container_name,
            "bot_token": bot_token,
        }

    def deprovision(self, friend_id: str):
        """Stop container, archive repo, clean up secrets."""
        self.docker.stop_and_remove(friend_id)
        self.github.delete_repo(friend_id)

        # Clean up secrets
        friend_secrets = os.path.join(self.secrets_dir, friend_id)
        if os.path.exists(friend_secrets):
            shutil.rmtree(friend_secrets)

        self.state.remove_friend(friend_id)

    def get_status_summary(self) -> dict:
        """Get overall system status for /status command."""
        friends = self.state.list_friends()
        containers = self.docker.list_all()

        # Count available keys/bots
        assigned_keys = {f["anthropic_key_name"] for f in friends.values()}
        total_keys = len(os.listdir(self.state.key_pool_dir))
        available_keys = total_keys - len(assigned_keys)

        assigned_bots = {f["telegram_bot_token"] for f in friends.values()}
        total_bots = len(os.listdir(self.state.bot_pool_dir))
        available_bots = total_bots - len(assigned_bots)

        return {
            "friends": {
                fid: {
                    "name": f["name"],
                    "status": f["status"],
                    "container_status": next(
                        (c["status"] for c in containers if c["friend_id"] == fid),
                        "not_found",
                    ),
                }
                for fid, f in friends.items()
            },
            "pool": {
                "api_keys": f"{available_keys}/{total_keys} available",
                "bot_tokens": f"{available_bots}/{total_bots} available",
            },
        }
```

**Step 4: Run tests to verify they pass**

```bash
python -m pytest tests/test_engine.py -v
# Expected: all PASS
```

**Step 5: Commit**

```bash
git add provisioner/engine.py tests/test_engine.py
git commit -m "feat: add provisioning engine orchestrating GitHub, Docker, and state"
```

---

### Task 15: Telegram provisioner bot

**Files:**
- Create: `provisioner/bot.py`
- Create: `tests/test_bot.py`

**Step 1: Write the failing test**

```python
# tests/test_bot.py
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from provisioner.bot import generate_oauth_url, format_status_message


def test_generate_oauth_url():
    url = generate_oauth_url(
        domain="openclaw-hub.xyz",
        friend_id="friend-abc123",
        services=["calendar", "gmail"],
    )
    assert "openclaw-hub.xyz" in url
    assert "friend-abc123" in url
    assert "calendar,gmail" in url


def test_format_status_message():
    status = {
        "friends": {
            "friend-abc": {
                "name": "Alex",
                "status": "active",
                "container_status": "running",
            },
            "friend-xyz": {
                "name": "Bob",
                "status": "active",
                "container_status": "exited",
            },
        },
        "pool": {
            "api_keys": "1/3 available",
            "bot_tokens": "1/3 available",
        },
    }
    msg = format_status_message(status)
    assert "Alex" in msg
    assert "running" in msg
    assert "Bob" in msg
    assert "exited" in msg
    assert "1/3" in msg
```

**Step 2: Run tests to verify they fail**

```bash
python -m pytest tests/test_bot.py -v
# Expected: FAIL
```

**Step 3: Write the implementation**

```python
# provisioner/bot.py
import hashlib
import logging
import os
from urllib.parse import urlencode

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from provisioner.engine import ProvisioningEngine

logger = logging.getLogger(__name__)

# Conversation states
NAME, TIMEZONE, LANGUAGE, SERVICES = range(4)


def generate_friend_id(telegram_user_id: int) -> str:
    """Generate a deterministic friend ID from Telegram user ID."""
    h = hashlib.sha256(str(telegram_user_id).encode()).hexdigest()[:8]
    return f"friend-{h}"


def generate_oauth_url(domain: str, friend_id: str, services: list[str]) -> str:
    """Generate the OAuth start URL for a friend."""
    params = {
        "state": friend_id,
        "services": ",".join(services),
    }
    return f"https://{domain}/oauth/start?{urlencode(params)}"


def format_status_message(status: dict) -> str:
    """Format the status dict into a readable Telegram message."""
    lines = ["*System Status*\n"]

    if status["friends"]:
        lines.append("*Friends:*")
        for fid, info in status["friends"].items():
            icon = "🟢" if info["container_status"] == "running" else "🔴"
            lines.append(f"  {icon} {info['name']}: {info['container_status']}")
    else:
        lines.append("No friends provisioned yet.")

    lines.append(f"\n*Pool:*")
    lines.append(f"  API keys: {status['pool']['api_keys']}")
    lines.append(f"  Bot tokens: {status['pool']['bot_tokens']}")

    return "\n".join(lines)


def create_bot(
    token: str,
    admin_telegram_id: int,
    domain: str,
    engine: ProvisioningEngine,
) -> Application:
    """Create the Telegram provisioner bot."""

    app = Application.builder().token(token).build()

    async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /start — begin onboarding flow."""
        user = update.effective_user
        await update.message.reply_text(
            f"Hi {user.first_name}! I'm going to set up your personal AI assistant.\n\n"
            "First, tell me your name (how you'd like the assistant to call you):"
        )
        return NAME

    async def receive_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
        context.user_data["name"] = update.message.text
        keyboard = [
            [InlineKeyboardButton("Europe/Lisbon", callback_data="tz:Europe/Lisbon")],
            [InlineKeyboardButton("Europe/London", callback_data="tz:Europe/London")],
            [InlineKeyboardButton("Europe/Berlin", callback_data="tz:Europe/Berlin")],
            [InlineKeyboardButton("America/New_York", callback_data="tz:America/New_York")],
        ]
        await update.message.reply_text(
            "What's your timezone?",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return TIMEZONE

    async def receive_timezone(update: Update, context: ContextTypes.DEFAULT_TYPE):
        query = update.callback_query
        await query.answer()
        context.user_data["timezone"] = query.data.removeprefix("tz:")

        keyboard = [
            [InlineKeyboardButton("English", callback_data="lang:English")],
            [InlineKeyboardButton("Portuguese", callback_data="lang:Portuguese")],
            [InlineKeyboardButton("Spanish", callback_data="lang:Spanish")],
        ]
        await query.edit_message_text(
            "What language should your assistant speak?",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return LANGUAGE

    async def receive_language(update: Update, context: ContextTypes.DEFAULT_TYPE):
        query = update.callback_query
        await query.answer()
        context.user_data["language"] = query.data.removeprefix("lang:")

        keyboard = [
            [InlineKeyboardButton("Calendar only", callback_data="svc:calendar")],
            [InlineKeyboardButton("Gmail only", callback_data="svc:gmail")],
            [InlineKeyboardButton("Both", callback_data="svc:calendar,gmail")],
        ]
        await query.edit_message_text(
            "Which Google services do you want to connect?",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return SERVICES

    async def receive_services(update: Update, context: ContextTypes.DEFAULT_TYPE):
        query = update.callback_query
        await query.answer()
        services = query.data.removeprefix("svc:").split(",")
        context.user_data["services"] = services

        user = query.from_user
        friend_id = generate_friend_id(user.id)
        context.user_data["friend_id"] = friend_id
        context.user_data["telegram_user_id"] = user.id

        # Generate OAuth URL
        oauth_url = generate_oauth_url(domain, friend_id, services)

        keyboard = [[InlineKeyboardButton("Connect Google", url=oauth_url)]]
        await query.edit_message_text(
            "Almost there! Tap the button below to connect your Google account.\n\n"
            "You might see a warning saying the app isn't verified — "
            "that's normal. Click 'Advanced' then 'Go to OpenClaw Hub'.",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return ConversationHandler.END

    # Admin commands
    async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.effective_user.id != admin_telegram_id:
            await update.message.reply_text("Not authorized.")
            return
        summary = engine.get_status_summary()
        await update.message.reply_text(
            format_status_message(summary),
            parse_mode="Markdown",
        )

    async def logs(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.effective_user.id != admin_telegram_id:
            await update.message.reply_text("Not authorized.")
            return
        args = context.args
        if not args:
            await update.message.reply_text("Usage: /logs <friend-id>")
            return
        try:
            from provisioner.docker_ops import DockerProvisioner
            docker_prov = engine.docker
            log_text = docker_prov.get_logs(args[0], tail=30)
            await update.message.reply_text(f"```\n{log_text}\n```", parse_mode="Markdown")
        except Exception as e:
            await update.message.reply_text(f"Error: {e}")

    # Conversation handler for onboarding
    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_name)],
            TIMEZONE: [CallbackQueryHandler(receive_timezone, pattern="^tz:")],
            LANGUAGE: [CallbackQueryHandler(receive_language, pattern="^lang:")],
            SERVICES: [CallbackQueryHandler(receive_services, pattern="^svc:")],
        },
        fallbacks=[CommandHandler("start", start)],
    )

    app.add_handler(conv_handler)
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("logs", logs))

    return app
```

**Step 4: Run tests to verify they pass**

```bash
python -m pytest tests/test_bot.py -v
# Expected: all PASS
```

**Step 5: Commit**

```bash
git add provisioner/bot.py tests/test_bot.py
git commit -m "feat: add Telegram provisioner bot with onboarding flow"
```

---

### Task 16: Main entrypoint — wire everything together

**Files:**
- Create: `main.py`

**Step 1: Write the main entrypoint**

```python
# main.py
import asyncio
import logging
import os
import threading

import uvicorn
from dotenv import load_dotenv

from provisioner.bot import create_bot, generate_friend_id
from provisioner.engine import ProvisioningEngine
from provisioner.oauth import create_oauth_app

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def main():
    # Load config from environment
    provisioner_bot_token = os.environ["PROVISIONER_BOT_TOKEN"]
    admin_telegram_id = int(os.environ["ADMIN_TELEGRAM_ID"])
    domain = os.environ["DOMAIN"]
    google_client_id = os.environ["GOOGLE_CLIENT_ID"]
    google_client_secret = os.environ["GOOGLE_CLIENT_SECRET"]
    github_token = os.environ["GITHUB_TOKEN"]
    github_org = os.environ.get("GITHUB_ORG", "openclaw-hub")
    secrets_dir = os.environ.get("SECRETS_DIR", "/opt/openclaw/secrets")
    state_file = os.environ.get("STATE_FILE", "/opt/openclaw/state/state.json")
    key_pool_dir = os.environ.get("KEY_POOL_DIR", "/opt/openclaw/secrets/key-pool")
    bot_pool_dir = os.environ.get("BOT_POOL_DIR", "/opt/openclaw/secrets/bot-pool")
    templates_dir = os.environ.get("TEMPLATES_DIR", "./templates")

    # Initialize state file if it doesn't exist
    if not os.path.exists(state_file):
        os.makedirs(os.path.dirname(state_file), exist_ok=True)
        with open(state_file, "w") as f:
            f.write('{"friends": {}}')

    # Create provisioning engine
    engine = ProvisioningEngine(
        github_token=github_token,
        github_org=github_org,
        docker_image="openclaw-instance:latest",
        state_file=state_file,
        key_pool_dir=key_pool_dir,
        bot_pool_dir=bot_pool_dir,
        templates_dir=templates_dir,
        secrets_dir=secrets_dir,
    )

    # OAuth completion callback — triggered when Google OAuth finishes
    async def on_oauth_complete(friend_id: str, oauth_data: dict):
        """Called when a friend completes Google OAuth."""
        logger.info(f"OAuth complete for {friend_id}")
        # The friend's data was collected by the bot and stored in state
        # by this point. The OAuth handler saved the tokens.
        # Now we need to trigger the rest of provisioning.
        friend = engine.state.get_friend(friend_id)

        result = engine.provision(
            friend_id=friend_id,
            name=friend["name"],
            email=friend["email"],
            telegram_user_id=friend["telegram_user_id"],
            timezone=friend.get("timezone", "UTC"),
            language=friend.get("language", "English"),
            google_services=oauth_data["services"],
        )
        logger.info(f"Provisioning complete for {friend_id}: {result}")

    # Create OAuth app
    oauth_app = create_oauth_app(
        client_id=google_client_id,
        client_secret=google_client_secret,
        redirect_uri=f"https://{domain}/oauth/callback",
        secrets_dir=secrets_dir,
        on_oauth_complete=on_oauth_complete,
    )

    # Create Telegram bot
    bot_app = create_bot(
        token=provisioner_bot_token,
        admin_telegram_id=admin_telegram_id,
        domain=domain,
        engine=engine,
    )

    # Run OAuth server in a thread
    oauth_thread = threading.Thread(
        target=uvicorn.run,
        args=(oauth_app,),
        kwargs={"host": "0.0.0.0", "port": 8080, "log_level": "info"},
        daemon=True,
    )
    oauth_thread.start()
    logger.info("OAuth server started on port 8080")

    # Run Telegram bot (blocking)
    logger.info("Starting Telegram provisioner bot...")
    bot_app.run_polling()


if __name__ == "__main__":
    main()
```

**Step 2: Commit**

```bash
git add main.py
git commit -m "feat: add main entrypoint wiring bot, OAuth, and engine"
```

---

### Task 17: Caddy and Docker Compose configuration

**Files:**
- Create: `docker/Caddyfile`
- Create: `docker/docker-compose.base.yml`

**Step 1: Write the Caddyfile**

```
# Caddyfile for OpenClaw Hub
# Caddy auto-provisions HTTPS via Let's Encrypt

{$DOMAIN} {
    # OAuth callback — proxy to FastAPI
    handle /oauth/* {
        reverse_proxy provisioner:8080
    }

    # Health check
    handle /health {
        reverse_proxy provisioner:8080
    }

    # Everything else — 404
    handle {
        respond "Not found" 404
    }
}

# Dashboard access — Tailscale only
# This block listens on the Tailscale interface
:18789 {
    # Proxy to friend dashboards based on path
    # Dynamic: added by provisioner when containers spawn
    # Example: /friend-abc123/ → openclaw-friend-abc123:18789

    handle {
        respond "OpenClaw Hub Dashboard" 200
    }
}
```

**Step 2: Write docker-compose.base.yml**

```yaml
# docker-compose.base.yml
# Base services: Caddy reverse proxy + Provisioner app

version: "3.8"

services:
  caddy:
    image: caddy:2-alpine
    restart: unless-stopped
    ports:
      - "80:80"
      - "443:443"
      - "18789:18789"
    volumes:
      - ./Caddyfile:/etc/caddy/Caddyfile
      - caddy_data:/data
      - caddy_config:/config
    environment:
      - DOMAIN=${DOMAIN}
    networks:
      - provisioner-net

  provisioner:
    build:
      context: ..
      dockerfile: docker/Dockerfile.provisioner
    restart: unless-stopped
    env_file:
      - ../.env
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock  # Docker-in-Docker for spawning
      - /opt/openclaw:/opt/openclaw
      - ../templates:/app/templates:ro
    networks:
      - provisioner-net
    depends_on:
      - caddy

volumes:
  caddy_data:
  caddy_config:

networks:
  provisioner-net:
    driver: bridge
```

**Step 3: Create the provisioner Dockerfile**

Create: `docker/Dockerfile.provisioner`

```dockerfile
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY provisioner/ ./provisioner/
COPY templates/ ./templates/
COPY main.py .

CMD ["python", "main.py"]
```

**Step 4: Commit**

```bash
git add docker/Caddyfile docker/docker-compose.base.yml docker/Dockerfile.provisioner
git commit -m "feat: add Caddy config and Docker Compose for base services"
```

---

### Task 18: Monitoring — health checks and alerts

**Files:**
- Create: `provisioner/monitor.py`
- Create: `tests/test_monitor.py`

**Step 1: Write the failing test**

```python
# tests/test_monitor.py
import pytest
from unittest.mock import MagicMock
from provisioner.monitor import HealthChecker


def test_check_all_healthy():
    mock_docker = MagicMock()
    mock_docker.list_all.return_value = [
        {"name": "openclaw-friend-abc", "friend_id": "friend-abc", "status": "running"},
        {"name": "openclaw-friend-xyz", "friend_id": "friend-xyz", "status": "running"},
    ]

    checker = HealthChecker(mock_docker)
    unhealthy = checker.check()
    assert unhealthy == []


def test_check_detects_unhealthy():
    mock_docker = MagicMock()
    mock_docker.list_all.return_value = [
        {"name": "openclaw-friend-abc", "friend_id": "friend-abc", "status": "running"},
        {"name": "openclaw-friend-xyz", "friend_id": "friend-xyz", "status": "exited"},
    ]

    checker = HealthChecker(mock_docker)
    unhealthy = checker.check()
    assert len(unhealthy) == 1
    assert unhealthy[0]["friend_id"] == "friend-xyz"
```

**Step 2: Run tests to verify they fail**

```bash
python -m pytest tests/test_monitor.py -v
# Expected: FAIL
```

**Step 3: Write the implementation**

```python
# provisioner/monitor.py
import logging

from provisioner.docker_ops import DockerProvisioner

logger = logging.getLogger(__name__)


class HealthChecker:
    """Checks health of all friend containers."""

    def __init__(self, docker_provisioner: DockerProvisioner):
        self.docker = docker_provisioner

    def check(self) -> list[dict]:
        """Returns list of unhealthy containers."""
        containers = self.docker.list_all()
        return [c for c in containers if c["status"] != "running"]

    def format_alert(self, unhealthy: list[dict]) -> str:
        """Format unhealthy containers into an alert message."""
        if not unhealthy:
            return ""
        lines = ["⚠️ *Container Alert*\n"]
        for c in unhealthy:
            lines.append(f"  🔴 {c['friend_id']}: {c['status']}")
        return "\n".join(lines)
```

**Step 4: Run tests to verify they pass**

```bash
python -m pytest tests/test_monitor.py -v
# Expected: all PASS
```

**Step 5: Commit**

```bash
git add provisioner/monitor.py tests/test_monitor.py
git commit -m "feat: add health checker for container monitoring"
```

---

## Phase 4: Deploy & Test with Friends

---

### Task 19: Deploy to VPS

**Step 1: Push code to GitHub**

```bash
# Create the provisioner repo (your personal GitHub, not the org)
gh repo create openclaw-provisioner --private
git remote add origin git@github.com:YOUR_USERNAME/openclaw-provisioner.git
git push -u origin main
```

**Step 2: Clone on VPS and configure**

```bash
ssh root@<VPS IP>
cd /opt/openclaw/provisioner
git clone git@github.com:YOUR_USERNAME/openclaw-provisioner.git .

# Create .env from example
cp .env.example .env
nano .env  # Fill in all values
```

**Step 3: Build and start**

```bash
cd /opt/openclaw/provisioner

# Build the OpenClaw instance image
docker build -f docker/Dockerfile.openclaw -t openclaw-instance:latest .

# Start base services
cd docker
docker compose -f docker-compose.base.yml up -d

# Check logs
docker compose -f docker-compose.base.yml logs -f
```

**Step 4: Verify**

```bash
# Check Caddy got SSL cert
curl https://yourdomain.com/health
# Expected: {"status": "ok"}

# Check bot is running
# Send /start to your provisioner bot on Telegram
# Should get the welcome message
```

---

### Task 20: Test with yourself first

**Step 1: Go through the full flow**

1. Open Telegram, message your provisioner bot
2. Hit `/start`
3. Enter your name, select timezone, language, services
4. Tap "Connect Google"
5. Complete OAuth flow
6. Wait for the "All set!" message

**Step 2: Verify everything**

```bash
ssh root@<VPS IP>

# Check state
cat /opt/openclaw/state/state.json | jq .

# Check container is running
docker ps | grep openclaw-friend

# Check GitHub repo was created
# Go to github.com/openclaw-hub — should see a new repo

# Check secrets
ls -la /opt/openclaw/secrets/friend-*/

# Try the bot
# Message your assigned friend bot on Telegram
```

**Step 3: Fix any issues**

Debug with:
```bash
docker logs openclaw-friend-<your-id>
docker compose -f docker/docker-compose.base.yml logs provisioner
```

---

### Task 21: Onboard Friend A

**Step 1: Prep**

1. Create a new Telegram bot via BotFather for Friend A (if not already done)
2. Add the bot token to `/opt/openclaw/secrets/bot-pool/`
3. Add Friend A's email as a test user in Google Cloud Console
4. Make sure you have an API key available in the pool

**Step 2: Send the WhatsApp message**

Send your friend something like:
> "Hey! I set up an AI assistant for you — it can manage your calendar and check your email. Click this link to get started: t.me/OpenClawSetupBot"

**Step 3: Walk them through it**

Be available on WhatsApp while they go through the flow. The main friction point will be the Google "unverified app" warning — tell them to click "Advanced" → "Go to OpenClaw Hub".

**Step 4: Verify and monitor**

```bash
# Check it worked
ssh root@<VPS IP>
cat /opt/openclaw/state/state.json | jq .
docker ps | grep openclaw-friend
/status  # in provisioner bot
```

---

### Task 22: Onboard Friend B

Repeat Task 21 for the second friend. By now the flow should be smooth.

---

## Summary

| Phase | Tasks | What you'll learn |
|-------|-------|-------------------|
| 1: Infrastructure | 1-7 | VPS setup, DNS, OAuth, GitHub orgs, API key management |
| 2: Container Image | 8-9 | Docker, OpenClaw internals, gog CLI, config templating |
| 3: Provisioner App | 10-18 | Python, Telegram bots, FastAPI, Docker SDK, TDD |
| 4: Deploy & Test | 19-22 | Deployment, debugging, real-user onboarding |
