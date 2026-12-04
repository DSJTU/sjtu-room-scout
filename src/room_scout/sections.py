"""The SJTU class-section clock.

One 14-section timetable shared by the browser, the room rules and the CLI.
Times are minutes since midnight everywhere except in the wire format, so a
section that starts and ends inside the same minute never has to be guessed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal

DAY_START_MINUTES = 8 * 60
# The last section ends at 22:00; the campus publishes no sections after it.
DAY_END_MINUTES = 22 * 60

_CLOCK = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")


@dataclass(frozen=True)
class Section:
    index: int
    start: int
    end: int

    @property
    def start_clock(self) -> str:
        return clock_text(self.start)

    @property
    def end_clock(self) -> str:
        return clock_text(self.end)


# Published by ids.sjtu.edu.cn /course/findSection. Section 13 is only 20
# minutes and 13 -> 14 has a 55 minute gap; both are the university's values.
SECTIONS: tuple[Section, ...] = (
    Section(1, 8 * 60, 8 * 60 + 45),
    Section(2, 8 * 60 + 55, 9 * 60 + 40),
    Section(3, 10 * 60, 10 * 60 + 45),
    Section(4, 10 * 60 + 55, 11 * 60 + 40),
    Section(5, 12 * 60, 12 * 60 + 45),
    Section(6, 12 * 60 + 55, 13 * 60 + 40),
    Section(7, 14 * 60, 14 * 60 + 45),
    Section(8, 14 * 60 + 55, 15 * 60 + 40),
    Section(9, 16 * 60, 16 * 60 + 45),
    Section(10, 16 * 60 + 55, 17 * 60 + 40),
    Section(11, 18 * 60, 18 * 60 + 45),
    Section(12, 18 * 60 + 55, 19 * 60 + 40),
    Section(13, 20 * 60, 20 * 60 + 20),
    Section(14, 21 * 60 + 15, 22 * 60),
)


class ClockError(ValueError):
    """A clock string is not a valid local ``HH:mm`` time."""


def clock_text(minutes: int) -> str:
    hour, minute = divmod(max(0, min(24 * 60, minutes)), 60)
    return f"{hour:02d}:{minute:02d}"


def parse_clock(value: str) -> int:
    """Parse ``H:MM`` or ``HH:MM`` into minutes since midnight."""
    match = _CLOCK.match(value.strip())
    if match is None:
        raise ClockError(f"invalid clock time: {value!r}")
    return int(match.group(1)) * 60 + int(match.group(2))


def section(index: int) -> Section | None:
    for item in SECTIONS:
        if item.index == index:
            return item
    return None


def window_sections(start: int, end: int) -> tuple[Section, ...]:
    """Sections whose time overlaps ``[start, end)``."""
    if end <= start:
        return ()
    return tuple(item for item in SECTIONS if item.start < end and item.end > start)


def next_section_start(minutes: int) -> int | None:
    """Start of the first section that has not begun yet."""
    for item in SECTIONS:
        if item.start > minutes:
            return item.start
    return None


MomentKind = Literal["before", "class", "break", "after"]


@dataclass(frozen=True)
class Moment:
    kind: MomentKind
    previous: Section | None = None
    upcoming: Section | None = None


def section_at(minutes: int) -> Moment:
    """Which section a wall-clock minute belongs to.

    Breaks are their own state. Treating a break as a section would make every
    room look busy for those ten minutes.
    """
    for position, item in enumerate(SECTIONS):
        if item.start <= minutes < item.end:
            upcoming = SECTIONS[position + 1] if position + 1 < len(SECTIONS) else None
            return Moment("class", previous=item, upcoming=upcoming)
        if minutes < item.start:
            previous = SECTIONS[position - 1] if position else None
            if previous is not None and previous.end <= minutes:
                return Moment("break", previous=previous, upcoming=item)
            return Moment("before", upcoming=item)
    return Moment("after", previous=SECTIONS[-1])


def sections_payload() -> list[dict[str, Any]]:
    return [
        {"index": item.index, "start": item.start_clock, "end": item.end_clock} for item in SECTIONS
    ]
