"""Build synthetic Authy responses.

Keys are derived with ``hashlib`` so that the tests do not reuse the code they are checking.
"""

import base64
import hashlib
import os
from typing import Any

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

PASSWORD = "Synthetic pässword 1"
SEED = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
ITERATIONS = 10


def encrypt_seed(seed: bytes, salt: str, iv: bytes, password: str = PASSWORD) -> str:
    key = hashlib.pbkdf2_hmac("sha1", password.encode(), salt.encode(), ITERATIONS, 32)
    fill = 16 - len(seed) % 16
    encryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    ciphertext = encryptor.update(seed + bytes([fill]) * fill) + encryptor.finalize()
    return base64.b64encode(ciphertext).decode()


def make_token(
    name: str = "NordVpn",
    seed: str | bytes = SEED,
    iv: bytes | None = b"0123456789abcdef",
    **changes: Any,
) -> dict[str, Any]:
    salt = os.urandom(8).hex()
    raw = seed.encode() if isinstance(seed, str) else seed
    token = {
        "account_type": "authenticator",
        "digits": 6,
        "encrypted_seed": encrypt_seed(raw, salt, iv or bytes(16)),
        "issuer": None,
        "key_derivation_iterations": ITERATIONS,
        "logo": "nordvpn",
        "name": name,
        "original_name": None,
        "password_timestamp": 1,
        "salt": salt,
        "unique_id": "1",
        "unique_iv": iv.hex() if iv else None,
    }
    return token | changes


def make_capture(*tokens: dict[str, Any]) -> dict[str, Any]:
    return {"message": "success", "authenticator_tokens": list(tokens)}
