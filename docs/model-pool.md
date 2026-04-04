# Model Pool

The provisioner can assign model credentials in two ways:

1. `MODEL_POOL_DIR` with provider-aware JSON profiles
2. legacy `KEY_POOL_DIR` with raw Anthropic API key files

Use `MODEL_POOL_DIR` for any new deployment. It lets you:

- mix providers across users
- assign a preferred primary provider
- assign fallback providers for the same user
- keep one credential bucket per friend

## Directory layout

```text
/opt/openclaw/secrets/model-pool/
├── anthropic-primary.json
├── minimax-fallback.json
└── minimax-primary.json
```

Each file is one assignable credential profile.

## Minimal profile format

```json
{
  "provider": "anthropic",
  "credential_value": "sk-ant-...",
  "model_ref": "anthropic/claude-sonnet-4-5-20250929"
}
```

```json
{
  "provider": "minimax",
  "credential_value": "minimax-...",
  "model_ref": "minimax/MiniMax-M2.7"
}
```

Supported fields:

- `provider`: provider id such as `anthropic` or `minimax`
- `credential_value`: secret value written into the friend secret directory
- `model_ref`: OpenClaw model reference used in the rendered config
- `secret_env_var`: optional env var name override, for example `MINIMAX_API_KEY`
- `alias`: optional human label for the profile
- `provider_config`: optional full OpenClaw provider config override

If `secret_env_var` is omitted, the provisioner uses provider defaults:

- `anthropic` -> `ANTHROPIC_API_KEY`
- `minimax` -> `MINIMAX_API_KEY`

## Provisioning policy

The controller policy is set with:

```env
MODEL_PRIMARY_PROVIDER=anthropic
MODEL_FALLBACK_PROVIDERS=minimax
```

That means:

- the first free Anthropic profile becomes the user's primary model
- the first free MiniMax profile becomes the same user's fallback model

If no `MODEL_POOL_DIR` entries exist, the controller falls back to the legacy Anthropic-only `KEY_POOL_DIR`.

## Per-user overrides

The controller also stores optional per-friend provider preferences in state:

- `model_primary_provider`
- `model_fallback_providers`

If those fields exist for a pending friend, they override the deployment-wide defaults during provisioning.

That means the backend can support:

- user A on Anthropic only
- user B on MiniMax only
- user C on Anthropic primary with MiniMax fallback

The current Telegram onboarding flow does not expose provider choice yet, so these overrides are mainly for admin-controlled or future UI-driven onboarding.

## Same-user multi-provider behavior

Today, the same user can have:

- one primary provider
- zero or more fallback providers

This works best when each provider has its own credential env var. For example:

- primary: Anthropic
- fallback: MiniMax

The provisioner renders both model refs into `openclaw.json` and mounts both credentials into the friend container as secret files like:

```text
/opt/openclaw/secrets/<friend-id>/env-ANTHROPIC_API_KEY
/opt/openclaw/secrets/<friend-id>/env-MINIMAX_API_KEY
```

## Migration guidance

If you already have a working Anthropic-only deployment, you can migrate gradually:

1. keep `KEY_POOL_DIR` as-is
2. create `/opt/openclaw/secrets/model-pool/`
3. add one or two JSON profiles
4. set `MODEL_PRIMARY_PROVIDER` and `MODEL_FALLBACK_PROVIDERS`
5. onboard only new friends through the mixed-provider policy

Existing friends do not need to be reprovisioned immediately.
