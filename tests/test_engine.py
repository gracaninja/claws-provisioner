import os
import json
import tempfile
import pytest
from unittest.mock import MagicMock, patch
from provisioner.engine import ProvisioningEngine


@pytest.fixture
def engine_deps():
    state_file = tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False)
    json.dump({"friends": {}}, state_file)
    state_file.close()

    key_pool_dir = tempfile.mkdtemp()
    with open(os.path.join(key_pool_dir, "openclaw-pool-01"), "w") as f:
        f.write("sk-ant-fake-01")
    model_pool_dir = tempfile.mkdtemp()

    bot_pool_dir = tempfile.mkdtemp()
    with open(os.path.join(bot_pool_dir, "bot-01"), "w") as f:
        f.write("fake-bot-token-01")

    templates_dir = tempfile.mkdtemp()
    with open(os.path.join(templates_dir, "openclaw.json"), "w") as f:
        f.write('{"channel": {"token": "{{TELEGRAM_BOT_TOKEN}}"}}')
    with open(os.path.join(templates_dir, "SOUL.md"), "w") as f:
        f.write("You are helpful.")
    with open(os.path.join(templates_dir, "USER.md"), "w") as f:
        f.write("# {{USER_NAME}}")

    secrets_dir = tempfile.mkdtemp()

    return {
        "state_file": state_file.name,
        "key_pool_dir": key_pool_dir,
        "model_pool_dir": model_pool_dir,
        "bot_pool_dir": bot_pool_dir,
        "templates_dir": templates_dir,
        "secrets_dir": secrets_dir,
    }


@patch("provisioner.engine.DockerProvisioner")
@patch("provisioner.engine.GitHubProvisioner")
def test_provision_friend(mock_github_cls, mock_docker_cls, engine_deps):
    mock_github = MagicMock()
    mock_github_cls.return_value = mock_github
    mock_github.create_friend_repo.return_value = "openclaw-hub/friend-abc123"

    mock_docker = MagicMock()
    mock_docker_cls.return_value = mock_docker
    mock_docker.spawn.return_value = "openclaw-friend-abc123"

    engine = ProvisioningEngine(
        github_token="fake-token",
        github_org="openclaw-hub",
        docker_image="openclaw-instance:latest",
        **engine_deps,
    )

    result = engine.provision(
        friend_id="friend-abc123",
        name="Alex",
        telegram_user_id=12345,
        timezone="Europe/Lisbon",
        language="English",
        google_services=["calendar", "gmail"],
        email="alex@gmail.com",
    )

    assert result["status"] == "active"
    assert result["github_repo"] == "openclaw-hub/friend-abc123"
    assert result["container"] == "openclaw-friend-abc123"
    mock_github.create_friend_repo.assert_called_once()
    mock_docker.spawn.assert_called_once()


@patch("provisioner.engine.DockerProvisioner")
@patch("provisioner.engine.GitHubProvisioner")
def test_deprovision_friend(mock_github_cls, mock_docker_cls, engine_deps):
    mock_github = MagicMock()
    mock_github_cls.return_value = mock_github
    mock_github.create_friend_repo.return_value = "openclaw-hub/friend-abc123"

    mock_docker = MagicMock()
    mock_docker_cls.return_value = mock_docker
    mock_docker.spawn.return_value = "openclaw-friend-abc123"

    engine = ProvisioningEngine(
        github_token="fake-token",
        github_org="openclaw-hub",
        docker_image="openclaw-instance:latest",
        **engine_deps,
    )

    engine.provision(
        friend_id="friend-abc123",
        name="Alex",
        telegram_user_id=12345,
        timezone="Europe/Lisbon",
        language="English",
        google_services=["calendar"],
        email="alex@gmail.com",
    )

    engine.deprovision("friend-abc123")

    mock_docker.stop_and_remove.assert_called_once_with("friend-abc123")
    mock_github.delete_repo.assert_called_once_with("friend-abc123")


