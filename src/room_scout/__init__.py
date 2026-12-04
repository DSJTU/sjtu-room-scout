"""SJTU Room Scout: today's classroom availability from the campus system."""

from __future__ import annotations

from room_scout.sections import (
    DAY_END_MINUTES,
    DAY_START_MINUTES,
    SECTIONS,
    ClockError,
    Moment,
    Section,
    clock_text,
    next_section_start,
    parse_clock,
    section,
    section_at,
    window_sections,
)

__version__ = "0.1.0"

__all__ = [
    "DAY_END_MINUTES",
    "DAY_START_MINUTES",
    "SECTIONS",
    "ClockError",
    "Moment",
    "Section",
    "__version__",
    "clock_text",
    "next_section_start",
    "parse_clock",
    "section",
    "section_at",
    "window_sections",
]
