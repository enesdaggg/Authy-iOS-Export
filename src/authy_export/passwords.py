"""Ask for passwords and generate strong ones."""

import secrets
import sys
import warnings
from getpass import GetPassWarning, getpass

from authy_export.errors import AuthyExportError, ExportError

MIN_EXPORT_PASSWORD_LENGTH = 16

# Characters that are easy to confuse on a phone screen (0/o, 1/l/i) are left out.
_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
_GROUPS = 5
_GROUP_LENGTH = 5


def prompt_password(prompt: str) -> str:
    """Read a password without showing it, and refuse to continue if it would be visible."""
    if not sys.stdin.isatty():
        raise AuthyExportError(
            "Passwords can only be typed in an interactive terminal. On Windows, use "
            "PowerShell or Windows Terminal instead of Git Bash."
        )
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        try:
            password = getpass(prompt)
        except GetPassWarning:
            raise AuthyExportError("This terminal cannot hide the password.") from None
        except EOFError:
            raise AuthyExportError("No password was entered.") from None
    if not password:
        raise AuthyExportError("The password is empty.")
    return password


def check_export_password(password: str) -> None:
    """Reject export passwords that an app cannot use or that are too easy to guess."""
    if not (password.isascii() and password.isprintable()):
        raise ExportError(
            "Use only unaccented English letters, digits and symbols in the export password. "
            "2FAS on iOS cannot open a backup with any other characters."
        )
    if len(password) < MIN_EXPORT_PASSWORD_LENGTH:
        raise ExportError(
            f"The export password must have at least {MIN_EXPORT_PASSWORD_LENGTH} characters."
        )


def generate_password() -> str:
    """Return a random password with about 123 bits of entropy, grouped for easy typing."""
    return "-".join(
        "".join(secrets.choice(_ALPHABET) for _ in range(_GROUP_LENGTH)) for _ in range(_GROUPS)
    )
