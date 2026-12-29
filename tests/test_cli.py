from __future__ import annotations

from pathlib import Path

import pytest

from clearframe import cli
from clearframe.config import get_data_dir


def test_data_dir_never_uses_cwd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINICLEARFRAME_DATA_DIR", raising=False)
    monkeypatch.delenv("CLEARFRAME_DATA_DIR", raising=False)
    monkeypatch.chdir(tmp_path)
    resolved = get_data_dir()
    assert resolved != tmp_path
    assert "GeminiClearFrame" in str(resolved)


def test_cli_version_and_doctor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GEMINICLEARFRAME_DATA_DIR", str(tmp_path / "gcf_data"))

    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])
    assert exc.value.code == 0
    assert "geminiclearframe" in capsys.readouterr().out.lower()

    # Without engines installed, doctor exits 1 and prints setup hint
    rc = cli.main(["doctor"])
    out = capsys.readouterr().out
    assert rc == 1
    assert "GeminiClearFrame" in out
    assert "geminiclearframe setup" in out


def test_find_free_port() -> None:
    port = cli.find_free_port(19100)
    assert 19100 <= port < 19150


def test_cli_start_parser_accepts_flags_before_and_after() -> None:
    parser = cli.build_parser()
    a1 = parser.parse_args(["--port", "9001", "--no-browser"])
    assert a1.command is None
    assert a1.port == 9001
    assert a1.no_browser is True

    a2 = parser.parse_args(["start", "--port", "9002", "--no-browser"])
    assert a2.command == "start"
    assert a2.port == 9002
    assert a2.no_browser is True


def test_cmd_serve_reuses_running_instance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GEMINICLEARFRAME_DATA_DIR", str(tmp_path / "gcf_data"))
    monkeypatch.setattr(cli, "_read_running_server", lambda _paths: (4242, 8787))

    opened: list[str] = []
    monkeypatch.setattr(cli.webbrowser, "open", lambda url: opened.append(url) or True)

    rc = cli.cmd_serve(port=None, no_browser=False)
    out = capsys.readouterr().out
    assert rc == 0
    assert "Already running" in out
    assert "http://127.0.0.1:8787" in out
    assert opened == ["http://127.0.0.1:8787"]
