"""Data passed between the capture reader, the decryption step and the exporters.

An account has a title, usually the service, and a detail line, usually the user name.
Authenticator apps show the two on separate lines. The detail can be empty.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class EncryptedToken:
    """One account as Authy stores it, with its seed still encrypted."""

    title: str
    detail: str
    digits: int
    ciphertext: bytes = field(repr=False)
    salt: bytes = field(repr=False)
    iv: bytes = field(repr=False)
    iterations: int


@dataclass(frozen=True)
class Account:
    """One decrypted TOTP account.

    The seed is left out of ``repr`` so that it cannot leak through a traceback or a log.
    Authy does not store an algorithm or a period for these accounts. It always generates
    codes with SHA-1 and a 30-second period, so those are the defaults.
    """

    title: str
    detail: str
    secret: str = field(repr=False)
    digits: int = 6
    algorithm: str = "SHA1"
    period: int = 30

    def __post_init__(self) -> None:
        """Reject values from a damaged backup that would cause errors later."""
        texts = (self.title, self.detail, self.secret, self.algorithm)
        if not all(isinstance(text, str) for text in texts):
            raise ValueError("a text field has the wrong type")
        if type(self.digits) is not int or not 1 <= self.digits <= 10:
            raise ValueError("unsupported number of digits")
        if type(self.period) is not int or self.period < 1:
            raise ValueError("unsupported period")


@dataclass(frozen=True)
class Failure:
    """An account that cannot be exported, and the reason. The label is safe to print."""

    label: str
    reason: str
