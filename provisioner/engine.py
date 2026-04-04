import os
import shutil

from provisioner.state import StateManager
from provisioner.github_ops import GitHubProvisioner
from provisioner.docker_ops import DockerProvisioner

DEFAULT_MINIMAX_PROVIDER_CONFIG = {
    "baseUrl": "https://api.minimax.io/anthropic",
    "apiKey": "${MINIMAX_API_KEY}",
    "api": "anthropic-messages",
    "models": [
        {
            "id": "MiniMax-M2.7",
            "name": "MiniMax M2.7",
            "reasoning": True,
            "input": ["text"],
            "cost": {"input": 0.3, "output": 1.2, "cacheRead": 0.03, "cacheWrite": 0.12},
            "contextWindow": 200000,
            "maxTokens": 8192,
        },
        {
            "id": "MiniMax-M2.7-highspeed",
            "name": "MiniMax M2.7 Highspeed",
            "reasoning": True,
            "input": ["text"],
            "cost": {"input": 0.6, "output": 2.4, "cacheRead": 0.03, "cacheWrite": 0.12},
            "contextWindow": 200000,
            "maxTokens": 8192,
        },
    ],
}


class ProvisioningEngine:
    def __init__(self, github_token: str, github_org: str, docker_image: str,
                 state_file: str, key_pool_dir: str, bot_pool_dir: str,
                 templates_dir: str, secrets_dir: str, model_pool_dir: str = "",
                 default_model_primary_provider: str = "", default_model_fallback_providers: str = ""):
        self.state = StateManager(state_file=state_file, key_pool_dir=key_pool_dir,
                                  bot_pool_dir=bot_pool_dir, model_pool_dir=model_pool_dir)
        self.github = GitHubProvisioner(token=github_token, org=github_org,
                                        templates_dir=templates_dir)
        self.configs_dir = os.path.join(os.path.dirname(secrets_dir), "configs")
        os.makedirs(self.configs_dir, exist_ok=True)
        self.docker = DockerProvisioner(
            image=docker_image,
            secrets_base_dir=secrets_dir,
            configs_base_dir=self.configs_dir,
        )
        self.github_org = github_org
        self.secrets_dir = secrets_dir
        self.default_model_primary_provider = default_model_primary_provider or None
        self.default_model_fallback_providers = [
            provider.strip()
            for provider in default_model_fallback_providers.split(",")
            if provider.strip()
        ]

    def provision(self, friend_id: str, name: str, telegram_user_id: int,
                  timezone: str, language: str, google_services: list[str],
                  email: str = "", model_primary_provider: str = "",
                  model_fallback_providers: list[str] | None = None) -> dict:
        existing_friend = self.state.list_friends().get(friend_id, {})
        effective_primary_provider = (
            model_primary_provider
            or existing_friend.get("model_primary_provider")
            or self.default_model_primary_provider
        )
        effective_fallback_providers = (
            model_fallback_providers
            if model_fallback_providers is not None
            else existing_friend.get("model_fallback_providers")
        )
        if effective_fallback_providers is None:
            effective_fallback_providers = self.default_model_fallback_providers

        bot_name, bot_token = self.state.get_available_bot_token()
        primary_profile_id, primary_profile = self.state.get_available_model_profile(
            preferred_provider=effective_primary_provider,
        )
        fallback_profiles = []
        excluded_profile_ids = {primary_profile_id}
        for provider in effective_fallback_providers:
            try:
                fallback_id, fallback_profile = self.state.get_available_model_profile(
                    preferred_provider=provider,
                    excluded_profile_ids=excluded_profile_ids,
                )
            except RuntimeError:
                continue
            excluded_profile_ids.add(fallback_id)
            fallback_profiles.append((fallback_id, fallback_profile))

        model_config = self._build_model_config(primary_profile, fallback_profiles)
        substitutions = self.github.build_substitutions(
            name=name,
            email=email,
            telegram_bot_token=bot_token,
            timezone=timezone,
            language=language,
            google_services=google_services,
            model_config=model_config,
        )

        friend_secrets = os.path.join(self.secrets_dir, friend_id)
        friend_config = os.path.join(self.configs_dir, friend_id)
        github_repo = None
        container_name = None

        try:
            github_repo = self.github.create_friend_repo(
                friend_id=friend_id, name=name, email=email,
                telegram_bot_token=bot_token, timezone=timezone,
                language=language, google_services=google_services,
                model_config=model_config,
            )
            self.github.render_templates_to_dir(
                output_dir=friend_config,
                substitutions=substitutions,
            )

            os.makedirs(friend_secrets, mode=0o700, exist_ok=True)
            self._write_model_credentials(
                friend_secrets=friend_secrets,
                primary_profile=primary_profile,
                fallback_profiles=[profile for _, profile in fallback_profiles],
            )

            repo_url = f"https://github.com/{github_repo}.git"
            container_name = self.docker.spawn(
                friend_id=friend_id, github_repo_url=repo_url,
                telegram_bot_token=bot_token,
            )

            self.state.add_friend(
                friend_id=friend_id, name=name, email=email,
                telegram_user_id=telegram_user_id, telegram_bot_token=bot_token,
                github_repo=github_repo,
                google_services=google_services, timezone=timezone,
                language=language,
                primary_model_profile_id=primary_profile_id,
                primary_model_ref=primary_profile["model_ref"],
                fallback_model_profile_ids=[profile_id for profile_id, _ in fallback_profiles],
                fallback_model_refs=[profile["model_ref"] for _, profile in fallback_profiles],
                model_primary_provider=effective_primary_provider or "",
                model_fallback_providers=effective_fallback_providers,
            )
            self.state.update_status(friend_id, "active")

            return {"status": "active", "github_repo": github_repo,
                    "container": container_name, "bot_token": bot_token}
        except Exception:
            if container_name:
                try:
                    self.docker.stop_and_remove(friend_id)
                except Exception:
                    pass
            if github_repo:
                try:
                    self.github.delete_repo(friend_id)
                except Exception:
                    pass
            if os.path.exists(friend_secrets):
                shutil.rmtree(friend_secrets, ignore_errors=True)
            if os.path.exists(friend_config):
                shutil.rmtree(friend_config, ignore_errors=True)
            raise

    def deprovision(self, friend_id: str):
        self.docker.stop_and_remove(friend_id)
        self.github.delete_repo(friend_id)
        friend_secrets = os.path.join(self.secrets_dir, friend_id)
        if os.path.exists(friend_secrets):
            shutil.rmtree(friend_secrets)
        friend_config = os.path.join(self.configs_dir, friend_id)
        if os.path.exists(friend_config):
            shutil.rmtree(friend_config)
        self.state.remove_friend(friend_id)

    def reprovision_friend(self, friend_id: str) -> dict:
        friend = self.state.get_friend(friend_id)
        if not friend.get("github_repo") or not friend.get("telegram_bot_token"):
            raise RuntimeError("Friend is not fully provisioned yet")

        effective_primary_provider = (
            friend.get("model_primary_provider") or self.default_model_primary_provider
        )
        effective_fallback_providers = friend.get("model_fallback_providers")
        if effective_fallback_providers is None:
            effective_fallback_providers = self.default_model_fallback_providers

        primary_profile_id, primary_profile = self.state.get_available_model_profile(
            preferred_provider=effective_primary_provider,
            exclude_friend_id=friend_id,
        )
        fallback_profiles = []
        excluded_profile_ids = {primary_profile_id}
        for provider in effective_fallback_providers:
            try:
                fallback_id, fallback_profile = self.state.get_available_model_profile(
                    preferred_provider=provider,
                    excluded_profile_ids=excluded_profile_ids,
                    exclude_friend_id=friend_id,
                )
            except RuntimeError:
                continue
            excluded_profile_ids.add(fallback_id)
            fallback_profiles.append((fallback_id, fallback_profile))

        model_config = self._build_model_config(primary_profile, fallback_profiles)
        substitutions = self.github.build_substitutions(
            name=friend["name"],
            email=friend.get("email", ""),
            telegram_bot_token=friend["telegram_bot_token"],
            timezone=friend.get("timezone", "UTC"),
            language=friend.get("language", "English"),
            google_services=friend.get("google_services", []),
            model_config=model_config,
        )

        friend_secrets = os.path.join(self.secrets_dir, friend_id)
        friend_config = os.path.join(self.configs_dir, friend_id)
        os.makedirs(friend_secrets, mode=0o700, exist_ok=True)

        self.github.update_friend_repo(
            friend_id=friend_id,
            name=friend["name"],
            email=friend.get("email", ""),
            telegram_bot_token=friend["telegram_bot_token"],
            timezone=friend.get("timezone", "UTC"),
            language=friend.get("language", "English"),
            google_services=friend.get("google_services", []),
            model_config=model_config,
        )
        self.github.render_templates_to_dir(
            output_dir=friend_config,
            substitutions=substitutions,
        )
        self._clear_model_credentials(friend_secrets)
        self._write_model_credentials(
            friend_secrets=friend_secrets,
            primary_profile=primary_profile,
            fallback_profiles=[profile for _, profile in fallback_profiles],
        )

        container_status = self.docker.get_status(friend_id)
        if container_status["status"] != "not_found":
            self.docker.stop_and_remove(friend_id)
        container_name = self.docker.spawn(
            friend_id=friend_id,
            github_repo_url=f"https://github.com/{friend['github_repo']}.git",
            telegram_bot_token=friend["telegram_bot_token"],
        )
        self.state.add_friend(
            friend_id=friend_id,
            name=friend["name"],
            email=friend.get("email", ""),
            telegram_user_id=friend["telegram_user_id"],
            telegram_bot_token=friend["telegram_bot_token"],
            github_repo=friend["github_repo"],
            google_services=friend.get("google_services", []),
            timezone=friend.get("timezone", "UTC"),
            language=friend.get("language", "English"),
            primary_model_profile_id=primary_profile_id,
            primary_model_ref=primary_profile["model_ref"],
            fallback_model_profile_ids=[profile_id for profile_id, _ in fallback_profiles],
            fallback_model_refs=[profile["model_ref"] for _, profile in fallback_profiles],
            model_primary_provider=friend.get("model_primary_provider", ""),
            model_fallback_providers=effective_fallback_providers,
        )
        self.state.update_status(friend_id, "active")
        return {
            "status": "active",
            "container": container_name,
            "primary_model_ref": primary_profile["model_ref"],
            "fallback_model_refs": [profile["model_ref"] for _, profile in fallback_profiles],
        }

    def get_status_summary(self) -> dict:
        friends = self.state.list_friends()
        containers = self.docker.list_all()
        assigned_bots = {
            f["telegram_bot_token"] for f in friends.values() if f.get("telegram_bot_token")
        }
        total_bots = len(os.listdir(self.state.bot_pool_dir))
        available_bots = total_bots - len(assigned_bots)
        total_profiles = len(list(self.state._iter_model_profiles()))
        assigned_profiles = len(self.state._assigned_model_profile_ids())
        available_profiles = total_profiles - assigned_profiles

        return {
            "friends": {
                fid: {"name": f["name"], "status": f["status"],
                      "container_status": next(
                          (c["status"] for c in containers if c["friend_id"] == fid), "not_found"),
                      "dashboard_port": next(
                          (c.get("dashboard_port") for c in containers if c["friend_id"] == fid), None),
                      "primary_model_ref": f.get("primary_model_ref"),
                      "fallback_model_refs": f.get("fallback_model_refs", []),
                      "model_primary_provider": f.get("model_primary_provider", ""),
                      "model_fallback_providers": f.get("model_fallback_providers", [])}
                for fid, f in friends.items()
            },
            "pool": {
                "model_profiles": f"{available_profiles}/{total_profiles} available",
                "bot_tokens": f"{available_bots}/{total_bots} available",
            },
        }

    def get_friend_details(self, friend_id: str) -> dict:
        friend = self.state.get_friend(friend_id)
        container_status = self.docker.get_status(friend_id)
        return {
            "friend_id": friend_id,
            "name": friend["name"],
            "status": friend["status"],
            "timezone": friend.get("timezone", "UTC"),
            "language": friend.get("language", "English"),
            "google_services": friend.get("google_services", []),
            "github_repo": friend.get("github_repo"),
            "container_status": container_status["status"],
            "dashboard_port": container_status.get("dashboard_port"),
            "telegram_user_id": friend.get("telegram_user_id"),
            "primary_model_ref": friend.get("primary_model_ref"),
            "fallback_model_refs": friend.get("fallback_model_refs", []),
            "model_primary_provider": friend.get("model_primary_provider", ""),
            "model_fallback_providers": friend.get("model_fallback_providers", []),
        }

    def get_model_provider_summary(self) -> dict:
        profiles = self.state.list_model_profiles()
        assigned_profile_ids = self.state._assigned_model_profile_ids()
        summary = {}
        for profile_id, profile in profiles:
            provider = profile["provider"]
            provider_summary = summary.setdefault(provider, {"total": 0, "available": 0})
            provider_summary["total"] += 1
            if profile_id not in assigned_profile_ids:
                provider_summary["available"] += 1
        return summary

    def set_friend_model_preferences(
        self,
        friend_id: str,
        primary_provider: str,
        fallback_providers: list[str] | None = None,
    ) -> dict:
        friend = self.state.get_friend(friend_id)
        self.state.set_friend_model_preferences(
            friend_id=friend_id,
            primary_provider=primary_provider,
            fallback_providers=fallback_providers,
        )
        return {
            "friend_id": friend_id,
            "status": friend.get("status"),
            "primary_provider": primary_provider,
            "fallback_providers": fallback_providers or [],
            "applies_immediately": friend.get("status") != "active",
        }

    def clear_friend_model_preferences(self, friend_id: str) -> dict:
        friend = self.state.get_friend(friend_id)
        self.state.clear_friend_model_preferences(friend_id)
        return {
            "friend_id": friend_id,
            "status": friend.get("status"),
            "applies_immediately": friend.get("status") != "active",
        }

    def _build_model_config(self, primary_profile: dict, fallback_profiles: list[tuple[str, dict]]) -> dict:
        selected_profiles = [primary_profile, *(profile for _, profile in fallback_profiles)]
        providers = {}
        allowlist = {}

        for index, profile in enumerate(selected_profiles):
            provider_name = profile["provider"]
            provider_config = profile.get("provider_config") or self._default_provider_config(profile)
            if provider_config:
                providers[provider_name] = provider_config
            alias = "primary" if index == 0 else f"fallback-{index}"
            allowlist[profile["model_ref"]] = {"alias": alias}

        return {
            "primary_model_ref": primary_profile["model_ref"],
            "fallback_model_refs": [profile["model_ref"] for _, profile in fallback_profiles],
            "providers": providers,
            "allowlist": allowlist,
        }

    def _default_provider_config(self, profile: dict) -> dict | None:
        if profile["provider"] == "minimax":
            return DEFAULT_MINIMAX_PROVIDER_CONFIG
        return None

    def _write_model_credentials(self, friend_secrets: str, primary_profile: dict,
                                 fallback_profiles: list[dict]):
        profiles = [primary_profile, *fallback_profiles]
        for profile in profiles:
            env_var = profile["secret_env_var"]
            credential_path = os.path.join(friend_secrets, f"env-{env_var}")
            with open(credential_path, "w") as f:
                f.write(profile["credential_value"])
            os.chmod(credential_path, 0o600)

    def _clear_model_credentials(self, friend_secrets: str):
        if not os.path.isdir(friend_secrets):
            return
        for filename in os.listdir(friend_secrets):
            if filename.startswith("env-") or filename == "anthropic-key":
                os.remove(os.path.join(friend_secrets, filename))
