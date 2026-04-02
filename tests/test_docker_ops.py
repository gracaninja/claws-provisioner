from unittest.mock import MagicMock, patch
import os
import tempfile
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

    provisioner = DockerProvisioner(image="openclaw-instance:latest", secrets_base_dir="/opt/openclaw/secrets")
    container_name = provisioner.spawn(
        friend_id="friend-abc123", github_repo_url="https://github.com/openclaw-hub/friend-abc123.git",
        anthropic_key="sk-ant-fake", telegram_bot_token="fake-bot-token",
    )

    assert container_name == "openclaw-friend-abc123"
    mock_client.containers.run.assert_called_once()
    call_kwargs = mock_client.containers.run.call_args[1]
    volumes = call_kwargs["volumes"]
    secrets_mount = volumes["/opt/openclaw/secrets/friend-abc123"]
    assert secrets_mount["mode"] == "ro"
    assert call_kwargs["ports"] == {"18789/tcp": ("127.0.0.1", None)}


@patch("provisioner.docker_ops.docker.from_env")
def test_stop_and_remove(mock_docker_from_env):
    mock_client = MagicMock()
    mock_docker_from_env.return_value = mock_client
    mock_container = MagicMock()
    mock_client.containers.get.return_value = mock_container

    provisioner = DockerProvisioner(image="openclaw-instance:latest", secrets_base_dir="/opt/openclaw/secrets")
    provisioner.stop_and_remove("friend-abc123")

    mock_container.stop.assert_called_once()
    mock_container.remove.assert_called_once()


@patch("provisioner.docker_ops.docker.from_env")
def test_get_container_status(mock_docker_from_env):
    mock_client = MagicMock()
    mock_docker_from_env.return_value = mock_client
    mock_container = MagicMock()
    mock_container.status = "running"
    mock_container.attrs = {
        "State": {"StartedAt": "2026-03-15T10:00:00Z"},
        "NetworkSettings": {"Ports": {"18789/tcp": [{"HostIp": "127.0.0.1", "HostPort": "49152"}]}},
    }
    mock_client.containers.get.return_value = mock_container

    provisioner = DockerProvisioner(image="openclaw-instance:latest", secrets_base_dir="/opt/openclaw/secrets")
    status = provisioner.get_status("friend-abc123")

    assert status["running"] is True
    assert "started_at" in status
    assert status["dashboard_port"] == "49152"


@patch("provisioner.docker_ops.docker.from_env")
def test_spawn_mounts_google_credentials_when_present(mock_docker_from_env):
    mock_client = MagicMock()
    mock_docker_from_env.return_value = mock_client
    mock_container = MagicMock()
    mock_container.name = "openclaw-friend-abc123"
    mock_client.containers.run.return_value = mock_container

    secrets_base_dir = tempfile.mkdtemp()
    os.makedirs(os.path.join(secrets_base_dir, "friend-abc123"), exist_ok=True)
    with open(os.path.join(secrets_base_dir, "google-credentials.json"), "w") as f:
        f.write("{}")

    provisioner = DockerProvisioner(
        image="openclaw-instance:latest",
        secrets_base_dir=secrets_base_dir,
    )
    provisioner.spawn(
        friend_id="friend-abc123",
        github_repo_url="https://github.com/openclaw-hub/friend-abc123.git",
        anthropic_key="sk-ant-fake",
        telegram_bot_token="fake-bot-token",
    )

    volumes = mock_client.containers.run.call_args[1]["volumes"]
    assert os.path.join(secrets_base_dir, "google-credentials.json") in volumes


@patch("provisioner.docker_ops.docker.from_env")
def test_spawn_mounts_rendered_config_when_present(mock_docker_from_env):
    mock_client = MagicMock()
    mock_docker_from_env.return_value = mock_client
    mock_container = MagicMock()
    mock_container.name = "openclaw-friend-abc123"
    mock_client.containers.run.return_value = mock_container

    root_dir = tempfile.mkdtemp()
    secrets_base_dir = os.path.join(root_dir, "secrets")
    configs_base_dir = os.path.join(root_dir, "configs")
    os.makedirs(os.path.join(secrets_base_dir, "friend-abc123"), exist_ok=True)
    os.makedirs(os.path.join(configs_base_dir, "friend-abc123"), exist_ok=True)
    with open(os.path.join(configs_base_dir, "friend-abc123", "openclaw.json"), "w") as f:
        f.write("{}")

    provisioner = DockerProvisioner(
        image="openclaw-instance:latest",
        secrets_base_dir=secrets_base_dir,
        configs_base_dir=configs_base_dir,
    )
    provisioner.spawn(
        friend_id="friend-abc123",
        github_repo_url="https://github.com/openclaw-hub/friend-abc123.git",
        anthropic_key="sk-ant-fake",
        telegram_bot_token="fake-bot-token",
    )

    call_kwargs = mock_client.containers.run.call_args[1]
    assert os.path.join(configs_base_dir, "friend-abc123") in call_kwargs["volumes"]
    assert call_kwargs["environment"]["CONFIG_REPO_DIR"] == "/config-repo"


@patch("provisioner.docker_ops.docker.from_env")
def test_spawn_removes_network_if_container_start_fails(mock_docker_from_env):
    mock_client = MagicMock()
    mock_docker_from_env.return_value = mock_client
    mock_network = MagicMock()
    mock_client.networks.create.return_value = mock_network
    mock_client.containers.run.side_effect = RuntimeError("boom")

    provisioner = DockerProvisioner(image="openclaw-instance:latest", secrets_base_dir="/opt/openclaw/secrets")

    with pytest.raises(RuntimeError, match="boom"):
        provisioner.spawn(
            friend_id="friend-abc123",
            github_repo_url="https://github.com/openclaw-hub/friend-abc123.git",
            anthropic_key="sk-ant-fake",
            telegram_bot_token="fake-bot-token",
        )

    mock_network.remove.assert_called_once()
