import pytest

from authy_export.labels import format_label, split_label


@pytest.mark.parametrize(
    ("name", "issuer", "expected"),
    [
        ("NordVpn", None, ("NordVpn", "")),
        ("Work: mail", None, ("Work: mail", "")),
        ("me@example.com", "Google", ("Google", "me@example.com")),
        ("Google: me@example.com", "Google", ("Google", "me@example.com")),
        ("GitHub", "github", ("GitHub", "")),
        ("Backup", "GitHub", ("GitHub", "Backup")),
    ],
)
def test_split_label(name, issuer, expected):
    assert split_label(name, issuer) == expected


def test_formatted_label_is_safe_to_print():
    assert format_label("Café", "me\x1b[2J") == "Café / me?[2J"
    assert format_label("Café", "") == "Café"
