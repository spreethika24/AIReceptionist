import pytest

from src.agent import booking_logic
from src.services.session_store import store


@pytest.fixture(autouse=True)
def clean_store():
    store._sessions.clear()
    yield
    store._sessions.clear()


@pytest.fixture
def fake_google(monkeypatch):
    """Replace Google Calendar/Sheets with in-memory fakes. Returns the state dict to inspect/edit."""
    state = {"busy": [], "events": [], "rows": []}

    monkeypatch.setattr(booking_logic, "get_busy_intervals", lambda start, end: list(state["busy"]))
    monkeypatch.setattr(
        booking_logic,
        "create_calendar_event",
        lambda **kw: state["events"].append(kw) or {"event_id": "evt-1", "mock": True},
    )
    monkeypatch.setattr(booking_logic, "ensure_sheet_header", lambda: None)
    monkeypatch.setattr(
        booking_logic,
        "append_sheet_row",
        lambda row: state["rows"].append(row) or {"mock": True, "updated": True},
    )
    return state


@pytest.fixture
def ready_session():
    """A session whose patient details are already saved."""
    session = store.create_intake()
    store.update_patient(
        session.session_id, name="Asha Rao", phone="+919876543210", reason="Cleaning"
    )
    return store.get(session.session_id)
