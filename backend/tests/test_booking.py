from datetime import datetime, timedelta

from src.agent.booking_logic import IST, run_book_appointment, run_check_availability
from src.config import settings
from src.services.session_store import store


def _tomorrow_at(hour, minute=0):
    day = datetime.now(IST) + timedelta(days=1)
    return day.replace(hour=hour, minute=minute, second=0, microsecond=0)


def test_free_day_offers_slots(fake_google):
    result = run_check_availability("tomorrow", None)
    assert result["available"] is True
    assert 1 <= len(result["slots"]) <= 4


def test_fully_busy_day_has_no_slots(fake_google):
    fake_google["busy"].append(
        (_tomorrow_at(settings.clinic_open_hour), _tomorrow_at(settings.clinic_close_hour))
    )
    result = run_check_availability("tomorrow", None)
    assert result["available"] is False
    assert result["slots"] == []


def test_busy_slot_is_not_offered(fake_google):
    busy_start = _tomorrow_at(settings.clinic_open_hour)
    fake_google["busy"].append((busy_start, busy_start + timedelta(minutes=30)))
    result = run_check_availability("tomorrow", None)
    offered = [s["datetime_iso"] for s in result["slots"]]
    assert busy_start.isoformat() not in offered


def test_booking_requires_saved_patient_details(fake_google):
    session = store.create_intake()
    result = run_book_appointment(session.session_id, _tomorrow_at(10).isoformat())
    assert result["success"] is False
    assert "not saved" in result["error"]
    assert fake_google["events"] == []


def test_unknown_session(fake_google):
    assert run_book_appointment("nope", _tomorrow_at(10).isoformat())["success"] is False


def test_invalid_datetime(fake_google, ready_session):
    assert run_book_appointment(ready_session.session_id, "not-a-date")["success"] is False


def test_successful_booking_writes_calendar_and_sheet(fake_google, ready_session):
    result = run_book_appointment(ready_session.session_id, _tomorrow_at(10).isoformat())

    assert result["success"] is True
    assert len(fake_google["events"]) == 1
    assert len(fake_google["rows"]) == 1
    refreshed = store.get(ready_session.session_id)
    assert refreshed.is_booked is True
    assert refreshed.booking.confirmed_slot == result["confirmed_slot"]


def test_slot_taken_in_the_meantime_is_refused(fake_google, ready_session):
    slot = _tomorrow_at(10)
    fake_google["busy"].append((slot, slot + timedelta(minutes=30)))
    result = run_book_appointment(ready_session.session_id, slot.isoformat())
    assert result["success"] is False
    assert "no longer available" in result["error"]
    assert fake_google["events"] == []
    assert store.get(ready_session.session_id).is_booked is False


def test_booking_twice_does_not_create_a_second_event(fake_google, ready_session):
    slot = _tomorrow_at(10).isoformat()
    run_book_appointment(ready_session.session_id, slot)
    again = run_book_appointment(ready_session.session_id, slot)
    assert again["success"] is True
    assert len(fake_google["events"]) == 1


def test_spoken_time_books_the_offered_slot(fake_google, ready_session):
    """The voice model may pass "9 AM" instead of an ISO timestamp; it must still book that slot."""
    offered = run_check_availability("tomorrow", None, session_id=ready_session.session_id)
    assert offered["available"] is True
    first = datetime.fromisoformat(offered["slots"][0]["datetime_iso"])

    spoken = first.strftime("%I:%M %p").lstrip("0")  # e.g. "9:00 AM"
    result = run_book_appointment(ready_session.session_id, spoken)
    assert result["success"] is True
    assert fake_google["events"][0]["start"] == first


def test_near_miss_iso_snaps_to_offered_slot(fake_google, ready_session):
    offered = run_check_availability("tomorrow", None, session_id=ready_session.session_id)
    first = datetime.fromisoformat(offered["slots"][0]["datetime_iso"])
    # Model returns the right hour but a wrong date.
    wrong_day = (first + timedelta(days=3)).isoformat()
    result = run_book_appointment(ready_session.session_id, wrong_day)
    assert result["success"] is True
    assert fake_google["events"][0]["start"] == first
