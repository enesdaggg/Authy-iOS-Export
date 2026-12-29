"""The interface shared by all backup formats."""

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from authy_export.errors import ExportError
from authy_export.models import Account


@dataclass(frozen=True)
class BackupFormat:
    """The functions needed to create, recognize and read the backups of one app."""

    app: str
    suffix: str
    create: Callable[[Sequence[Account], str], dict[str, Any]]
    matches: Callable[[dict[str, Any]], bool]
    read: Callable[[dict[str, Any], str], list[Account]]

    def export(self, accounts: Sequence[Account], password: str) -> bytes:
        """Return the content of a backup file after reading it back in memory."""
        if not accounts:
            raise ExportError("There are no accounts to export.")
        content = json.dumps(self.create(accounts, password)).encode("utf-8")
        if self.read(json.loads(content), password) != list(accounts):
            raise ExportError("The backup failed its self-check and was not saved.")
        return content
