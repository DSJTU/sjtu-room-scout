from __future__ import annotations

import pytest

from room_scout import (
    SECTIONS,
    ClockError,
    clock_text,
    next_section_start,
    parse_clock,
    section,
    section_at,
    window_sections,
)

PUBLISHED = [
    (1, "08:00", "08:45"),
    (2, "08:55", "09:40"),
    (3, "10:00", "10:45"),
    (4, "10:55", "11:40"),
    (5, "12:00", "12:45"),
    (6, "12:55", "13:40"),
    (7, "14:00", "14:45"),
    (8, "14:55", "15:40"),
    (9, "16:00", "16:45"),
    (10, "16:55", "17:40"),
    (11, "18:00", "18:45"),
    (12, "18:55", "19:40"),
    (13, "20:00", "20:20"),
    (14, "21:15", "22:00"),
]


def test_section_table_matches_the_university_timetable():
    assert [(item.index, item.start_clock, item.end_clock) for item in SECTIONS] == PUBLISHED
    # Section 13 is 20 minutes and 13 -> 14 leaves a 55 minute gap.
    assert SECTIONS[12].end - SECTIONS[12].start == 20
    assert SECTIONS[13].start - SECTIONS[12].end == 55


def test_clock_text_and_parse_round_trip_and_reject_invalid_values():
    assert clock_text(8 * 60) == "08:00"
    assert clock_text(22 * 60) == "22:00"
    assert parse_clock("8:00") == 480
    assert parse_clock(" 08:00 ") == 480
    assert parse_clock("22:00") == 1320
    for invalid in ("", "24:00", "08:60", "0800", "8", "night"):
        with pytest.raises(ClockError):
            parse_clock(invalid)


@pytest.mark.parametrize(
    ("clock", "kind", "section_index"),
    [
        ("07:59", "before", 1),
        ("08:00", "class", 1),
        ("08:44", "class", 1),
        ("08:45", "break", 1),
        ("08:55", "class", 2),
        ("12:50", "break", 5),
        ("12:55", "class", 6),
        ("13:40", "break", 6),
        ("20:10", "class", 13),
        ("20:30", "break", 13),
        ("21:15", "class", 14),
        ("22:00", "after", 14),
        ("23:30", "after", 14),
    ],
)
def test_section_at_separates_classes_breaks_and_the_edges(clock, kind, section_index):
    moment = section_at(parse_clock(clock))
    assert moment.kind == kind
    if kind == "before":
        assert moment.upcoming is not None and moment.upcoming.index == section_index
    elif kind == "after":
        assert moment.previous is not None and moment.previous.index == section_index
    elif kind == "break":
        assert moment.previous is not None and moment.previous.index == section_index
        assert moment.upcoming is not None and moment.upcoming.index == section_index + 1
    else:
        assert moment.previous is not None and moment.previous.index == section_index


def test_window_sections_include_overlap_and_ignore_empty_windows():
    assert [item.index for item in window_sections(parse_clock("18:00"), parse_clock("19:40"))] == [
        11,
        12,
    ]
    # A window starting in a break still covers the class that follows.
    assert [item.index for item in window_sections(parse_clock("12:50"), parse_clock("13:00"))] == [
        6
    ]
    assert [
        item.index for item in window_sections(parse_clock("20:20"), parse_clock("20:30"))
    ] == []
    assert window_sections(parse_clock("18:00"), parse_clock("18:00")) == ()
    assert section(13) is SECTIONS[12]
    assert section(15) is None
    assert next_section_start(parse_clock("13:40")) == parse_clock("14:00")
    assert next_section_start(parse_clock("22:00")) is None
