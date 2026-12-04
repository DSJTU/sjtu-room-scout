from __future__ import annotations

import pytest

from room_scout import cli
from room_scout.cli import main


class FakeStream:
    def __init__(self, *, tty: bool) -> None:
        self.tty = tty
        self.kwargs: dict[str, str] | None = None

    def isatty(self) -> bool:
        return self.tty

    def reconfigure(self, **kwargs: str) -> None:
        self.kwargs = kwargs


def test_sections_command_prints_the_published_timetable(capsys):
    assert main(["sections"]) == 0
    output = capsys.readouterr().out
    assert "1 08:00–08:45" in output
    assert "14 21:15–22:00" in output


def test_windows_redirected_output_uses_utf8(monkeypatch):
    stdout = FakeStream(tty=False)
    stderr = FakeStream(tty=False)
    monkeypatch.setattr(cli.sys, "platform", "win32")
    monkeypatch.setattr(cli.sys, "stdout", stdout)
    monkeypatch.setattr(cli.sys, "stderr", stderr)

    cli._configure_windows_output()

    assert stdout.kwargs == {"encoding": "utf-8"}
    assert stderr.kwargs == {"encoding": "utf-8"}


def test_windows_console_output_is_left_alone(monkeypatch):
    stdout = FakeStream(tty=True)
    stderr = FakeStream(tty=True)
    monkeypatch.setattr(cli.sys, "platform", "win32")
    monkeypatch.setattr(cli.sys, "stdout", stdout)
    monkeypatch.setattr(cli.sys, "stderr", stderr)

    cli._configure_windows_output()

    assert stdout.kwargs is None
    assert stderr.kwargs is None


def test_version_exits_cleanly(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
    assert "room-scout" in capsys.readouterr().out
