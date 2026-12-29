import os
import stat

import pytest

from authy_export.errors import ExportError, InputError
from authy_export.storage import check_destination, read_json, write_new_file


def test_never_replaces_a_file(tmp_path):
    path = tmp_path / "backup.2fas"
    write_new_file(path, b"first\r\n")
    with pytest.raises(ExportError, match="already exists"):
        write_new_file(path, b"second")
    assert path.read_bytes() == b"first\r\n"


@pytest.mark.skipif(os.name == "nt", reason="Windows does not use POSIX modes")
def test_file_is_private(tmp_path):
    path = tmp_path / "backup.2fas"
    write_new_file(path, b"data")
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


@pytest.mark.parametrize("failure", [OSError(28, "No space left"), KeyboardInterrupt()])
def test_partial_file_is_removed(tmp_path, monkeypatch, failure):
    def fail(_descriptor):
        raise failure

    monkeypatch.setattr(os, "fsync", fail)
    expected = ExportError if isinstance(failure, OSError) else KeyboardInterrupt
    with pytest.raises(expected):
        write_new_file(tmp_path / "backup.2fas", b"data")
    assert list(tmp_path.iterdir()) == []


def test_partial_file_that_cannot_be_removed_is_reported(tmp_path, monkeypatch):
    def fail(*_arguments):
        raise OSError(28, "No space left")

    monkeypatch.setattr(os, "fsync", fail)
    monkeypatch.setattr(type(tmp_path), "unlink", fail)
    with pytest.raises(ExportError, match=r"No space left.*left behind"):
        write_new_file(tmp_path / "backup.2fas", b"data")


def test_destination_checks(tmp_path):
    check_destination(tmp_path / "new.2fas", ".2fas")
    (tmp_path / "old.2fas").touch()
    for name in ("old.2fas", "new.json", "new.2FAS", "missing/new.2fas"):
        with pytest.raises(ExportError):
            check_destination(tmp_path / name, ".2fas")


def test_reads_json_with_a_byte_order_mark(tmp_path):
    path = tmp_path / "input.json"
    path.write_bytes(b'\xef\xbb\xbf{"a": 1}')
    assert read_json(path) == {"a": 1}


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"SECRETVALUE",
        b"\xff\xfe",
        b"[]",
        pytest.param(b"[" * 100_000, id="deep nesting"),
        pytest.param(b" " * (20 * 1024 * 1024 + 1), id="too large"),
    ],
)
def test_rejects_invalid_input(tmp_path, content):
    path = tmp_path / "input.json"
    path.write_bytes(content)
    with pytest.raises(InputError) as error:
        read_json(path)
    assert "SECRETVALUE" not in str(error.value)


def test_missing_input(tmp_path):
    with pytest.raises(InputError, match="Cannot read"):
        read_json(tmp_path / "missing.json")
