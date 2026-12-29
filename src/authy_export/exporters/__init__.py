"""Encrypted backup formats of the supported authenticator apps."""

from authy_export.exporters import aegis, keepassxc, twofas

# The keys are the command names.
FORMATS = {"2fas": twofas.FORMAT, "aegis": aegis.FORMAT, "keepassxc": keepassxc.FORMAT}

__all__ = ["FORMATS"]
