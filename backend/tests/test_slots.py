from datetime import datetime

from src.agent.booking_logic import IST, _generate_day_slots
from src.config import settings


def test_slot_count_and_bounds():
    day = datetime(2030, 1, 7, 12, 0, tzinfo=IST)
    slots = _generate_day_slots(day, 30)

    assert len(slots) == (settings.clinic_close_hour - settings.clinic_open_hour) * 2
    assert slots[0].hour == settings.clinic_open_hour
    assert (slots[-1].hour, slots[-1].minute) == (settings.clinic_close_hour - 1, 30)


def test_long_appointment_never_runs_past_closing():
    day = datetime(2030, 1, 7, 12, 0, tzinfo=IST)
    last = _generate_day_slots(day, 60)[-1]
    assert last.hour + 1 <= settings.clinic_close_hour
