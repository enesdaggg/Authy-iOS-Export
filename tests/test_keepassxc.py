import base64
import json

import pytest

from authy_export.errors import InputError, WrongPasswordError
from authy_export.exporters import keepassxc
from authy_export.models import Account

PASSWORD = "synthetic-export-password"
SEED = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"


def test_header_matches_what_keepassxc_reads():
    document = keepassxc.create_backup([Account("Example", "me", SEED)], PASSWORD)
    assert document["encrypted"] is True
    assert (document["kdfType"], document["kdfIterations"]) == (0, 600_000)
    for field in ("encKeyValidation_DO_NOT_EDIT", "data"):
        cipher_type, body = document[field].split(".")
        assert cipher_type == "2"
        iv, ciphertext, mac = (base64.b64decode(part) for part in body.split("|"))
        assert (len(iv), len(ciphertext) % 16, len(mac)) == (16, 0, 32)


def test_items_use_standard_otpauth_addresses():
    account = Account("Café & Co", "me@example.com", SEED, digits=8)
    document = keepassxc.create_backup([account], PASSWORD)
    keys = keepassxc._derive_keys(PASSWORD, document["salt"], document["kdfIterations"])
    content = json.loads(keepassxc._decrypt(keys, document["data"]))
    # KeePassXC imports nothing from a file without a folder list.
    assert content["folders"] == []
    (item,) = content["items"]
    assert (item["name"], item["login"]["username"]) == ("Café & Co", "me@example.com")
    assert item["login"]["totp"] == (
        "otpauth://totp/Caf%C3%A9%20%26%20Co%3Ame%40example.com"
        f"?secret={SEED}&issuer=Caf%C3%A9%20%26%20Co&algorithm=SHA1&digits=8&period=30"
    )


def test_changed_data_is_detected():
    document = keepassxc.create_backup([Account("A", "", SEED)], PASSWORD)
    iv, ciphertext, mac = document["data"].split("|")
    changed = ("B" if ciphertext[0] == "A" else "A") + ciphertext[1:]
    document["data"] = "|".join((iv, changed, mac))
    with pytest.raises(WrongPasswordError):
        keepassxc.read_backup(document, PASSWORD)


@pytest.mark.parametrize("changes", [{"kdfIterations": 10**12}, {"kdfType": 1}])
def test_unsupported_key_derivation_is_refused(changes):
    document = keepassxc.create_backup([Account("A", "", SEED)], PASSWORD)
    with pytest.raises(InputError):
        keepassxc.read_backup(document | changes, PASSWORD)
