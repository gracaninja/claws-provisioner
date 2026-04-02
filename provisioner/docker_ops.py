import os
import docker


class DockerProvisioner:
    def __init__(self, image: str, secrets_base_dir: str, google_credentials_path: str | None = None,
                 configs_base_dir: str | None = None):
        self.client = docker.from_env()
        self.image = image
        self.secrets_base_dir = secrets_base_dir
        self.configs_base_dir = (
            configs_base_dir
            if configs_base_dir is not None
            else os.path.join(os.path.dirname(secrets_base_dir), "configs")
        )
        self.google_credentials_path = (
            google_credentials_path
            if google_credentials_path is not None
            else os.path.join(secrets_base_dir, "google-credentials.json")
        )

    def spawn(self, friend_id: str, github_repo_url: str, anthropic_key: str,
              telegram_bot_token: str) -> str:
        container_name = f"openclaw-{friend_id}"
        secrets_dir = os.path.join(self.secrets_base_dir, friend_id)
        config_dir = os.path.join(self.configs_base_dir, friend_id)
        volumes = {secrets_dir: {"bind": "/secrets", "mode": "ro"}}

        if self.google_credentials_path and os.path.exists(self.google_credentials_path):
            volumes[self.google_credentials_path] = {
                "bind": "/secrets/google-credentials.json",
                "mode": "ro",
            }
        if os.path.exists(config_dir):
            volumes[config_dir] = {"bind": "/config-repo", "mode": "ro"}

        network_name = f"net-{friend_id}"
        network = self.client.networks.create(network_name, driver="bridge")

        try:
            container = self.client.containers.run(
                self.image, name=container_name, detach=True,
                restart_policy={"Name": "unless-stopped"},
                environment={
                    "GITHUB_REPO_URL": github_repo_url,
                    "ANTHROPIC_API_KEY": anthropic_key,
                    "TELEGRAM_BOT_TOKEN": telegram_bot_token,
                    "CONFIG_REPO_DIR": "/config-repo",
                },
                volumes=volumes,
                network=network_name,
                ports={"18789/tcp": ("127.0.0.1", None)},
            )
            return container.name
        except Exception:
            try:
                network.remove()
            except Exception:
                pass
            raise

    def stop_and_remove(self, friend_id: str):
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
        container_name = f"openclaw-{friend_id}"
        try:
            container = self.client.containers.get(container_name)
            return {
                "running": container.status == "running",
                "status": container.status,
                "started_at": container.attrs["State"]["StartedAt"],
                "dashboard_port": self._extract_dashboard_port(container),
            }
        except docker.errors.NotFound:
            return {
                "running": False,
                "status": "not_found",
                "started_at": None,
                "dashboard_port": None,
            }

    def get_logs(self, friend_id: str, tail: int = 50) -> str:
        container_name = f"openclaw-{friend_id}"
        container = self.client.containers.get(container_name)
        return container.logs(tail=tail).decode("utf-8")

    def list_all(self) -> list[dict]:
        containers = self.client.containers.list(all=True, filters={"name": "openclaw-"})
        return [
            {
                "name": c.name,
                "friend_id": c.name.removeprefix("openclaw-"),
                "status": c.status,
                "dashboard_port": self._extract_dashboard_port(c),
            }
            for c in containers
        ]

    def _extract_dashboard_port(self, container) -> str | None:
        ports = container.attrs.get("NetworkSettings", {}).get("Ports", {})
        bindings = ports.get("18789/tcp") or []
        if not bindings:
            return None
        return bindings[0].get("HostPort")
