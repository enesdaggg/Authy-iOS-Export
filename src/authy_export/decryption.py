"""Decrypt Authy seeds in memory with the backup password."""

import re
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from cryptography.hazmat.primitives import hashes, padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from authy_export.capture import Capture
from authy_export.errors import DecryptionError, WrongPasswordError
from authy_export.labels import format_label
from authy_export.models import Account, EncryptedToken, Failure

KEY_LENGTH = 32
_SEPARATORS = re.compile(r"[\s-]+")
# A single Base32 character does not encode a complete byte.
_BASE32 = re.compile(r"[A-Z2-7]{2,}")


@dataclass(frozen=True)
class DecryptionResult:
    """The outcome for a whole capture."""

    accounts: list[Account]
    failures: list[Failure]


def decrypt_capture(capture: Capture, password: str) -> DecryptionResult:
    """Decrypt a capture and add its damaged entries to the failures."""
    result = decrypt_tokens(capture.tokens, password)
    return DecryptionResult(result.accounts, capture.failures + result.failures)


def find_shared_seeds(accounts: Sequence[Account]) -> list[list[str]]:
    """Return the labels of accounts that are copies of each other, in groups."""
    names = defaultdict(list)
    for account in accounts:
        names[account.secret].append(format_label(account.title, account.detail))
    return [group for group in names.values() if len(group) > 1]


def decrypt_tokens(tokens: Iterable[EncryptedToken], password: str) -> DecryptionResult:
    """Decrypt every account and collect the failures instead of stopping at the first one.

    Raises:
        WrongPasswordError: No account could be decrypted and at least one has bad padding.
    """
    accounts: list[Account] = []
    failures: list[Failure] = []
    bad_padding = False
    for token in tokens:
        try:
            accounts.append(decrypt_token(token, password))
        except WrongPasswordError as error:
            bad_padding = True
            failures.append(_describe(token, error))
        except DecryptionError as error:
            failures.append(_describe(token, error))
    if bad_padding and not accounts:
        raise WrongPasswordError(
            "No account could be decrypted. Check the Authy backup password, including "
            "upper and lower case and any spaces."
        )
    return DecryptionResult(accounts, failures)


def _describe(token: EncryptedToken, error: DecryptionError) -> Failure:
    return Failure(format_label(token.title, token.detail), str(error))


def decrypt_token(token: EncryptedToken, password: str) -> Account:
    """Decrypt one account.

    Authy derives an AES-256 key with PBKDF2-HMAC-SHA1 and encrypts the seed in CBC mode.
    CBC does not authenticate the data, so the two failure types below are only indications.
    A wrong key almost always breaks the padding at the end of the data. A wrong IV damages
    only the first 16 bytes, which contain the padding only if the seed is very short.
    """
    key = PBKDF2HMAC(hashes.SHA1(), KEY_LENGTH, token.salt, token.iterations).derive(  # noqa: S303
        password.encode("utf-8")
    )
    decryptor = Cipher(algorithms.AES(key), modes.CBC(token.iv)).decryptor()
    padded = decryptor.update(token.ciphertext) + decryptor.finalize()
    unpadder = padding.PKCS7(algorithms.AES.block_size).unpadder()
    try:
        seed = unpadder.update(padded) + unpadder.finalize()
    except ValueError:
        raise WrongPasswordError("wrong backup password or damaged data") from None
    return Account(
        title=token.title,
        detail=token.detail,
        secret=_normalize_seed(seed),
        digits=token.digits,
    )


def _normalize_seed(seed: bytes) -> str:
    """Return the seed as uppercase Base32 without separators or trailing ``=`` signs."""
    text = seed.decode("ascii", errors="replace")
    text = _SEPARATORS.sub("", text).rstrip("=").upper()
    if not _BASE32.fullmatch(text):
        raise DecryptionError("decrypted, but the seed is not Base32 (the IV may be wrong)")
    return text
