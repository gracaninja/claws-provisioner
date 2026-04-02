from provisioner.bot import generate_oauth_url, format_status_message, format_friend_details


def test_generate_oauth_url():
    url = generate_oauth_url(
        domain="openclaw-hub.xyz",
        friend_id="friend-abc123",
        services=["calendar", "gmail"],
    )
    assert "openclaw-hub.xyz" in url
    assert "friend-abc123" in url
    assert "calendar" in url and "gmail" in url


def test_format_status_message():
    status = {
        "friends": {
            "friend-abc": {"name": "Alex", "status": "active", "container_status": "running"},
            "friend-xyz": {"name": "Bob", "status": "active", "container_status": "exited"},
        },
        "pool": {"api_keys": "1/3 available", "bot_tokens": "1/3 available"},
    }
    msg = format_status_message(status)
    assert "Alex" in msg
    assert "running" in msg
    assert "Bob" in msg
    assert "exited" in msg
    assert "1/3" in msg


def test_format_friend_details():
    msg = format_friend_details({
        "friend_id": "friend-abc",
        "name": "Alex",
        "status": "active",
        "container_status": "running",
        "timezone": "Europe/Lisbon",
        "language": "English",
        "google_services": ["calendar", "gmail"],
        "github_repo": "openclaw-hub/friend-abc",
        "dashboard_port": "49152",
    })
    assert "Alex" in msg
    assert "friend-abc" in msg
    assert "calendar, gmail" in msg
    assert "localhost:49152" in msg
