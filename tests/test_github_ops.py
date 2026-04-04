import os
import json
import tempfile
import pytest
from unittest.mock import MagicMock, patch
from github.GithubException import GithubException
from provisioner.github_ops import GitHubProvisioner


@pytest.fixture
def templates_dir():
    d = tempfile.mkdtemp()
    with open(os.path.join(d, "openclaw.json"), "w") as f:
        f.write(
            '{'
            '"channel": {"token": "{{TELEGRAM_BOT_TOKEN}}"},'
            '"agents": {"defaults": {"models": {{MODEL_ALLOWLIST_JSON}}, "model": {"primary": "{{PRIMARY_MODEL_REF}}", "fallbacks": {{FALLBACK_MODELS_JSON}}}}},'
            '"models": {"providers": {{MODEL_PROVIDERS_JSON}}}'
            '}'
        )
    with open(os.path.join(d, "SOUL.md"), "w") as f:
        f.write("You are a helpful assistant.")
    with open(os.path.join(d, "USER.md"), "w") as f:
        f.write("# About {{USER_NAME}}\n- Email: {{USER_EMAIL}}")
    os.makedirs(os.path.join(d, "skills", "morning-briefing"), exist_ok=True)
    with open(os.path.join(d, "skills", "morning-briefing", "SKILL.md"), "w") as f:
        f.write("---\nname: morning-briefing\n---\nBriefing skill")
    return d


@patch("provisioner.github_ops.Github")
def test_create_repo(mock_github_cls, templates_dir):
    mock_github = MagicMock()
    mock_github_cls.return_value = mock_github
    mock_org = MagicMock()
    mock_github.get_organization.return_value = mock_org
    mock_repo = MagicMock()
    mock_repo.full_name = "openclaw-hub/friend-abc123"
    mock_org.create_repo.return_value = mock_repo

    provisioner = GitHubProvisioner(token="fake-token", org="openclaw-hub", templates_dir=templates_dir)
    repo_name = provisioner.create_friend_repo(
        friend_id="friend-abc123", name="Alex", email="alex@gmail.com",
        telegram_bot_token="bot-token-01", timezone="Europe/Lisbon",
        language="English", google_services=["calendar", "gmail"],
    )

    mock_org.create_repo.assert_called_once()
    assert repo_name == "openclaw-hub/friend-abc123"


@patch("provisioner.github_ops.Github")
def test_template_substitution(mock_github_cls, templates_dir):
    mock_github = MagicMock()
    mock_github_cls.return_value = mock_github
    mock_org = MagicMock()
    mock_github.get_organization.return_value = mock_org
    mock_repo = MagicMock()
    mock_repo.full_name = "openclaw-hub/friend-abc123"
    mock_org.create_repo.return_value = mock_repo

    provisioner = GitHubProvisioner(token="fake-token", org="openclaw-hub", templates_dir=templates_dir)
    provisioner.create_friend_repo(
        friend_id="friend-abc123", name="Alex", email="alex@gmail.com",
        telegram_bot_token="bot-token-01", timezone="Europe/Lisbon",
        language="English", google_services=["calendar", "gmail"],
    )

    calls = mock_repo.create_file.call_args_list
    filenames = [call.kwargs.get("path") or call[0][0] for call in calls]
    assert "openclaw.json" in filenames
    assert "SOUL.md" in filenames
    assert "USER.md" in filenames

    user_md_call = [c for c in calls if (c.kwargs.get("path") or c[0][0]) == "USER.md"][0]
    content = user_md_call.kwargs.get("content") or user_md_call[0][1]
    assert "Alex" in content
    assert "alex@gmail.com" in content


@patch("provisioner.github_ops.Github")
def test_render_templates_to_dir(mock_github_cls, templates_dir):
    provisioner = GitHubProvisioner(token="fake-token", org="openclaw-hub", templates_dir=templates_dir)
    output_dir = tempfile.mkdtemp()
    substitutions = provisioner.build_substitutions(
        name="Alex",
        email="alex@gmail.com",
        telegram_bot_token="bot-token-01",
        timezone="Europe/Lisbon",
        language="English",
        google_services=["calendar", "gmail"],
    )

    provisioner.render_templates_to_dir(output_dir, substitutions)

    with open(os.path.join(output_dir, "USER.md"), "r") as f:
        user_md = f.read()
    with open(os.path.join(output_dir, "openclaw.json"), "r") as f:
        openclaw_json = f.read()

    assert "Alex" in user_md
    assert "alex@gmail.com" in user_md
    assert "bot-token-01" in openclaw_json


