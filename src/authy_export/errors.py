"""Errors that are shown to the user.

Messages may name an account. They must never contain a password, a seed or encrypted data.
"""


class AuthyExportError(Exception):
    """Base class for every expected failure."""


class InputError(AuthyExportError):
    """An input file cannot be read or has an unexpected structure."""


class DecryptionError(AuthyExportError):
    """An account cannot be decrypted."""


class WrongPasswordError(DecryptionError):
    """No account could be decrypted, which points to a wrong backup password."""


class ExportError(AuthyExportError):
    """The backup cannot be created or saved."""
