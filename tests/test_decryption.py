import pytest
from authy_fake import PASSWORD, SEED, make_capture, make_token

from authy_export.capture import parse_capture
from authy_export.decryption import decrypt_tokens
from authy_export.errors import WrongPasswordError


def decrypt(*tokens, password=PASSWORD):
    return decrypt_tokens(parse_capture(make_capture(*tokens)).tokens, password)


@pytest.mark.parametrize("iv", [None, b"0123456789abcdef"])
def test_decrypts_with_and_without_iv(iv):
    result = decrypt(make_token(iv=iv, digits=7))
    assert result.failures == []
    assert result.accounts[0].secret == SEED
    assert result.accounts[0].digits == 7


@pytest.mark.parametrize(
    ("seed", "expected"),
    [
        ("jbsw y3dp-ehpk 3pxp", "JBSWY3DPEHPK3PXP"),
        ("JBSWY3DPEHPK3PXPJA======", "JBSWY3DPEHPK3PXPJA"),
        ("JBSWY3DP", "JBSWY3DP"),
    ],
)
def test_normalizes_seeds(seed, expected):
    assert decrypt(make_token(seed=seed)).accounts[0].secret == expected


def test_wrong_password_is_reported_for_the_whole_capture():
    with pytest.raises(WrongPasswordError, match="backup password"):
        decrypt(*(make_token() for _ in range(10)), password="wrong")


def test_password_spaces_are_significant():
    with pytest.raises(WrongPasswordError):
        decrypt(*(make_token() for _ in range(10)), password=PASSWORD + " ")


def test_wrong_iv_is_not_reported_as_a_wrong_password():
    result = decrypt(make_token(name="Damaged", unique_iv="ff" * 16), make_token())
    assert len(result.accounts) == 1
    assert result.failures[0].label == "Damaged"
    assert "IV" in result.failures[0].reason


@pytest.mark.parametrize("seed", [b"", b"not base32!", b"0189", b"A", bytes(range(200, 220))])
def test_invalid_seed_is_a_failure(seed):
    result = decrypt(make_token(seed=seed))
    assert result.accounts == []
    assert len(result.failures) == 1


def test_seed_is_hidden_from_repr():
    assert SEED not in repr(decrypt(make_token()))
