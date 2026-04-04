import json
import os
import tempfile
import pytest
from provisioner.state import StateManager


@pytest.fixture
def state_file():
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump({"friends": {}}, f)
        path = f.name
    yield path
    os.unlink(path)


@pytest.fixture
def state_manager(state_file):
    return StateManager(state_file)


def test_empty_state_has_no_friends(state_manager):
    assert state_manager.list_friends() == {}


def test_add_friend(state_manager):
    state_manager.add_friend(
        friend_id="friend-abc123",
        name="Alex",
        email="alex@gmail.com",
        telegram_user_id=12345,
        telegram_bot_token="bot-token-01",
        github_repo="openclaw-hub/friend-abc123",
        google_services=["calendar", "gmail"],
        primary_model_profile_id="openclaw-pool-01",
        primary_model_ref="anthropic/claude-sonnet-4-5-20250929",
    )
    friends = state_manager.list_friends()
    assert "friend-abc123" in friends
    assert friends["friend-abc123"]["name"] == "Alex"
    assert friends["friend-abc123"]["status"] == "provisioning"


def test_create_pending_friend(state_manager):
    state_manager.create_pending_friend(
        friend_id="friend-pending",
        name="Alex",
        telegram_user_id=12345,
        timezone="Europe/Lisbon",
        language="English",
        google_services=["calendar"],
    )
    friend = state_manager.get_friend("friend-pending")
    assert friend["status"] == "awaiting_oauth"
    assert friend["timezone"] == "Europe/Lisbon"
    assert friend["language"] == "English"


def test_update_friend_status(state_manager):
    state_manager.add_friend(
        friend_id="friend-abc123",
        name="Alex",
        email="alex@gmail.com",
        telegram_user_id=12345,
        telegram_bot_token="bot-token-01",
        github_repo="openclaw-hub/friend-abc123",
        google_services=["calendar"],
        primary_model_profile_id="openclaw-pool-01",
        primary_model_ref="anthropic/claude-sonnet-4-5-20250929",
    )
    state_manager.update_status("friend-abc123", "active")
    friend = state_manager.get_friend("friend-abc123")
    assert friend["status"] == "active"


def test_get_available_model_profile_legacy_key_pool(state_manager):
    key_pool_dir = tempfile.mkdtemp()
    with open(os.path.join(key_pool_dir, "openclaw-pool-01"), "w") as f:
        f.write("sk-ant-fake-key-01")
    with open(os.path.join(key_pool_dir, "openclaw-pool-02"), "w") as f:
        f.write("sk-ant-fake-key-02")

    state_manager.key_pool_dir = key_pool_dir
    profile_id, profile = state_manager.get_available_model_profile()
    assert profile_id.startswith("openclaw-pool-")
    assert profile["credential_value"].startswith("sk-ant-")
    assert profile["provider"] == "anthropic"


def test_get_available_model_profile_from_model_pool(state_manager):
    model_pool_dir = tempfile.mkdtemp()
    with open(os.path.join(model_pool_dir, "minimax-default.json"), "w") as f:
        json.dump({
            "provider": "minimax",
            "credential_value": "minimax-key",
            "model_ref": "minimax/MiniMax-M2.7",
        }, f)
    state_manager.model_pool_dir = model_pool_dir
    profile_id, profile = state_manager.get_available_model_profile()
    assert profile_id == "minimax-default"
    assert profile["provider"] == "minimax"
    assert profile["secret_env_var"] == "MINIMAX_API_KEY"


def test_no_available_model_profile_raises(state_manager):
    key_pool_dir = tempfile.mkdtemp()
    state_manager.key_pool_dir = key_pool_dir
    with pytest.raises(RuntimeError, match="No available model profiles"):
        state_manager.get_available_model_profile()


def test_get_available_bot_token(state_manager):
    bot_pool_dir = tempfile.mkdtemp()
    with open(os.path.join(bot_pool_dir, "bot-01"), "w") as f:
        f.write("fake-bot-token-01")

    state_manager.bot_pool_dir = bot_pool_dir
    bot_name, bot_token = state_manager.get_available_bot_token()
    assert bot_name == "bot-01"
    assert bot_token == "fake-bot-token-01"


def test_state_persists_to_disk(state_file):
    sm1 = StateManager(state_file)
    sm1.add_friend(
        friend_id="friend-xyz",
        name="Bob",
        email="bob@gmail.com",
        telegram_user_id=67890,
        telegram_bot_token="bot-token-02",
        github_repo="openclaw-hub/friend-xyz",
        google_services=["calendar", "gmail"],
        primary_model_profile_id="openclaw-pool-02",
        primary_model_ref="anthropic/claude-sonnet-4-5-20250929",
    )
    sm2 = StateManager(state_file)
    assert "friend-xyz" in sm2.list_friends()


def test_remove_friend(state_manager):
    state_manager.add_friend(
        friend_id="friend-del",
        name="Charlie",
        email="charlie@gmail.com",
        telegram_user_id=11111,
        telegram_bot_token="bot-token-03",
        github_repo="openclaw-hub/friend-del",
        google_services=["calendar"],
        primary_model_profile_id="openclaw-pool-01",
        primary_model_ref="anthropic/claude-sonnet-4-5-20250929",
    )
    state_manager.remove_friend("friend-del")
    assert "friend-del" not in state_manager.list_friends()


def test_set_and_clear_friend_model_preferences(state_manager):
    state_manager.create_pending_friend(
        friend_id="friend-pending",
        name="Alex",
        telegram_user_id=12345,
        timezone="Europe/Lisbon",
        language="English",
        google_services=["calendar"],
    )
    state_manager.set_friend_model_preferences(
        friend_id="friend-pending",
        primary_provider="minimax",
        fallback_providers=["anthropic"],
    )
    friend = state_manager.get_friend("friend-pending")
    assert friend["model_primary_provider"] == "minimax"
    assert friend["model_fallback_providers"] == ["anthropic"]

    state_manager.clear_friend_model_preferences("friend-pending")
    friend = state_manager.get_friend("friend-pending")
    assert friend["model_primary_provider"] == ""
    assert friend["model_fallback_providers"] == []
