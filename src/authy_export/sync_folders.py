"""Recognize folders whose content a cloud service may upload."""

import os
import sys
from collections.abc import Iterator
from pathlib import Path

# Set by the OneDrive client on Windows.
_ONEDRIVE_VARIABLES = ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")


def describe_sync_risk(path: Path) -> str | None:
    """Return a warning if a file is in a synchronized folder.

    Only OneDrive on Windows and the standard cloud folders of macOS are recognized.
    """
    location = path.resolve()
    for service, folder in _sync_folders():
        if location.is_relative_to(folder.resolve()):
            return (
                f"{path.name} is in a folder that {service} may upload. "
                "A copy can stay online after you delete the file."
            )
    return None


def _sync_folders() -> Iterator[tuple[str, Path]]:
    for variable in _ONEDRIVE_VARIABLES:
        if folder := os.environ.get(variable):
            yield "OneDrive", Path(folder)
    if sys.platform == "darwin":
        library = Path.home() / "Library"
        yield "iCloud Drive", library / "Mobile Documents"
        yield "a cloud service", library / "CloudStorage"
