from src.agent.booking_logic import run_save_patient_info
from src.services.session_store import store


def _sid():
    return store.create_intake().session_id


def test_unknown_session():
    result = run_save_patient_info("nope", "Asha Rao", "+919876543210", "Cleaning")
    assert result["success"] is False


def test_short_name_rejected():
    assert run_save_patient_info(_sid(), "A", "+919876543210", "Cleaning")["success"] is False


def test_bad_phone_rejected():
    for phone in ["+91 98", "abc", ""]:
        assert run_save_patient_info(_sid(), "Asha Rao", phone, "Cleaning")["success"] is False


def test_voice_phone_variants_normalise_to_e164():
    # Bare 10 digits, country code spoken as extra digits, or spaced/dashed all end up as +91XXXXXXXXXX.
    for phone in ["9876543210", "919876543210", "91 98765 43210", "98765-43210"]:
        result = run_save_patient_info(_sid(), "Asha Rao", phone, "Cleaning")
        assert result["success"] is True
        assert result["phone"] == "+919876543210"


def test_short_reason_rejected():
    assert run_save_patient_info(_sid(), "Asha Rao", "+919876543210", "x")["success"] is False


def test_success_saves_and_normalises():
    sid = _sid()
    result = run_save_patient_info(sid, " Asha Rao ", "+91 98765 43210", " Cleaning ")
    assert result["success"] is True
    booking = store.get(sid).booking
    assert booking.name == "Asha Rao"
    assert booking.phone == "+919876543210"
    assert booking.reason == "Cleaning"


# --- phone digits arrive in fragments over voice; the server counts them ---

from src.agent.booking_logic import run_collect_phone_digits  # noqa: E402


def _collect(sid, digits, **kw):
    return run_collect_phone_digits(sid, digits, "Asha Rao", "Cleaning", **kw)


def test_fragments_accumulate_and_save_at_ten_digits():
    sid = _sid()
    first = _collect(sid, "1 2 3 4")
    assert first["complete"] is False and first["digits_heard"] == 4
    assert _collect(sid, "5, 6, 7, 8,")["digits_heard"] == 8
    assert _collect(sid, "9")["digits_heard"] == 9
    done = _collect(sid, "0.")
    assert done["complete"] is True and done["success"] is True
    assert done["phone"] == "+911234567890"
    assert "Which day works for you?" in done["message"]
    assert store.get(sid).booking.phone == "+911234567890"


def test_spoken_country_code_is_ignored():
    sid = _sid()
    assert _collect(sid, "9 1")["complete"] is False
    assert _collect(sid, "7 5 5 0 3 0 5 3 5 9")["phone"] == "+917550305359"


def test_repeated_digits_use_latest_ten():
    sid = _sid()
    done = _collect(sid, "1 2 3 4 5 6 7 8 9 0 5 5 5 5 5 5 5 5 5 5")
    assert done["success"] is True and done["phone"] == "+915555555555"


def test_restart_clears_wrong_digits():
    sid = _sid()
    _collect(sid, "1 2 3 4 5")
    done = _collect(sid, "9 8 7 6 5 4 3 2 1 0", restart=True)
    assert done["phone"] == "+919876543210"


def test_bad_reason_keeps_digits_so_number_need_not_be_repeated():
    sid = _sid()
    bad = run_collect_phone_digits(sid, "9 8 7 6 5 4 3 2 1 0", "Asha Rao", "x")
    assert bad["success"] is False and bad["complete"] is False
    fixed = run_collect_phone_digits(sid, "", "Asha Rao", "Cleaning")
    assert fixed["success"] is True and fixed["phone"] == "+919876543210"
