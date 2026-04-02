import os
import tempfile
import pytest
from unittest.mock import MagicMock, patch
from provisioner.github_ops import GitHubProvisioner


@pytest.fixture
def templates_dir():
    d = tempfile.mkdtemp()
    with open(os.path.join(d, "openclaw.json"), "w") as f:
        f.write('{"channel": {"token": "{{TELEGRAM_BOT_TOKEN}}"}}')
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
