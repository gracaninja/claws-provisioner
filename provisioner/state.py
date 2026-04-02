import json
import os
from datetime import datetime, timezone


class StateManager:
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

    def _timestamp(self) -> str:
        return datetime.now(timezone.utc).isoformat()

    def list_friends(self) -> dict:
        return self._state["friends"]

    def get_friend(self, friend_id: str) -> dict:
        return self._state["friends"][friend_id]

    def create_pending_friend(
        self,
        friend_id: str,
        name: str,
        telegram_user_id: int,
        timezone: str,
        language: str,
        google_services: list[str],
        email: str = "",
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
            "status": "awaiting_oauth",
            "created_at": existing.get("created_at", self._timestamp()),
        }
        self._save()

    def add_friend(self, friend_id: str, name: str, email: str, telegram_user_id: int,
                   telegram_bot_token: str, github_repo: str, anthropic_key_name: str,
                   google_services: list[str], timezone: str = "UTC",
                   language: str = "English"):
        existing = self._state["friends"].get(friend_id, {})
        self._state["friends"][friend_id] = {
            **existing,
            "name": name,
            "email": email,
            "telegram_user_id": telegram_user_id,
            "telegram_bot_token": telegram_bot_token,
            "github_repo": github_repo,
            "anthropic_key_name": anthropic_key_name,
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

    def remove_friend(self, friend_id: str):
        del self._state["friends"][friend_id]
        self._save()

    def get_available_api_key(self) -> tuple[str, str]:
        assigned_keys = {
            f["anthropic_key_name"]
            for f in self._state["friends"].values()
            if f.get("anthropic_key_name")
        }
        for filename in sorted(os.listdir(self.key_pool_dir)):
            if filename not in assigned_keys:
                path = os.path.join(self.key_pool_dir, filename)
                with open(path, "r") as f:
                    return filename, f.read().strip()
        raise RuntimeError("No available API keys in pool")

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
