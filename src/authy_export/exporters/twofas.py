"""Create password-protected backups for 2FAS Auth (schema version 4).

The format was derived from the published 2FAS apps:
https://github.com/twofas/2fas-android and https://github.com/twofas/2fas-ios

The account list is serialized to JSON and encrypted with AES-256-GCM. The key comes from
PBKDF2-HMAC-SHA256. Encrypted fields are stored as ``ciphertext+tag:salt:nonce``, each part
in Base64.
"""

import base64
import json
import os
import time
from collections.abc import Sequence
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from authy_export.errors import ExportError, InputError, WrongPasswordError
from authy_export.exporters.base import BackupFormat
from authy_export.labels import format_label
from authy_export.models import Account
from authy_export.passwords import check_export_password

SCHEMA_VERSION = 4
# Fixed by the 2FAS format. The low count is one reason to insist on a strong export password.
KDF_ITERATIONS = 10_000
KEY_LENGTH = 32
SALT_LENGTH = 32
NONCE_LENGTH = 12
MIN_SECRET_LENGTH = 4
MAX_SECRET_LENGTH = 512

# 2FAS encrypts this public text next to the accounts and uses it to check the password.
REFERENCE = (
    "tRViSsLKzd86Hprh4ceC2OP7xazn4rrt4xhfEUbOjxLX8Rc3mkISXE0lWbmnWfgg"
    "ogbBJhtYgpK6fMl1D6mtsy92R3HkdGfwuXbzLebqVFJsR7IZ2w58t938iymwG482"
    "4igYy1wi6n2WDpO1Q1P69zwJGs2F5a1qP4MyIiDSD7NCV2OvidXQCBnDlGfmz0f1"
    "BQySRkkt4ryiJeCjD2o4QsveJ9uDBUn8ELyOrESv5R5DMDkD4iAF8TXU7KyoJujd"
)
DEFAULT_ICON_COLLECTION = "a5b3fb65-4ec5-43e6-8ec1-49e24ca9e7ad"


def create_backup(accounts: Sequence[Account], password: str) -> dict[str, Any]:
    """Return an encrypted backup document."""
    check_export_password(password)
    updated_at = int(time.time() * 1000)
    services = [
        _build_service(account, position, updated_at) for position, account in enumerate(accounts)
    ]
    salt = os.urandom(SALT_LENGTH)
    key = _derive_key(password, salt)
    return {
        "services": [],
        "groups": [],
        "updatedAt": updated_at,
        "schemaVersion": SCHEMA_VERSION,
        "appVersionCode": 0,
        "appVersionName": "",
        "appOrigin": "ios",
        "servicesEncrypted": _encrypt(key, salt, json.dumps(services).encode("utf-8")),
        "reference": _encrypt(key, salt, REFERENCE.encode("ascii")),
    }


def is_backup(document: dict[str, Any]) -> bool:
    """Tell whether a JSON document is an encrypted 2FAS backup."""
    return document.get("servicesEncrypted") is not None and document.get("reference") is not None


def read_backup(document: dict[str, Any], password: str) -> list[Account]:
    """Decrypt a backup document and return its TOTP accounts."""
    try:
        reference = _decrypt(document["reference"], password)
        services = json.loads(_decrypt(document["servicesEncrypted"], password))
        if reference != REFERENCE.encode("ascii"):
            raise WrongPasswordError("The export password is wrong.")
        return [_read_service(service) for service in services if _is_totp(service)]
    except InvalidTag:
        raise WrongPasswordError("The export password is wrong or the file is damaged.") from None
    except (KeyError, TypeError, ValueError, AttributeError):
        raise InputError("The 2FAS backup has an unexpected structure.") from None


def _build_service(account: Account, position: int, updated_at: int) -> dict[str, Any]:
    if not MIN_SECRET_LENGTH <= len(account.secret) <= MAX_SECRET_LENGTH:
        # 2FAS drops such an entry during import without telling the user.
        label = format_label(account.title, account.detail)
        raise ExportError(f"2FAS does not support the seed length of {label}.")
    return {
        "name": account.title,
        "secret": account.secret,
        "serviceTypeID": None,
        "updatedAt": updated_at,
        "otp": {
            "link": None,
            "label": None,
            "account": account.detail,
            "issuer": account.title if account.detail else None,
            "digits": account.digits,
            "period": account.period,
            "algorithm": account.algorithm,
            "counter": None,
            "tokenType": "TOTP",
            "source": "Link",
        },
        "order": {"position": position},
        "badge": None,
        "icon": {
            "selected": "Label",
            "brand": None,
            "label": {"text": account.title[:2].upper()[:2], "backgroundColor": "LightBlue"},
            "iconCollection": {"id": DEFAULT_ICON_COLLECTION},
        },
        "groupId": None,
    }


def _is_totp(service: dict[str, Any]) -> bool:
    return (service["otp"].get("tokenType") or "TOTP") == "TOTP"


def _read_service(service: dict[str, Any]) -> Account:
    otp = service["otp"]
    return Account(
        title=service["name"],
        detail=otp.get("account") or "",
        secret=service["secret"],
        digits=otp.get("digits") or 6,
        algorithm=otp.get("algorithm") or "SHA1",
        period=otp.get("period") or 30,
    )


def _derive_key(password: str, salt: bytes) -> bytes:
    kdf = PBKDF2HMAC(hashes.SHA256(), KEY_LENGTH, salt, KDF_ITERATIONS)
    return kdf.derive(password.encode("utf-8"))


def _encrypt(key: bytes, salt: bytes, plaintext: bytes) -> str:
    nonce = os.urandom(NONCE_LENGTH)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, None)
    return ":".join(base64.b64encode(part).decode("ascii") for part in (ciphertext, salt, nonce))


def _decrypt(value: str, password: str) -> bytes:
    ciphertext, salt, nonce = (base64.b64decode(part, validate=True) for part in value.split(":"))
    return AESGCM(_derive_key(password, salt)).decrypt(nonce, ciphertext, None)


FORMAT = BackupFormat("2FAS Auth", ".2fas", create_backup, is_backup, read_backup)
