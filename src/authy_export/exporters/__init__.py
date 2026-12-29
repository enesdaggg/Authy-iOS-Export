"""Encrypted backup formats of the supported authenticator apps."""

from typing import Any

from authy_export.capture import is_capture
from authy_export.errors import InputError
from authy_export.exporters import aegis, keepassxc, twofas
from authy_export.exporters.base import BackupFormat

# The keys are the command names.
FORMATS = {"2fas": twofas.FORMAT, "aegis": aegis.FORMAT, "keepassxc": keepassxc.FORMAT}


def find_format(document: dict[str, Any]) -> BackupFormat | None:
    """Return the format of an encrypted backup, or None for a captured Authy response."""
    if is_capture(document):
        return None
    for backup_format in FORMATS.values():
        if backup_format.matches(document):
            return backup_format
    raise InputError("The file is neither an Authy capture nor an encrypted backup.")


__all__ = ["FORMATS", "find_format"]
