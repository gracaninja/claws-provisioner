import pytest
from unittest.mock import patch, MagicMock, AsyncMock
from fastapi.testclient import TestClient
from provisioner.oauth import create_oauth_app


@pytest.fixture
def app():
    return create_oauth_app(
        client_id="fake-client-id",
        client_secret="fake-client-secret",
        redirect_uri="https://example.com/oauth/callback",
        secrets_dir="/tmp/test-secrets",
        on_oauth_complete=AsyncMock(),
    )


@pytest.fixture
def client(app):
    return TestClient(app)


def test_oauth_start_redirects(client):
    response = client.get("/oauth/start?state=friend-abc123&services=calendar,gmail", follow_redirects=False)
    assert response.status_code in [302, 307]
    location = response.headers["location"]
    assert "accounts.google.com" in location
    assert "fake-client-id" in location


def test_oauth_callback_missing_code(client):
    response = client.get("/oauth/callback?state=friend-abc123")
    assert response.status_code == 400


def test_health_endpoint(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_oauth_start_includes_identity_scopes(client):
    response = client.get("/oauth/start?state=friend-abc123&services=calendar", follow_redirects=False)
    location = response.headers["location"]
    assert "openid" in location
    assert "email" in location


@patch("provisioner.oauth.httpx.AsyncClient")
def test_oauth_callback_passes_email_to_completion(mock_async_client):
    on_complete = AsyncMock()
    app = create_oauth_app(
        client_id="fake-client-id",
        client_secret="fake-client-secret",
        redirect_uri="https://example.com/oauth/callback",
        secrets_dir="/tmp/test-secrets",
        on_oauth_complete=on_complete,
    )
    client = TestClient(app)

    mock_http_client = MagicMock()
    token_response = MagicMock()
    token_response.status_code = 200
    token_response.json.return_value = {"access_token": "token-123", "refresh_token": "refresh-123"}
    userinfo_response = MagicMock()
    userinfo_response.status_code = 200
    userinfo_response.json.return_value = {"email": "alex@gmail.com"}
    mock_http_client.post = AsyncMock(return_value=token_response)
    mock_http_client.get = AsyncMock(return_value=userinfo_response)
    mock_async_client.return_value.__aenter__.return_value = mock_http_client

    response = client.get("/oauth/callback?code=abc123&state=friend-abc123:calendar")

    assert response.status_code == 200
    on_complete.assert_awaited_once()
    _, payload = on_complete.await_args.args
    assert payload["email"] == "alex@gmail.com"
