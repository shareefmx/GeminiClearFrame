from __future__ import annotations

from pathlib import Path

import pytest

from clearframe import cli
from clearframe.config import get_data_dir


def test_data_dir_never_uses_cwd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CLEARFRAME_DATA_DIR", raising=False)
    monkeypatch.chdir(tmp_path)
    resolved = get_data_dir()
    assert resolved != tmp_path
    assert "ClearFrame" in str(resolved)


def test_cli_version_and_doctor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CLEARFRAME_DATA_DIR", str(tmp_path / "cf_data"))

    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])
    assert exc.value.code == 0
    assert "clearframe" in capsys.readouterr().out.lower()

    # Without engines installed, doctor exits 1 and prints setup hint
    rc = cli.main(["doctor"])
    out = capsys.readouterr().out
    assert rc == 1
    assert "ClearFrame" in out
    assert "clearframe setup" in out


def test_find_free_port() -> None:
    port = cli.find_free_port(19100)
    assert 19100 <= port < 19150
