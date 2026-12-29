"""Turn Authy labels into the title and detail line that authenticator apps display."""


def split_label(name: str, issuer: str | None) -> tuple[str, str]:
    """Return the title and the detail line of an account. The detail can be empty."""
    if issuer is None:
        return name, ""
    prefix, separator, rest = name.partition(":")
    detail = name
    if separator and prefix.strip().casefold() == issuer.casefold():
        detail = rest.strip()
    if detail.casefold() == issuer.casefold():
        # Keep the spelling chosen in Authy and avoid showing the same text twice.
        return name, ""
    return issuer, detail


def format_label(title: str, detail: str) -> str:
    """Return a one-line label without control characters that could affect the terminal."""
    label = f"{title} / {detail}" if detail else title
    return "".join(character if character.isprintable() else "?" for character in label)
