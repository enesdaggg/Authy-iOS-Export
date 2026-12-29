"""Read input files and save finished backups."""

import contextlib
import json
import os
from pathlib import Path
from typing import Any

from authy_export.errors import ExportError, InputError

# Protects against opening an unrelated file that would exhaust memory.
MAX_INPUT_BYTES = 20 * 1024 * 1024


def read_json(path: Path) -> dict[str, Any]:
    """Read a JSON object from a file."""
    try:
        with path.open("rb") as file:
            content = file.read(MAX_INPUT_BYTES + 1)
    except OSError as error:
        raise InputError(f"Cannot read the input file: {error.strerror}.") from None
    if len(content) > MAX_INPUT_BYTES:
        raise InputError("The input file is too large.")
    try:
        document = json.loads(content.decode("utf-8-sig"))
    except (ValueError, RecursionError):
        # The original error is dropped because it can quote parts of the file.
        raise InputError("The input file is not valid JSON.") from None
    if not isinstance(document, dict):
        raise InputError("The input file is not a JSON object.")
    return document


def check_destination(path: Path, suffix: str) -> None:
    """Reject an unusable destination before the user is asked for a password."""
    if path.suffix != suffix:
        raise ExportError(f'The output file name must end in "{suffix}".')
    if not path.parent.is_dir():
        raise ExportError("The output folder does not exist.")
    if os.path.lexists(path):
        raise ExportError("The output file already exists. Choose another name.")


def write_new_file(path: Path, content: bytes) -> None:
    """Write a file readable only by its owner, without ever replacing an existing one.

    The mode applies on macOS and Linux. On Windows the file inherits the folder permissions.
    """
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    try:
        descriptor = os.open(path, flags, 0o600)
    except FileExistsError:
        raise ExportError("The output file already exists. Choose another name.") from None
    except OSError as error:
        raise ExportError(f"Cannot create the output file: {error.strerror}.") from None
    try:
        with os.fdopen(descriptor, "wb") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
    except BaseException as error:
        # A partial backup looks like a real one, so it is removed even after Ctrl+C.
        with contextlib.suppress(OSError):
            path.unlink()
        if isinstance(error, OSError):
            message = f"Cannot write the output file: {error.strerror}."
            if os.path.lexists(path):
                message += " Delete the incomplete file that was left behind."
            raise ExportError(message) from None
        raise