def test_build_substitutions_supports_multi_provider_models(templates_dir):
    provisioner = GitHubProvisioner(token="fake-token", org="openclaw-hub", templates_dir=templates_dir)
    substitutions = provisioner.build_substitutions(
        name="Alex",
        email="alex@gmail.com",
        telegram_bot_token="bot-token-01",
        timezone="Europe/Lisbon",
        language="English",
        google_services=["calendar", "gmail"],
        model_config={
            "primary_model_ref": "anthropic/claude-sonnet-4-5-20250929",
            "fallback_model_refs": ["minimax/MiniMax-M2.7"],
            "providers": {
                "minimax": {
                    "baseUrl": "https://api.minimax.io/anthropic",
                    "apiKey": "${MINIMAX_API_KEY}",
                    "api": "anthropic-messages",
                    "models": [{"id": "MiniMax-M2.7"}],
                }
            },
            "allowlist": {
                "anthropic/claude-sonnet-4-5-20250929": {"alias": "primary"},
                "minimax/MiniMax-M2.7": {"alias": "fallback-1"},
            },
        },
    )

    assert substitutions["{{PRIMARY_MODEL_REF}}"] == "anthropic/claude-sonnet-4-5-20250929"
    assert json.loads(substitutions["{{FALLBACK_MODELS_JSON}}"]) == ["minimax/MiniMax-M2.7"]
    assert json.loads(substitutions["{{MODEL_PROVIDERS_JSON}}"])["minimax"]["apiKey"] == "${MINIMAX_API_KEY}"


def test_render_templates_to_dir_renders_model_placeholders(templates_dir):
    provisioner = GitHubProvisioner(token="fake-token", org="openclaw-hub", templates_dir=templates_dir)
    output_dir = tempfile.mkdtemp()
    substitutions = provisioner.build_substitutions(
        name="Alex",
        email="alex@gmail.com",
        telegram_bot_token="bot-token-01",
        timezone="Europe/Lisbon",
        language="English",
        google_services=["calendar", "gmail"],
        model_config={
            "primary_model_ref": "anthropic/claude-sonnet-4-5-20250929",
            "fallback_model_refs": ["minimax/MiniMax-M2.7"],
            "providers": {
                "minimax": {
                    "baseUrl": "https://api.minimax.io/anthropic",
                    "apiKey": "${MINIMAX_API_KEY}",
                    "api": "anthropic-messages",
                    "models": [{"id": "MiniMax-M2.7"}],
                }
            },
            "allowlist": {
                "anthropic/claude-sonnet-4-5-20250929": {"alias": "primary"},
                "minimax/MiniMax-M2.7": {"alias": "fallback-1"},
            },
        },
    )

    provisioner.render_templates_to_dir(output_dir, substitutions)

    with open(os.path.join(output_dir, "openclaw.json"), "r") as f:
        rendered = json.load(f)

    assert rendered["agents"]["defaults"]["model"]["primary"] == "anthropic/claude-sonnet-4-5-20250929"
    assert rendered["agents"]["defaults"]["model"]["fallbacks"] == ["minimax/MiniMax-M2.7"]
    assert rendered["models"]["providers"]["minimax"]["apiKey"] == "${MINIMAX_API_KEY}"


@patch("provisioner.github_ops.Github")
def test_update_friend_repo_syncs_existing_files(mock_github_cls, templates_dir):
    mock_github = MagicMock()
    mock_github_cls.return_value = mock_github
    mock_org = MagicMock()
    mock_github.get_organization.return_value = mock_org
    mock_repo = MagicMock()
    mock_org.get_repo.return_value = mock_repo
    mock_existing = MagicMock()
    mock_existing.sha = "sha-123"
    mock_repo.get_contents.return_value = mock_existing

    provisioner = GitHubProvisioner(token="fake-token", org="openclaw-hub", templates_dir=templates_dir)
    provisioner.update_friend_repo(
        friend_id="friend-abc123",
        name="Alex",
        email="alex@gmail.com",
        telegram_bot_token="bot-token-01",
        timezone="Europe/Lisbon",
        language="English",
        google_services=["calendar"],
    )

    assert mock_repo.update_file.call_count >= 1


@patch("provisioner.github_ops.Github")
def test_update_friend_repo_creates_missing_files(mock_github_cls, templates_dir):
    mock_github = MagicMock()
    mock_github_cls.return_value = mock_github
    mock_org = MagicMock()
    mock_github.get_organization.return_value = mock_org
    mock_repo = MagicMock()
    mock_org.get_repo.return_value = mock_repo
    mock_repo.get_contents.side_effect = GithubException(status=404, data={}, headers={})

    provisioner = GitHubProvisioner(token="fake-token", org="openclaw-hub", templates_dir=templates_dir)
    provisioner.update_friend_repo(
        friend_id="friend-abc123",
        name="Alex",
        email="alex@gmail.com",
        telegram_bot_token="bot-token-01",
        timezone="Europe/Lisbon",
        language="English",
        google_services=["calendar"],
    )

    assert mock_repo.create_file.call_count >= 1
