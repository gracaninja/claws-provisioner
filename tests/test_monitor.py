from unittest.mock import MagicMock
from provisioner.monitor import HealthChecker


def test_check_all_healthy():
    mock_docker = MagicMock()
    mock_docker.list_all.return_value = [
        {"name": "openclaw-friend-abc", "friend_id": "friend-abc", "status": "running"},
        {"name": "openclaw-friend-xyz", "friend_id": "friend-xyz", "status": "running"},
    ]
    checker = HealthChecker(mock_docker)
    assert checker.check() == []


def test_check_detects_unhealthy():
    mock_docker = MagicMock()
    mock_docker.list_all.return_value = [
        {"name": "openclaw-friend-abc", "friend_id": "friend-abc", "status": "running"},
        {"name": "openclaw-friend-xyz", "friend_id": "friend-xyz", "status": "exited"},
    ]
    checker = HealthChecker(mock_docker)
    unhealthy = checker.check()
    assert len(unhealthy) == 1
    assert unhealthy[0]["friend_id"] == "friend-xyz"
