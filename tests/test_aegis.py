import pytest

from authy_export.errors import InputError
from authy_export.exporters import aegis
from authy_export.models import Account

PASSWORD = "synthetic-export-password"
SEED = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"


def test_header_matches_the_specification():
    vault = aegis.create_backup([Account("Example", "me", SEED)], PASSWORD)
    assert vault["version"] == 1
    (slot,) = vault["header"]["slots"]
    assert (slot["type"], slot["n"], slot["r"], slot["p"]) == (1, 32768, 8, 1)
    assert [len(bytes.fromhex(slot[key])) for key in ("key", "salt")] == [32, 32]
    for params in (slot["key_params"], vault["header"]["params"]):
        assert [len(bytes.fromhex(params[key])) for key in ("nonce", "tag")] == [12, 16]


def test_password_is_tried_on_every_slot():
    vault = aegis.create_backup([Account("A", "", SEED)], PASSWORD)
    other = aegis.create_backup([Account("B", "", SEED)], PASSWORD + "x")
    vault["header"]["slots"] = [
        {"type": 2},
        *other["header"]["slots"],
        *vault["header"]["slots"],
    ]
    assert aegis.read_backup(vault, PASSWORD)[0].title == "A"


def test_expensive_key_derivation_is_refused():
    vault = aegis.create_backup([Account("A", "", SEED)], PASSWORD)
    vault["header"]["slots"][0]["n"] = 2**30
    with pytest.raises(InputError):
        aegis.read_backup(vault, PASSWORD)
