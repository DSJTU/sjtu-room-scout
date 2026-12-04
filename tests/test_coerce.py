from __future__ import annotations

from room_scout.coerce import int_or_none, text_or_none


def test_int_or_none_accepts_json_numbers_and_numeric_strings():
    assert int_or_none(3) == 3
    assert int_or_none(" 3 ") == 3
    assert int_or_none("-5") == -5
    assert int_or_none(True) is None
    assert int_or_none(3.0) is None
    assert int_or_none("3.0") is None
    assert int_or_none("x") is None
    assert int_or_none(None) is None


def test_text_or_none_trims_only_real_strings():
    assert text_or_none(" 上院 ") == "上院"
    assert text_or_none("   ") is None
    assert text_or_none(None) is None
    assert text_or_none(3) is None
