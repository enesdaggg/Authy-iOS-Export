"""Checks that apply to every backup format."""

import json
import re

import pytest

from authy_export.errors import AuthyExportError, ExportError, InputError, WrongPasswordError
from authy_export.exporters import FORMATS
from authy_export.exporters.base import BackupFormat
from authy_export.models import Account

PASSWORD = "synthetic-export-password"
SEED = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
ACCOUNTS = [
    Account("Café", "", SEED),
    Account("Example", "me@example.com", SEED[:16], digits=8),
    Account("Same", "", SEED[:8]),
    Account("Same", "", SEED[:24]),
    Account("Google", "Google: nested", SEED[:10]),
]

every_format = pytest.mark.parametrize("backup_format", FORMATS.values(), ids=FORMATS)


@every_format
def test_round_trip(backup_format):
    document = json.loads(backup_format.export(ACCOUNTS, PASSWORD))
    assert backup_format.read(document, PASSWORD) == ACCOUNTS


@every_format
@pytest.mark.parametrize("changes", [{"period": -1}, {"digits": "six"}, {"digits": 99}])
def test_invalid_code_settings_raise_a_known_error(backup_format, changes):
    account = Account("A", "", SEED)
    for key, value in changes.items():
        # Bypass the checks of the model to imitate a backup made by another program.
        object.__setattr__(account, key, value)
    document = backup_format.create([account], PASSWORD)
    with pytest.raises(InputError):
        backup_format.read(document, PASSWORD)


@every_format
def test_only_its_own_reader_recognizes_a_backup(backup_format):
    document = json.loads(backup_format.export(ACCOUNTS, PASSWORD))
    assert [item for item in FORMATS.values() if item.matches(document)] == [backup_format]


@every_format
def test_file_contains_no_readable_account_data(backup_format):
    content = backup_format.export([Account("Visible title", "Visible detail", SEED)], PASSWORD)
    for text in (SEED, "Visible", PASSWORD):
        assert text.encode() not in content


@every_format
def test_two_exports_share_no_random_values(backup_format):
    first, second = (backup_format.create(ACCOUNTS, PASSWORD) for _ in range(2))
    assert not _long_strings(first) & _long_strings(second)


def _long_strings(value):
    """Collect salts, nonces, tags and ciphertexts, including the parts of joined fields."""
    if isinstance(value, dict):
        return set().union(*map(_long_strings, value.values()))
    if isinstance(value, list):
        return set().union(*map(_long_strings, value))
    return {part for part in re.split(r"[:|]", str(value)) if len(part) > 13}


@every_format
def test_wrong_password(backup_format):
    document = json.loads(backup_format.export(ACCOUNTS, PASSWORD))
    with pytest.raises(WrongPasswordError):
        backup_format.read(document, PASSWORD + "x")


@every_format
@pytest.mark.parametrize("damage", [{}, {"reference": 1}, {"header": {"slots": 1}, "db": ""}])
def test_damaged_documents_raise_a_known_error(backup_format, damage):
    with pytest.raises(AuthyExportError):
        backup_format.read(damage, PASSWORD)


@every_format
@pytest.mark.parametrize("password", ["short", "café-café-café-café", "tab\tin-the-password"])
def test_rejects_unusable_passwords(backup_format, password):
    with pytest.raises(ExportError):
        backup_format.export(ACCOUNTS, password)


@every_format
def test_rejects_empty_export(backup_format):
    with pytest.raises(ExportError):
        backup_format.export([], PASSWORD)


def test_self_check_stops_a_wrong_backup():
    broken = BackupFormat(
        "Broken", ".x", lambda *_: {}, lambda _: True, lambda *_: [Account("A", "", "WRONG")]
    )
    with pytest.raises(ExportError, match="self-check"):
        broken.export([Account("A", "", SEED)], PASSWORD)
