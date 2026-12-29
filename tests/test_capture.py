import pytest
from authy_fake import make_capture, make_token

from authy_export.capture import DEFAULT_ITERATIONS, parse_capture
from authy_export.errors import InputError


def test_reads_all_fields():
    (token,) = parse_capture(make_capture(make_token(issuer="Example", digits=8))).tokens
    assert (token.title, token.detail, token.digits) == ("Example", "NordVpn", 8)
    assert token.iv == b"0123456789abcdef"


def test_missing_iv_becomes_zero_iv():
    (token,) = parse_capture(make_capture(make_token(iv=None))).tokens
    assert token.iv == bytes(16)


def test_missing_iterations_use_the_default():
    capture = make_capture(make_token(key_derivation_iterations=None))
    assert parse_capture(capture).tokens[0].iterations == DEFAULT_ITERATIONS


def test_cosmetic_fields_are_optional():
    token = make_token()
    for key in ("logo", "account_type", "issuer", "original_name", "unique_id"):
        del token[key]
    assert parse_capture(make_capture(token)).tokens[0].title == "NordVpn"


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"name": " ", "original_name": "Original"}, "Original"),
        ({"name": None, "issuer": "Issuer"}, "Issuer"),
        ({"name": None}, "Account 1"),
    ],
)
def test_name_fallbacks(changes, expected):
    assert parse_capture(make_capture(make_token(**changes))).tokens[0].title == expected


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("digits", "6"),
        ("digits", True),
        ("digits", 12),
        ("salt", ""),
        ("salt", None),
        ("salt", "\ud800"),
        ("key_derivation_iterations", 0),
        ("key_derivation_iterations", 10**12),
        ("encrypted_seed", None),
        ("encrypted_seed", ""),
        ("encrypted_seed", "SECRETVALUE!"),
        ("encrypted_seed", "QUJD"),
        ("unique_iv", "abcd"),
        ("unique_iv", "SECRETVALUE"),
    ],
)
def test_damaged_entry_does_not_block_the_others(key, value):
    damaged = make_token("Damaged", **{key: value})
    result = parse_capture(make_capture(damaged, make_token("Good")))
    assert [token.title for token in result.tokens] == ["Good"]
    (failure,) = result.failures
    assert failure.label == "Damaged"
    assert key in failure.reason
    assert "SECRETVALUE" not in failure.reason


def test_entry_without_a_structure_gets_a_number():
    result = parse_capture({"authenticator_tokens": [make_token(), 1]})
    assert result.failures[0].label == "Account 2"


@pytest.mark.parametrize("entries", [None, {}, [], [1]])
def test_rejects_wrong_lists(entries):
    with pytest.raises(InputError):
        parse_capture({"authenticator_tokens": entries})


def test_ciphertext_is_hidden_from_repr():
    (token,) = parse_capture(make_capture(make_token())).tokens
    for value in (token.ciphertext, token.salt, token.iv):
        assert repr(value) not in repr(token)
