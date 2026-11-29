from datetime import datetime, timedelta

from src.agent.booking_logic import IST, parse_preference
from src.config import settings


def _today():
    return datetime.now(IST).date()


def test_tomorrow_defaults_to_clinic_open_hour():
    result = parse_preference("tomorrow", None)
    assert result.date() == _today() + timedelta(days=1)
    assert (result.hour, result.minute) == (settings.clinic_open_hour, 0)


def test_no_date_means_tomorrow():
    assert parse_preference(None, None).date() == _today() + timedelta(days=1)


def test_weekday_name_resolves_to_today_or_later():
    result = parse_preference("friday", None)
    assert result.weekday() == 4
    assert 0 <= (result.date() - _today()).days <= 7


def test_next_weekday_is_a_week_away_when_same_day():
    today_name = datetime.now(IST).strftime("%A").lower()
    result = parse_preference(f"next {today_name}", None)
    assert (result.date() - _today()).days == 7


def test_iso_date():
    future = _today() + timedelta(days=10)
    assert parse_preference(future.isoformat(), None).date() == future


def test_calendar_day_number_is_next_occurrence():
    result = parse_preference("the 26th", None)
    assert result.day == 26
    assert result.date() >= _today()


def test_time_12_hour_formats():
    assert parse_preference("tomorrow", "5pm").hour == 17
    assert parse_preference("tomorrow", "5:30 PM").minute == 30
    assert parse_preference("tomorrow", "12am").hour == 0
    assert parse_preference("tomorrow", "12pm").hour == 12


def test_time_24_hour_format():
    result = parse_preference("tomorrow", "17:15")
    assert (result.hour, result.minute) == (17, 15)


def test_garbage_time_falls_back_to_open_hour():
    assert parse_preference("tomorrow", "banana").hour == settings.clinic_open_hour
