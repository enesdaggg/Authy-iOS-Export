"""Create password-protected files that KeePassXC can import.

KeePassXC can import password-protected Bitwarden exports, including their one-time codes.
The format was derived from its importer:
https://github.com/keepassxreboot/keepassxc/blob/2.8.0/src/format/BitwardenReader.cpp

PBKDF2-HMAC-SHA256 turns the password into a key, and HKDF expands it into an encryption key
and a MAC key. Encrypted fields are stored as ``2.iv|ciphertext|mac``, each part in Base64.
They use AES-256-CBC with an HMAC-SHA256 over the IV and the ciphertext.
"""

import base64
import hmac
import json
import os
import uuid
from collections.abc import Sequence
from typing import Any
from urllib.parse import parse_qs, quote, urlencode, urlsplit

from cryptography.hazmat.primitives import hashes, padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.kdf.hkdf import HKDFExpand
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from authy_export.errors import InputError, WrongPasswordError
from authy_export.exporters.base import BackupFormat
from authy_export.models import Account
from authy_export.passwords import check_export_password

KDF_PBKDF2 = 0
KDF_ITERATIONS = 600_000
# Protects against a damaged file that would make key derivation hang.
MAX_KDF_ITERATIONS = 2_000_000
KEY_LENGTH = 32
SALT_LENGTH = 16
BLOCK_BITS = 128
IV_LENGTH = 16
# Stands for AES-256-CBC with HMAC-SHA256.
CIPHER_TYPE = "2"
LOGIN_ITEM = 1
VALIDATION_FIELD = "encKeyValidation_DO_NOT_EDIT"


def create_backup(accounts: Sequence[Account], password: str) -> dict[str, Any]:
    """Return an encrypted import document."""
    check_export_password(password)
    content = {"folders": [], "items": [_build_item(account) for account in accounts]}
    salt = base64.b64encode(os.urandom(SALT_LENGTH)).decode("ascii")
    keys = _derive_keys(password, salt, KDF_ITERATIONS)
    return {
        "encrypted": True,
        "passwordProtected": True,
        "salt": salt,
        "kdfType": KDF_PBKDF2,
        "kdfIterations": KDF_ITERATIONS,
        VALIDATION_FIELD: _encrypt(keys, str(uuid.uuid4()).encode("ascii")),
        "data": _encrypt(keys, json.dumps(content).encode("utf-8")),
    }


def is_backup(document: dict[str, Any]) -> bool:
    """Tell whether a JSON document is a password-protected Bitwarden export."""
    return document.get("passwordProtected") is True and VALIDATION_FIELD in document


def read_backup(document: dict[str, Any], password: str) -> list[Account]:
    """Decrypt an import document and return its TOTP accounts."""
    try:
        iterations = document["kdfIterations"]
        if document["kdfType"] != KDF_PBKDF2 or not 1 <= iterations <= MAX_KDF_ITERATIONS:
            raise ValueError("unsupported key derivation")
        keys = _derive_keys(password, document["salt"], iterations)
        _decrypt(keys, document[VALIDATION_FIELD])
        items = json.loads(_decrypt(keys, document["data"]))["items"]
        return [_read_item(item) for item in items if _is_totp(item)]
    except (KeyError, TypeError, ValueError, AttributeError):
        raise InputError("The KeePassXC import file has an unexpected structure.") from None


def _build_item(account: Account) -> dict[str, Any]:
    return {
        "id": str(uuid.uuid4()),
        "type": LOGIN_ITEM,
        "name": account.title,
        "notes": None,
        "favorite": False,
        "folderId": None,
        "login": {
            "uris": [],
            "username": account.detail,
            "password": "",
            "totp": _build_uri(account),
        },
    }


def _build_uri(account: Account) -> str:
    label = f"{account.title}:{account.detail}" if account.detail else account.title
    query = {
        "secret": account.secret,
        "issuer": account.title,
        "algorithm": account.algorithm,
        "digits": account.digits,
        "period": account.period,
    }
    return f"otpauth://totp/{quote(label, safe='')}?{urlencode(query, quote_via=quote)}"


def _is_totp(item: dict[str, Any]) -> bool:
    uri = (item.get("login") or {}).get("totp") or ""
    return bool(uri.startswith("otpauth://totp/"))


def _read_item(item: dict[str, Any]) -> Account:
    login = item["login"]
    query = {key: values[0] for key, values in parse_qs(urlsplit(login["totp"]).query).items()}
    return Account(
        title=item["name"],
        detail=login.get("username") or "",
        secret=query["secret"],
        digits=int(query.get("digits", "6")),
        algorithm=query.get("algorithm", "SHA1"),
        period=int(query.get("period", "30")),
    )


def _derive_keys(password: str, salt: str, iterations: int) -> tuple[bytes, bytes]:
    """Return the encryption key and the MAC key."""
    # The Base64 text of the salt is used as it is, without decoding it.
    kdf = PBKDF2HMAC(hashes.SHA256(), KEY_LENGTH, salt.encode("utf-8"), iterations)
    master_key = kdf.derive(password.encode("utf-8"))
    encryption_key = HKDFExpand(hashes.SHA256(), KEY_LENGTH, b"enc").derive(master_key)
    mac_key = HKDFExpand(hashes.SHA256(), KEY_LENGTH, b"mac").derive(master_key)
    return encryption_key, mac_key


def _encrypt(keys: tuple[bytes, bytes], plaintext: bytes) -> str:
    encryption_key, mac_key = keys
    iv = os.urandom(IV_LENGTH)
    padder = padding.PKCS7(BLOCK_BITS).padder()
    padded = padder.update(plaintext) + padder.finalize()
    encryptor = Cipher(algorithms.AES(encryption_key), modes.CBC(iv)).encryptor()
    ciphertext = encryptor.update(padded) + encryptor.finalize()
    mac = hmac.digest(mac_key, iv + ciphertext, "sha256")
    parts = (base64.b64encode(part).decode("ascii") for part in (iv, ciphertext, mac))
    return f"{CIPHER_TYPE}.{'|'.join(parts)}"


def _decrypt(keys: tuple[bytes, bytes], value: str) -> bytes:
    encryption_key, mac_key = keys
    cipher_type, _, body = value.partition(".")
    if cipher_type != CIPHER_TYPE:
        raise ValueError("unsupported cipher")
    iv, ciphertext, mac = (base64.b64decode(part, validate=True) for part in body.split("|"))
    if not hmac.compare_digest(hmac.digest(mac_key, iv + ciphertext, "sha256"), mac):
        raise WrongPasswordError("The export password is wrong or the file is damaged.")
    decryptor = Cipher(algorithms.AES(encryption_key), modes.CBC(iv)).decryptor()
    padded = decryptor.update(ciphertext) + decryptor.finalize()
    unpadder = padding.PKCS7(BLOCK_BITS).unpadder()
    return unpadder.update(padded) + unpadder.finalize()


FORMAT = BackupFormat("KeePassXC", ".json", create_backup, is_backup, read_backup)
