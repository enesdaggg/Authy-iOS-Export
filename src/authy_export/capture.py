"""Read the encrypted ``authenticator_tokens`` response captured from Authy."""

import base64
import binascii
from dataclasses import dataclass
from typing import Any

from authy_export.errors import InputError
from authy_export.labels import format_label, split_label
from authy_export.models import EncryptedToken, Failure

AES_BLOCK_SIZE = 16
DEFAULT_ITERATIONS = 100_000
# Protects against damaged input that would make key derivation hang.
MAX_ITERATIONS = 10_000_000
SUPPORTED_DIGITS = range(5, 9)


@dataclass(frozen=True)
class Capture:
    """The usable accounts of a captured response, and the damaged ones."""

    tokens: list[EncryptedToken]
    failures: list[Failure]


def is_capture(document: dict[str, Any]) -> bool:
    """Tell whether a JSON document is a captured Authy response."""
    return "authenticator_tokens" in document


def parse_capture(document: dict[str, Any]) -> Capture:
    """Validate a captured response without decrypting it.

    A damaged entry becomes a failure, so that it cannot block the export of the others.
    """
    entries = document.get("authenticator_tokens")
    if not isinstance(entries, list):
        raise InputError('The capture has no "authenticator_tokens" list.')
    if not entries:
        raise InputError('The "authenticator_tokens" list is empty.')
    tokens: list[EncryptedToken] = []
    failures: list[Failure] = []
    for number, entry in enumerate(entries, start=1):
        title, detail = _find_label(entry) or (f"Account {number}", "")
        try:
            tokens.append(_parse_entry(entry, title, detail))
        except InputError as error:
            failures.append(Failure(format_label(title, detail), str(error)))
    if not tokens:
        raise InputError(f"No account in the capture is valid. First problem: {failures[0].reason}")
    return Capture(tokens, failures)


def _find_label(entry: Any) -> tuple[str, str] | None:
    if not isinstance(entry, dict):
        return None
    issuer = _clean_text(entry.get("issuer"))
    name = _clean_text(entry.get("name")) or _clean_text(entry.get("original_name")) or issuer
    return split_label(name, issuer) if name else None


def _clean_text(value: Any) -> str | None:
    return value.strip() or None if isinstance(value, str) else None


def _parse_entry(entry: Any, title: str, detail: str) -> EncryptedToken:
    if not isinstance(entry, dict):
        raise InputError("the entry is not a JSON object")

    iterations = entry.get("key_derivation_iterations")
    if iterations is None:
        iterations = DEFAULT_ITERATIONS
    if type(iterations) is not int or not 1 <= iterations <= MAX_ITERATIONS:
        raise _invalid("key_derivation_iterations")

    digits = entry.get("digits")
    if type(digits) is not int or digits not in SUPPORTED_DIGITS:
        raise _invalid("digits")

    return EncryptedToken(
        title=title,
        detail=detail,
        digits=digits,
        ciphertext=_parse_ciphertext(entry.get("encrypted_seed")),
        salt=_parse_salt(entry.get("salt")),
        iv=_parse_iv(entry.get("unique_iv")),
        iterations=iterations,
    )


def _parse_salt(value: Any) -> bytes:
    if not isinstance(value, str) or not value:
        raise _invalid("salt")
    try:
        return value.encode("utf-8")
    except UnicodeEncodeError:
        raise _invalid("salt") from None


def _parse_ciphertext(value: Any) -> bytes:
    if value is None or value == "":
        raise InputError('missing "encrypted_seed" value')
    if not isinstance(value, str):
        raise InputError('invalid "encrypted_seed" value')
    try:
        # Authy splits the Base64 text of long seeds into lines.
        ciphertext = base64.b64decode("".join(value.split()), validate=True)
    except (binascii.Error, ValueError):
        raise InputError('invalid "encrypted_seed" value') from None
    if not ciphertext or len(ciphertext) % AES_BLOCK_SIZE:
        raise InputError('invalid "encrypted_seed" value')
    return ciphertext


def _parse_iv(value: Any) -> bytes:
    if value is None or value == "":
        # Older Authy backups have no IV and were encrypted with an all-zero one.
        return bytes(AES_BLOCK_SIZE)
    if not isinstance(value, str):
        raise _invalid("unique_iv")
    try:
        iv = bytes.fromhex(value)
    except ValueError:
        raise _invalid("unique_iv") from None
    if len(iv) != AES_BLOCK_SIZE:
        raise _invalid("unique_iv")
    return iv


def _invalid(key: str) -> InputError:
    return InputError(f'missing or invalid "{key}" value')
