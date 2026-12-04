from __future__ import annotations

import pytest

from room_scout.cli import main


def test_sections_command_prints_the_published_timetable(capsys):
    assert main(["sections"]) == 0
    output = capsys.readouterr().out
    assert "1 08:00–08:45" in output
    assert "14 21:15–22:00" in output


def test_version_exits_cleanly(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
    assert "room-scout" in capsys.readouterr().out