@patch("provisioner.engine.DockerProvisioner")
@patch("provisioner.engine.GitHubProvisioner")
def test_provision_overwrites_pending_friend(mock_github_cls, mock_docker_cls, engine_deps):
    mock_github = MagicMock()
    mock_github_cls.return_value = mock_github
    mock_github.create_friend_repo.return_value = "openclaw-hub/friend-abc123"

    mock_docker = MagicMock()
    mock_docker_cls.return_value = mock_docker
    mock_docker.spawn.return_value = "openclaw-friend-abc123"

    engine = ProvisioningEngine(
        github_token="fake-token",
        github_org="openclaw-hub",
        docker_image="openclaw-instance:latest",
        **engine_deps,
    )
    engine.state.create_pending_friend(
        friend_id="friend-abc123",
        name="Alex",
        telegram_user_id=12345,
        timezone="Europe/Lisbon",
        language="English",
        google_services=["calendar"],
    )

    engine.provision(
        friend_id="friend-abc123",
        name="Alex",
        telegram_user_id=12345,
        timezone="Europe/Lisbon",
        language="English",
        google_services=["calendar"],
    )

    friend = engine.state.get_friend("friend-abc123")
    assert friend["status"] == "active"
    assert friend["timezone"] == "Europe/Lisbon"
    assert friend["language"] == "English"
    mock_github.render_templates_to_dir.assert_called_once()


@patch("provisioner.engine.DockerProvisioner")
@patch("provisioner.engine.GitHubProvisioner")
def test_get_friend_details(mock_github_cls, mock_docker_cls, engine_deps):
    mock_github = MagicMock()
    mock_github_cls.return_value = mock_github

    mock_docker = MagicMock()
    mock_docker_cls.return_value = mock_docker
    mock_docker.get_status.return_value = {
        "running": True,
        "status": "running",
        "started_at": "2026-03-15T10:00:00Z",
        "dashboard_port": "49152",
    }

    engine = ProvisioningEngine(
        github_token="fake-token",
        github_org="openclaw-hub",
        docker_image="openclaw-instance:latest",
        **engine_deps,
    )
    engine.state.add_friend(
        friend_id="friend-abc123",
        name="Alex",
        email="alex@gmail.com",
        telegram_user_id=12345,
        telegram_bot_token="bot-token-01",
        github_repo="openclaw-hub/friend-abc123",
        google_services=["calendar", "gmail"],
        timezone="Europe/Lisbon",
        language="English",
        primary_model_profile_id="openclaw-pool-01",
        primary_model_ref="anthropic/claude-sonnet-4-5-20250929",
        fallback_model_profile_ids=["minimax-default"],
        fallback_model_refs=["minimax/MiniMax-M2.7"],
        model_primary_provider="anthropic",
        model_fallback_providers=["minimax"],
    )
    engine.state.update_status("friend-abc123", "active")

    details = engine.get_friend_details("friend-abc123")
    assert details["github_repo"] == "openclaw-hub/friend-abc123"
    assert details["dashboard_port"] == "49152"
    assert details["google_services"] == ["calendar", "gmail"]
    assert details["primary_model_ref"] == "anthropic/claude-sonnet-4-5-20250929"
    assert details["model_primary_provider"] == "anthropic"


@patch("provisioner.engine.DockerProvisioner")
@patch("provisioner.engine.GitHubProvisioner")
def test_provision_rolls_back_on_spawn_failure(mock_github_cls, mock_docker_cls, engine_deps):
    mock_github = MagicMock()
    mock_github_cls.return_value = mock_github
    mock_github.create_friend_repo.return_value = "openclaw-hub/friend-abc123"

    mock_docker = MagicMock()
    mock_docker_cls.return_value = mock_docker
    mock_docker.spawn.side_effect = RuntimeError("docker failed")

    engine = ProvisioningEngine(
        github_token="fake-token",
        github_org="openclaw-hub",
        docker_image="openclaw-instance:latest",
        **engine_deps,
    )

    with pytest.raises(RuntimeError, match="docker failed"):
        engine.provision(
            friend_id="friend-abc123",
            name="Alex",
            telegram_user_id=12345,
            timezone="Europe/Lisbon",
            language="English",
            google_services=["calendar"],
            email="alex@gmail.com",
        )

    assert engine.state.list_friends() == {}
    mock_github.delete_repo.assert_called_once_with("friend-abc123")


