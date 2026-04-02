import logging

from provisioner.docker_ops import DockerProvisioner

logger = logging.getLogger(__name__)


class HealthChecker:
    def __init__(self, docker_provisioner: DockerProvisioner):
        self.docker = docker_provisioner

    def check(self) -> list[dict]:
        containers = self.docker.list_all()
        return [c for c in containers if c["status"] != "running"]

    def format_alert(self, unhealthy: list[dict]) -> str:
        if not unhealthy:
            return ""
        lines = ["⚠️ *Container Alert*\n"]
        for c in unhealthy:
            lines.append(f"  🔴 {c['friend_id']}: {c['status']}")
        return "\n".join(lines)
