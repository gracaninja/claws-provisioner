import json
import os
from datetime import datetime, timezone

DEFAULT_ANTHROPIC_MODEL = "anthropic/claude-sonnet-4-5-20250929"
DEFAULT_MINIMAX_MODEL = "minimax/MiniMax-M2.7"


class StateManager:
    def __init__(self, state_file: str, key_pool_dir: str = "", bot_pool_dir: str = "",
                 model_pool_dir: str = ""):
        self.state_file = state_file
        self.key_pool_dir = key_pool_dir
        self.bot_pool_dir = bot_pool_dir
        self.model_pool_dir = model_pool_dir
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

    def _timestamp(self) -> str:
        return datetime.now(timezone.utc).isoformat()

    def list_friends(self) -> dict:
        return self._state["friends"]

    def get_friend(self, friend_id: str) -> dict:
        return self._state["friends"][friend_id]

    def list_model_profiles(self) -> list[tuple[str, dict]]:
        return list(self._iter_model_profiles())

    def create_pending_friend(
        self,
        friend_id: str,
        name: str,
        telegram_user_id: int,
        timezone: str,
        language: str,
        google_services: list[str],
        email: str = "",
        model_primary_provider: str = "",
        model_fallback_providers: list[str] | None = None,
    ):
        existing = self._state["friends"].get(friend_id, {})
        self._state["friends"][friend_id] = {
            **existing,
            "name": name,
            "email": email or existing.get("email", ""),
            "telegram_user_id": telegram_user_id,
            "timezone": timezone,
            "language": language,
            "google_services": google_services,
            "model_primary_provider": model_primary_provider or existing.get("model_primary_provider", ""),
            "model_fallback_providers": (
                model_fallback_providers
                if model_fallback_providers is not None
                else existing.get("model_fallback_providers")
            ),
            "status": "awaiting_oauth",
            "created_at": existing.get("created_at", self._timestamp()),
        }
        self._save()

    def add_friend(self, friend_id: str, name: str, email: str, telegram_user_id: int,
                   telegram_bot_token: str, github_repo: str,
                   google_services: list[str], timezone: str = "UTC",
                   language: str = "English", primary_model_profile_id: str = "",
                   primary_model_ref: str = "", fallback_model_profile_ids: list[str] | None = None,
                   fallback_model_refs: list[str] | None = None,
                   model_primary_provider: str = "", model_fallback_providers: list[str] | None = None):
        existing = self._state["friends"].get(friend_id, {})
        self._state["friends"][friend_id] = {
            **existing,
            "name": name,
            "email": email,
            "telegram_user_id": telegram_user_id,
            "telegram_bot_token": telegram_bot_token,
            "github_repo": github_repo,
            "primary_model_profile_id": primary_model_profile_id,
            "primary_model_ref": primary_model_ref,
            "fallback_model_profile_ids": fallback_model_profile_ids or [],
            "fallback_model_refs": fallback_model_refs or [],
            "model_primary_provider": model_primary_provider or existing.get("model_primary_provider", ""),
            "model_fallback_providers": (
                model_fallback_providers
                if model_fallback_providers is not None
                else existing.get("model_fallback_providers")
            ),
            "google_services": google_services,
            "timezone": timezone,
            "language": language,
            "status": "provisioning",
            "created_at": existing.get("created_at", self._timestamp()),
        }
        self._save()

    def update_status(self, friend_id: str, status: str):
        self._state["friends"][friend_id]["status"] = status
        self._save()

    def set_friend_model_preferences(
        self,
        friend_id: str,
        primary_provider: str,
        fallback_providers: list[str] | None = None,
    ):
        friend = self._state["friends"][friend_id]
        friend["model_primary_provider"] = primary_provider
        friend["model_fallback_providers"] = fallback_providers or []
        self._save()

    def clear_friend_model_preferences(self, friend_id: str):
        friend = self._state["friends"][friend_id]
        friend["model_primary_provider"] = ""
        friend["model_fallback_providers"] = []
        self._save()

    def remove_friend(self, friend_id: str):
        del self._state["friends"][friend_id]
        self._save()

    def get_available_model_profile(
        self,
        preferred_provider: str | None = None,
        excluded_profile_ids: set[str] | None = None,
        exclude_friend_id: str | None = None,
    ) -> tuple[str, dict]:
        excluded_profile_ids = excluded_profile_ids or set()
        assigned_profile_ids = self._assigned_model_profile_ids(exclude_friend_id=exclude_friend_id)
        for profile_id, profile in self._iter_model_profiles():
            if profile_id in excluded_profile_ids or profile_id in assigned_profile_ids:
                continue
            if preferred_provider and profile["provider"] != preferred_provider:
                continue
            return profile_id, profile
        if preferred_provider:
            raise RuntimeError(f"No available model profiles for provider '{preferred_provider}'")
        raise RuntimeError("No available model profiles in pool")

    def get_available_bot_token(self) -> tuple[str, str]:
        assigned_bots = {
            f["telegram_bot_token"]
            for f in self._state["friends"].values()
            if f.get("telegram_bot_token")
        }
        for filename in sorted(os.listdir(self.bot_pool_dir)):
            path = os.path.join(self.bot_pool_dir, filename)
            with open(path, "r") as f:
                token = f.read().strip()
            if token not in assigned_bots:
                return filename, token
        raise RuntimeError("No available bot tokens in pool")

    def _assigned_model_profile_ids(self, exclude_friend_id: str | None = None) -> set[str]:
        assigned = set()
        for current_friend_id, friend in self._state["friends"].items():
            if exclude_friend_id and current_friend_id == exclude_friend_id:
                continue
            primary_id = friend.get("primary_model_profile_id")
            if primary_id:
                assigned.add(primary_id)
            assigned.update(friend.get("fallback_model_profile_ids", []))
            legacy_id = friend.get("anthropic_key_name")
            if legacy_id:
                assigned.add(legacy_id)
        return assigned

    def _iter_model_profiles(self):
        found_model_pool_entry = False
        if self.model_pool_dir and os.path.isdir(self.model_pool_dir):
            for filename in sorted(os.listdir(self.model_pool_dir)):
                path = os.path.join(self.model_pool_dir, filename)
                if not os.path.isfile(path):
                    continue
                found_model_pool_entry = True
                with open(path, "r") as f:
                    profile = json.load(f)
                yield self._profile_id_from_filename(filename), self._normalize_model_profile(
                    self._profile_id_from_filename(filename), profile
                )
            if found_model_pool_entry:
                return

        if self.key_pool_dir and os.path.isdir(self.key_pool_dir):
            for filename in sorted(os.listdir(self.key_pool_dir)):
                path = os.path.join(self.key_pool_dir, filename)
                if not os.path.isfile(path):
                    continue
                with open(path, "r") as f:
                    api_key = f.read().strip()
                yield filename, {
                    "provider": "anthropic",
                    "secret_env_var": "ANTHROPIC_API_KEY",
                    "credential_value": api_key,
                    "model_ref": DEFAULT_ANTHROPIC_MODEL,
                    "alias": "Anthropic Claude",
                }

    def _normalize_model_profile(self, profile_id: str, profile: dict) -> dict:
        provider = profile["provider"]
        secret_env_var = profile.get("secret_env_var")
        if not secret_env_var:
            secret_env_var = {
                "anthropic": "ANTHROPIC_API_KEY",
                "minimax": "MINIMAX_API_KEY",
            }.get(provider, f"{provider.upper()}_API_KEY")
        model_ref = profile.get("model_ref")
        if not model_ref:
            model_ref = {
                "anthropic": DEFAULT_ANTHROPIC_MODEL,
                "minimax": DEFAULT_MINIMAX_MODEL,
            }.get(provider, "")
        return {
            "provider": provider,
            "secret_env_var": secret_env_var,
            "credential_value": profile.get("credential_value") or profile.get("api_key", ""),
            "model_ref": model_ref,
            "alias": profile.get("alias") or profile_id,
            "provider_config": profile.get("provider_config"),
        }

    def _profile_id_from_filename(self, filename: str) -> str:
        return os.path.splitext(filename)[0]