@patch("provisioner.engine.DockerProvisioner")
@patch("provisioner.engine.GitHubProvisioner")
def test_provision_assigns_primary_and_fallback_model_profiles(mock_github_cls, mock_docker_cls, engine_deps):
    mock_github = MagicMock()
    mock_github_cls.return_value = mock_github
    mock_github.create_friend_repo.return_value = "openclaw-hub/friend-abc123"

    mock_docker = MagicMock()
    mock_docker_cls.return_value = mock_docker
    mock_docker.spawn.return_value = "openclaw-friend-abc123"

    with open(os.path.join(engine_deps["model_pool_dir"], "anthropic-primary.json"), "w") as f:
        json.dump({
            "provider": "anthropic",
            "credential_value": "sk-ant-fake-01",
            "model_ref": "anthropic/claude-sonnet-4-5-20250929",
        }, f)
    with open(os.path.join(engine_deps["model_pool_dir"], "minimax-fallback.json"), "w") as f:
        json.dump({
            "provider": "minimax",
            "credential_value": "minimax-key-01",
            "model_ref": "minimax/MiniMax-M2.7",
        }, f)

    engine = ProvisioningEngine(
        github_token="fake-token",
        github_org="openclaw-hub",
        docker_image="openclaw-instance:latest",
        default_model_primary_provider="anthropic",
        default_model_fallback_providers="minimax",
        **engine_deps,
    )

    result = engine.provision(
        friend_id="friend-abc123",
        name="Alex",
        telegram_user_id=12345,
        timezone="Europe/Lisbon",
        language="English",
        google_services=["calendar"],
        email="alex@gmail.com",
    )

    friend = engine.state.get_friend("friend-abc123")
    assert result["status"] == "active"
    assert friend["primary_model_profile_id"] == "anthropic-primary"
    assert friend["primary_model_ref"] == "anthropic/claude-sonnet-4-5-20250929"
    assert friend["fallback_model_profile_ids"] == ["minimax-fallback"]
    assert friend["fallback_model_refs"] == ["minimax/MiniMax-M2.7"]
    assert os.path.exists(os.path.join(engine_deps["secrets_dir"], "friend-abc123", "env-ANTHROPIC_API_KEY"))
    assert os.path.exists(os.path.join(engine_deps["secrets_dir"], "friend-abc123", "env-MINIMAX_API_KEY"))


@patch("provisioner.engine.DockerProvisioner")
@patch("provisioner.engine.GitHubProvisioner")
def test_provision_uses_pending_friend_model_preferences(mock_github_cls, mock_docker_cls, engine_deps):
    mock_github = MagicMock()
    mock_github_cls.return_value = mock_github
    mock_github.create_friend_repo.return_value = "openclaw-hub/friend-abc123"

    mock_docker = MagicMock()
    mock_docker_cls.return_value = mock_docker
    mock_docker.spawn.return_value = "openclaw-friend-abc123"

    with open(os.path.join(engine_deps["model_pool_dir"], "anthropic-primary.json"), "w") as f:
        json.dump({
            "provider": "anthropic",
            "credential_value": "sk-ant-fake-01",
            "model_ref": "anthropic/claude-sonnet-4-5-20250929",
        }, f)
    with open(os.path.join(engine_deps["model_pool_dir"], "minimax-primary.json"), "w") as f:
        json.dump({
            "provider": "minimax",
            "credential_value": "minimax-key-01",
            "model_ref": "minimax/MiniMax-M2.7",
        }, f)

    engine = ProvisioningEngine(
        github_token="fake-token",
        github_org="openclaw-hub",
        docker_image="openclaw-instance:latest",
        default_model_primary_provider="anthropic",
        **engine_deps,
    )
    engine.state.create_pending_friend(
        friend_id="friend-abc123",
        name="Alex",
        telegram_user_id=12345,
        timezone="Europe/Lisbon",
        language="English",
        google_services=["calendar"],
        model_primary_provider="minimax",
    )

    engine.provision(
        friend_id="friend-abc123",
        name="Alex",
        telegram_user_id=12345,
        timezone="Europe/Lisbon",
        language="English",
        google_services=["calendar"],
        email="alex@gmail.com",
    )

    friend = engine.state.get_friend("friend-abc123")
    assert friend["model_primary_provider"] == "minimax"
    assert friend["primary_model_profile_id"] == "minimax-primary"
    assert friend["primary_model_ref"] == "minimax/MiniMax-M2.7"


