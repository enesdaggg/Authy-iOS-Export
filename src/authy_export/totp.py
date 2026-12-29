"""Generate time-based one-time passwords (RFC 6238)."""

import base64
import hashlib
import hmac

from authy_export.errors import InputError
from authy_export.labels import format_label
from authy_export.models import Account


def generate_code(account: Account, timestamp: float) -> str:
    """Return the code that an authenticator shows for the account at a Unix timestamp."""
    counter = int(timestamp) // account.period
    try:
        algorithm = getattr(hashlib, account.algorithm.lower())
        key = _decode_secret(account.secret)
    except (AttributeError, ValueError):
        raise InputError(
            f"Cannot generate a code for {format_label(account.title, account.detail)}."
        ) from None
    mac = hmac.new(key, counter.to_bytes(8, "big"), algorithm).digest()
    offset = mac[-1] & 0x0F
    number = int.from_bytes(mac[offset : offset + 4], "big") & 0x7FFF_FFFF
    return str(number % 10**account.digits).zfill(account.digits)


def _decode_secret(secret: str) -> bytes:
    """Decode Base32 as authenticator apps do, ignoring a last character that adds no byte.

    Some services issue seeds with such a length, which Python rejects.
    """
    if len(secret) % 8 in (1, 3, 6):
        secret = secret[:-1]
    return base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
