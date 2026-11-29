import pytest
from fastapi.testclient import TestClient

from src.api import vapi_routes
from src.config import settings
from src.main import app
from src.services.session_store import store

client = TestClient(app)
URL = "/api/vapi/webhook"
PING = {"message": {"type": "status-update"}}


@pytest.fixture
def secret(monkeypatch):
    monkeypatch.setattr(settings, "vapi_webhook_secret", "s3cret")


def test_rejects_missing_secret(secret):
    assert client.post(URL, json=PING).status_code == 401


def test_rejects_wrong_secret(secret):
    assert client.post(URL, json=PING, headers={"X-Vapi-Secret": "wrong"}).status_code == 401


def test_accepts_correct_secret(secret):
    assert client.post(URL, json=PING, headers={"X-Vapi-Secret": "s3cret"}).status_code == 200


def test_open_when_no_secret_configured(monkeypatch):
    monkeypatch.setattr(settings, "vapi_webhook_secret", "")
    assert client.post(URL, json=PING).status_code == 200


def test_metadata_session_wins_over_garbled_llm_id():
    a = store.create_intake()
    store.create_intake()
    assert vapi_routes._resolve_session_id(a.session_id, "garbled-id") == a.session_id


def test_garbled_id_with_single_open_session_falls_back():
    only = store.create_intake()
    assert vapi_routes._resolve_session_id(None, "garbled-id") == only.session_id


def test_garbled_id_with_two_open_sessions_is_not_guessed():
    store.create_intake()
    store.create_intake()
    assert vapi_routes._resolve_session_id(None, "garbled-id") is None


def test_booked_sessions_are_ignored_by_fallback():
    done = store.create_intake()
    store.mark_confirmed(done.session_id, "Monday")
    open_one = store.create_intake()
    assert vapi_routes._resolve_session_id(None, "garbled-id") == open_one.session_id
