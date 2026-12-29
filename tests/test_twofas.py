import base64
import hashlib
import json

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from authy_export.errors import ExportError
from authy_export.exporters import twofas
from authy_export.models import Account

PASSWORD = "synthetic-export-password"
SEED = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"


def open_independently(document):
    """Follow the steps of the 2FAS apps without using the exporter's own helpers."""
    plaintexts = []
    for field in ("reference", "servicesEncrypted"):
        data, salt, nonce = map(base64.b64decode, document[field].split(":"))
        assert (len(salt), len(nonce)) == (32, 12)
        key = hashlib.pbkdf2_hmac("sha256", PASSWORD.encode(), salt, 10_000, 32)
        plaintexts.append(AESGCM(key).decrypt(nonce, data, None))
    return plaintexts[0], json.loads(plaintexts[1])


def test_matches_the_format_of_the_apps():
    document = twofas.create_backup([Account("Example", "me", SEED, digits=8)], PASSWORD)
    assert document["services"] == []
    assert document["schemaVersion"] == 4

    reference, (service,) = open_independently(document)
    # Digest of the reference text published in the 2FAS Android source.
    assert (
        hashlib.sha256(reference).hexdigest()
        == "cef0eb8ede32f858e3c6fbd8753d3f22093e57fc0d0f1f414dd97a0dba4c4d67"
    )
    otp = service["otp"]
    assert (service["name"], otp["account"], service["secret"]) == ("Example", "me", SEED)
    assert (otp["digits"], otp["period"], otp["algorithm"]) == (8, 30, "SHA1")
    assert (otp["tokenType"], otp["source"]) == ("TOTP", "Link")
    assert service["order"] == {"position": 0}
    assert service["icon"]["selected"] == "Label"
    assert service["icon"]["label"] == {"text": "EX", "backgroundColor": "LightBlue"}
    assert service["icon"]["iconCollection"]["id"]


@pytest.mark.parametrize("secret", ["ABC", "A" * 513])
def test_rejects_seeds_that_the_app_would_drop(secret):
    with pytest.raises(ExportError, match="Odd one"):
        twofas.create_backup([Account("Odd one", "", secret)], PASSWORD)


def test_reader_skips_other_token_types(monkeypatch):
    build = twofas._build_service
    monkeypatch.setattr(
        twofas,
        "_build_service",
        lambda account, position, now: (
            service := build(account, position, now),
            service["otp"].update(tokenType="STEAM" if position else "TOTP"),
        )[0],
    )
    document = twofas.create_backup([Account(name, "", SEED) for name in "AB"], PASSWORD)
    assert [account.title for account in twofas.read_backup(document, PASSWORD)] == ["A"]
