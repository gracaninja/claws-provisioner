import os
import shutil

from provisioner.state import StateManager
from provisioner.github_ops import GitHubProvisioner
from provisioner.docker_ops import DockerProvisioner


class ProvisioningEngine:
    def __init__(self, github_token: str, github_org: str, docker_image: str,
                 state_file: str, key_pool_dir: str, bot_pool_dir: str,
                 templates_dir: str, secrets_dir: str):
        self.state = StateManager(state_file=state_file, key_pool_dir=key_pool_dir,
                                  bot_pool_dir=bot_pool_dir)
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

    def provision(self, friend_id: str, name: str, telegram_user_id: int,
                  timezone: str, language: str, google_services: list[str],
                  email: str = "") -> dict:
        key_name, key_value = self.state.get_available_api_key()
        bot_name, bot_token = self.state.get_available_bot_token()
        substitutions = self.github.build_substitutions(
            name=name,
            email=email,
            telegram_bot_token=bot_token,
            timezone=timezone,
            language=language,
            google_services=google_services,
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
            )
            self.github.render_templates_to_dir(
                output_dir=friend_config,
                substitutions=substitutions,
            )

            os.makedirs(friend_secrets, mode=0o700, exist_ok=True)
            key_path = os.path.join(friend_secrets, "anthropic-key")
            with open(key_path, "w") as f:
                f.write(key_value)
            os.chmod(key_path, 0o600)

            repo_url = f"https://github.com/{github_repo}.git"
            container_name = self.docker.spawn(
                friend_id=friend_id, github_repo_url=repo_url,
                anthropic_key=key_value, telegram_bot_token=bot_token,
            )

            self.state.add_friend(
                friend_id=friend_id, name=name, email=email,
                telegram_user_id=telegram_user_id, telegram_bot_token=bot_token,
                github_repo=github_repo, anthropic_key_name=key_name,
                google_services=google_services, timezone=timezone,
                language=language,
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

    def get_status_summary(self) -> dict:
        friends = self.state.list_friends()
        containers = self.docker.list_all()
        assigned_keys = {
            f["anthropic_key_name"] for f in friends.values() if f.get("anthropic_key_name")
        }
        total_keys = len(os.listdir(self.state.key_pool_dir))
        available_keys = total_keys - len(assigned_keys)
        assigned_bots = {
            f["telegram_bot_token"] for f in friends.values() if f.get("telegram_bot_token")
        }
        total_bots = len(os.listdir(self.state.bot_pool_dir))
        available_bots = total_bots - len(assigned_bots)

        return {
            "friends": {
                fid: {"name": f["name"], "status": f["status"],
                      "container_status": next(
                          (c["status"] for c in containers if c["friend_id"] == fid), "not_found"),
                      "dashboard_port": next(
                          (c.get("dashboard_port") for c in containers if c["friend_id"] == fid), None)}
                for fid, f in friends.items()
            },
            "pool": {
                "api_keys": f"{available_keys}/{total_keys} available",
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
        }