@patch("provisioner.engine.DockerProvisioner")
@patch("provisioner.engine.GitHubProvisioner")
def test_reprovision_friend_applies_model_override(mock_github_cls, mock_docker_cls, engine_deps):
    mock_github = MagicMock()
    mock_github_cls.return_value = mock_github

    mock_docker = MagicMock()
    mock_docker_cls.return_value = mock_docker
    mock_docker.get_status.return_value = {"status": "running", "dashboard_port": "49152"}
    mock_docker.spawn.return_value = "openclaw-friend-abc123"

    with open(os.path.join(engine_deps["model_pool_dir"], "anthropic-primary.json"), "w") as f:
        json.dump({
            "provider": "anthropic",
            "credential_value": "sk-ant-fake-01",
            "model_ref": "anthropic/claude-sonnet-4-5-20250929",
        }, f)
    with open(os.path.join(engine_deps["model_pool_dir"], "minimax-primary.json"), "w") as f:
        json.dump({
            "provider": "minimax",
            "credential_value": "minimax-key-01",
            "model_ref": "minimax/MiniMax-M2.7",
        }, f)

    engine = ProvisioningEngine(
        github_token="fake-token",
        github_org="openclaw-hub",
        docker_image="openclaw-instance:latest",
        default_model_primary_provider="anthropic",
        **engine_deps,
    )
    friend_secrets = os.path.join(engine_deps["secrets_dir"], "friend-abc123")
    os.makedirs(friend_secrets, exist_ok=True)
    with open(os.path.join(friend_secrets, "env-OLD_PROVIDER"), "w") as f:
        f.write("old-secret")

    engine.state.add_friend(
        friend_id="friend-abc123",
        name="Alex",
        email="alex@gmail.com",
        telegram_user_id=12345,
        telegram_bot_token="bot-token-01",
        github_repo="openclaw-hub/friend-abc123",
        google_services=["calendar"],
        timezone="Europe/Lisbon",
        language="English",
        primary_model_profile_id="anthropic-primary",
        primary_model_ref="anthropic/claude-sonnet-4-5-20250929",
        model_primary_provider="minimax",
    )
    engine.state.update_status("friend-abc123", "active")

    result = engine.reprovision_friend("friend-abc123")

    friend = engine.state.get_friend("friend-abc123")
    assert result["status"] == "active"
    assert friend["primary_model_profile_id"] == "minimax-primary"
    assert friend["primary_model_ref"] == "minimax/MiniMax-M2.7"
    assert not os.path.exists(os.path.join(friend_secrets, "env-OLD_PROVIDER"))
    assert os.path.exists(os.path.join(friend_secrets, "env-MINIMAX_API_KEY"))
    mock_github.update_friend_repo.assert_called_once()
    mock_docker.stop_and_remove.assert_called_once_with("friend-abc123")
    mock_docker.spawn.assert_called_once()
