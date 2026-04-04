#!/usr/bin/env bash
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  echo "Run this script as root." >&2
  exit 1
fi

export DEBIAN_FRONTEND=noninteractive

echo "==> Updating apt packages"
apt-get update
apt-get upgrade -y

echo "==> Installing base packages"
apt-get install -y \
  apt-transport-https \
  ca-certificates \
  curl \
  debian-archive-keyring \
  debian-keyring \
  fail2ban \
  git \
  gnupg \
  jq \
  python3 \
  python3-pip \
  python3-venv \
  ufw

echo "==> Installing Docker"
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
chmod a+r /etc/apt/keyrings/docker.gpg
echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "${VERSION_CODENAME}") stable" \
  > /etc/apt/sources.list.d/docker.list
apt-get update
apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
systemctl enable --now docker

echo "==> Installing Caddy"
curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/gpg.key | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt > /etc/apt/sources.list.d/caddy-stable.list
apt-get update
apt-get install -y caddy
systemctl enable --now caddy

echo "==> Installing Tailscale"
curl -fsSL https://tailscale.com/install.sh | sh

echo "==> Installing Node.js 22"
curl -fsSL https://deb.nodesource.com/setup_22.x | bash -
apt-get install -y nodejs

echo "==> Creating application directories"
mkdir -p /opt/openclaw/secrets/bot-pool
mkdir -p /opt/openclaw/secrets/key-pool
mkdir -p /opt/openclaw/secrets/model-pool
mkdir -p /opt/openclaw/configs
mkdir -p /opt/openclaw/state
mkdir -p /opt/openclaw/provisioner

chmod 0700 /opt/openclaw/secrets
chmod 0700 /opt/openclaw/secrets/bot-pool
chmod 0700 /opt/openclaw/secrets/key-pool
chmod 0700 /opt/openclaw/secrets/model-pool

echo "==> Configuring firewall"
ufw default deny incoming
ufw default allow outgoing
ufw allow OpenSSH
ufw allow 443/tcp
ufw --force enable

echo "==> Enabling fail2ban"
systemctl enable --now fail2ban

cat <<'EOF'

Bootstrap complete.

Next steps:
1. Run `tailscale up`
2. Allow dashboard traffic over Tailscale:
   ufw allow in on tailscale0 to any port 18789
3. Clone this repo into /opt/openclaw/provisioner
4. Copy secrets into /opt/openclaw/secrets/
5. Create the .env file and start the provisioner services
EOF
