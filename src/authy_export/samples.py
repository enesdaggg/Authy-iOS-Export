"""Invented accounts for trying an import before using real ones."""

from authy_export.models import Account

# The password is public on purpose. It protects nothing but the accounts below.
SAMPLE_PASSWORD = "sample-only-not-secret"  # noqa: S105

SAMPLE_ACCOUNTS = [
    Account("Sample only", "", "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"),
    Account("Sample with issuer", "test@example.com", "JBSWY3DPEHPK3PXP"),
    Account("Café with accents", "", "KRSXG5CTMVRXEZLUKRSXG5CTMVRXEZLU"),
    Account("Sample 8 digits", "", "MFRGGZDFMZTWQ2LKMFRGGZDFMZTWQ2LK", digits=8),
]
