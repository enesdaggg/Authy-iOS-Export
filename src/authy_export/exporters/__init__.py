"""Encrypted backup formats of the supported authenticator apps."""

from authy_export.exporters import aegis, twofas

# The keys are the command names.
FORMATS = {"2fas": twofas.FORMAT, "aegis": aegis.FORMAT}

__all__ = ["FORMATS"]
