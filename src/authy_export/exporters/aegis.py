"""Create password-protected vaults for Aegis Authenticator (vault version 1).

The format follows the official specification:
https://github.com/beemdevelopment/Aegis/blob/master/docs/vault.md

The accounts are encrypted with AES-256-GCM under a random master key. The master key is
encrypted in the same way under a key derived from the password with scrypt.
"""

import base64
import json
import os
import uuid
from collections.abc import Sequence
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from authy_export.errors import InputError, WrongPasswordError
from authy_export.exporters.base import BackupFormat
from authy_export.models import Account
from authy_export.passwords import check_export_password

VAULT_VERSION = 1
CONTENT_VERSION = 3
PASSWORD_SLOT = 1
KEY_LENGTH = 32
SALT_LENGTH = 32
NONCE_LENGTH = 12
TAG_LENGTH = 16
# Cost parameters used by Aegis itself.
SCRYPT_N = 2**15
SCRYPT_R = 8
SCRYPT_P = 1


def create_backup(accounts: Sequence[Account], password: str) -> dict[str, Any]:
    """Return an encrypted vault document."""
    check_export_password(password)
    content = {
        "version": CONTENT_VERSION,
        "entries": [_build_entry(account) for account in accounts],
        "groups": [],
    }
    master_key = os.urandom(KEY_LENGTH)
    salt = os.urandom(SALT_LENGTH)
    encrypted_key, key_params = _encrypt(_derive_key(password, salt), master_key)
    encrypted_content, params = _encrypt(master_key, json.dumps(content).encode("utf-8"))
    return {
        "version": VAULT_VERSION,
        "header": {
            "slots": [
                {
                    "type": PASSWORD_SLOT,
                    "uuid": str(uuid.uuid4()),
                    "key": encrypted_key.hex(),
                    "key_params": key_params,
                    "n": SCRYPT_N,
                    "r": SCRYPT_R,
                    "p": SCRYPT_P,
                    "salt": salt.hex(),
                    "repaired": True,
                    "is_backup": False,
                }
            ],
            "params": params,
        },
        "db": base64.b64encode(encrypted_content).decode("ascii"),
    }


def is_backup(document: dict[str, Any]) -> bool:
    """Tell whether a JSON document is an encrypted Aegis vault."""
    return "header" in document and isinstance(document.get("db"), str)


def read_backup(document: dict[str, Any], password: str) -> list[Account]:
    """Decrypt a vault document and return its TOTP accounts."""
    try:
        header = document["header"]
        master_key = _unlock(header["slots"], password)
        content = _decrypt(master_key, base64.b64decode(document["db"]), header["params"])
        entries = json.loads(content)["entries"]
        return [_read_entry(entry) for entry in entries if entry["type"] == "totp"]
    except InvalidTag:
        raise WrongPasswordError("The export password is wrong or the file is damaged.") from None
    except (KeyError, TypeError, ValueError, AttributeError):
        raise InputError("The Aegis vault has an unexpected structure.") from None


def _build_entry(account: Account) -> dict[str, Any]:
    return {
        "type": "totp",
        "uuid": str(uuid.uuid4()),
        "name": account.detail or account.title,
        "issuer": account.title if account.detail else "",
        "note": "",
        "favorite": False,
        "icon": None,
        "icon_mime": None,
        "icon_hash": None,
        "info": {
            "secret": account.secret,
            "algo": account.algorithm,
            "digits": account.digits,
            "period": account.period,
        },
        "groups": [],
    }


def _read_entry(entry: dict[str, Any]) -> Account:
    info = entry["info"]
    return Account(
        title=entry["issuer"] or entry["name"],
        detail=entry["name"] if entry["issuer"] else "",
        secret=info["secret"],
        digits=info["digits"],
        algorithm=info["algo"],
        period=info["period"],
    )


def _unlock(slots: list[dict[str, Any]], password: str) -> bytes:
    """Return the master key from the first password slot that accepts the password."""
    for slot in slots:
        if slot["type"] != PASSWORD_SLOT:
            continue
        if (slot["n"], slot["r"], slot["p"]) != (SCRYPT_N, SCRYPT_R, SCRYPT_P):
            # Other values are not used by Aegis and could exhaust memory.
            raise ValueError("unsupported scrypt parameters")
        key = _derive_key(password, bytes.fromhex(slot["salt"]))
        try:
            return _decrypt(key, bytes.fromhex(slot["key"]), slot["key_params"])
        except InvalidTag:
            continue
    raise InvalidTag


def _derive_key(password: str, salt: bytes) -> bytes:
    kdf = Scrypt(salt=salt, length=KEY_LENGTH, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P)
    return kdf.derive(password.encode("utf-8"))


def _encrypt(key: bytes, plaintext: bytes) -> tuple[bytes, dict[str, str]]:
    nonce = os.urandom(NONCE_LENGTH)
    sealed = AESGCM(key).encrypt(nonce, plaintext, None)
    params = {"nonce": nonce.hex(), "tag": sealed[-TAG_LENGTH:].hex()}
    return sealed[:-TAG_LENGTH], params


def _decrypt(key: bytes, ciphertext: bytes, params: dict[str, str]) -> bytes:
    sealed = ciphertext + bytes.fromhex(params["tag"])
    return AESGCM(key).decrypt(bytes.fromhex(params["nonce"]), sealed, None)


FORMAT = BackupFormat("Aegis", ".json", create_backup, is_backup, read_backup)
