# TODO — OpenClaw Provisioner

## Infrastructure setup (do these in order)

- [ ] **Buy domain** — cheap `.xyz` or `.click` from Cloudflare Registrar (~€2/year)
- [ ] **Create Hetzner VPS** — CX22, Ubuntu 24.04, add SSH key, name it `openclaw-hub`
- [ ] **Point DNS to VPS** — A record: `@` → VPS IP, TTL 300
- [ ] **SSH into VPS and bootstrap** — copy `scripts/setup-vps.sh` (needs to be created from plan Task 3), run it
- [ ] **Set up Tailscale on VPS** — `tailscale up`, then `ufw allow in on tailscale0 to any port 18789`
- [ ] **Create Google Cloud project** — "OpenClaw Hub", enable Gmail API + Calendar API
- [ ] **Configure OAuth consent screen** — External, add friends' emails as test users
- [ ] **Create OAuth credentials** — Web app, redirect URI: `https://yourdomain.com/oauth/callback`
- [ ] **Upload Google credentials to VPS** — `scp credentials.json root@<IP>:/opt/openclaw/secrets/google-credentials.json`
- [ ] **Create GitHub org** — `openclaw-hub` (free plan)
- [ ] **Create fine-grained PAT** — scoped to org, Contents read/write
- [ ] **Save GitHub token on VPS** — `/opt/openclaw/secrets/github-token`
- [ ] **Create provisioner Telegram bot** — via @BotFather, save token to `/opt/openclaw/secrets/provisioner-bot-token`
- [ ] **Create 2 friend Telegram bots** — save tokens to `/opt/openclaw/secrets/bot-pool/bot-01`, `bot-02`
- [ ] **Create 2 Anthropic API keys** — `openclaw-pool-01`, `openclaw-pool-02`, save to `/opt/openclaw/secrets/key-pool/`

## Code tasks still needed

- [ ] **Create `scripts/setup-vps.sh`** — VPS bootstrap script (Docker, Caddy, Tailscale, directory structure, UFW) — see plan Task 3
- [ ] **Copy Google credentials into containers** — the shared `google-credentials.json` needs to be mounted into each friend container (currently only per-friend tokens are mounted)
- [ ] **Wire OAuth completion to bot notification** — after provisioning completes, the bot should message the friend with their personal bot link
- [ ] **Add periodic health check loop** — `monitor.py` has the checker but nothing runs it on a schedule yet
- [ ] **Add container restart on unhealthy** — auto-restart or alert when a container exits

## Deployment

- [ ] **Build OpenClaw container image on VPS** — `docker build -f docker/Dockerfile.openclaw -t openclaw-instance:latest .`
- [ ] **Configure `.env` on VPS** — fill in all values from `.env.example`
- [ ] **Start base services** — `cd docker && docker compose -f docker-compose.base.yml up -d`
- [ ] **Verify HTTPS works** — `curl https://yourdomain.com/health`
- [ ] **Test full flow with yourself** — go through onboarding as a friend

## Friend onboarding

- [ ] **Onboard Friend A** — send WhatsApp message, walk through Google "unverified" warning
- [ ] **Onboard Friend B** — repeat, should be smoother

## Future work

- [ ] BYOK (bring your own Anthropic key)
- [ ] Per-friend subdomains
- [ ] Google app verification (if scaling beyond close friends)
- [ ] Multi-VPS support
- [ ] Dashboard proxying per friend (Caddy path-based routing to container dashboards)
