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
        anthropic_key_name="openclaw-pool-01",
        google_services=["calendar", "gmail"],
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
        anthropic_key_name="openclaw-pool-01",
        google_services=["calendar"],
    )
    state_manager.update_status("friend-abc123", "active")
    friend = state_manager.get_friend("friend-abc123")
    assert friend["status"] == "active"


def test_get_available_api_key(state_manager):
    key_pool_dir = tempfile.mkdtemp()
    with open(os.path.join(key_pool_dir, "openclaw-pool-01"), "w") as f:
        f.write("sk-ant-fake-key-01")
    with open(os.path.join(key_pool_dir, "openclaw-pool-02"), "w") as f:
        f.write("sk-ant-fake-key-02")

    state_manager.key_pool_dir = key_pool_dir
    key_name, key_value = state_manager.get_available_api_key()
    assert key_name.startswith("openclaw-pool-")
    assert key_value.startswith("sk-ant-")


def test_no_available_key_raises(state_manager):
    key_pool_dir = tempfile.mkdtemp()
    state_manager.key_pool_dir = key_pool_dir
    with pytest.raises(RuntimeError, match="No available API keys"):
        state_manager.get_available_api_key()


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
        anthropic_key_name="openclaw-pool-02",
        google_services=["calendar", "gmail"],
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
        anthropic_key_name="openclaw-pool-01",
        google_services=["calendar"],
    )
    state_manager.remove_friend("friend-del")
    assert "friend-del" not in state_manager.list_friends()
