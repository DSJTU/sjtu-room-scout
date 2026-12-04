"""Tolerant coercions for upstream JSON, which is not typed at the boundary."""

from __future__ import annotations

from typing import Any


def int_or_none(value: Any) -> int | None:
    """Read an integer without treating booleans as numbers."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value.strip())
    return None


def text_or_none(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    return value.strip() or None
