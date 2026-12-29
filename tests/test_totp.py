import pytest

from authy_export.errors import InputError
from authy_export.models import Account
from authy_export.totp import generate_code


# SHA-1 test vectors from RFC 6238, appendix B.
@pytest.mark.parametrize(
    ("timestamp", "code"),
    [
        (59, "94287082"),
        (1111111109, "07081804"),
        (1111111111, "14050471"),
        (1234567890, "89005924"),
        (2000000000, "69279037"),
        (20000000000, "65353130"),
    ],
)
def test_rfc_6238_vectors(timestamp, code):
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    assert generate_code(Account("RFC", "", secret, digits=8), timestamp) == code
    assert generate_code(Account("RFC", "", secret), timestamp) == code[2:]


@pytest.mark.parametrize("extra", ["A", "AAA", "AAAAAA"])
def test_ignores_a_last_character_that_adds_no_byte(extra):
    seed = "JBSWY3DP"
    assert generate_code(Account("Odd", "", seed + extra), 0) == generate_code(
        Account("Even", "", seed + extra[:-1]), 0
    )


@pytest.mark.parametrize("changes", [{"secret": "0189"}, {"algorithm": "unknown"}])
def test_unusable_account_is_named(changes):
    with pytest.raises(InputError, match="Broken"):
        generate_code(
            Account(**{"title": "Broken", "detail": "", "secret": "JBSWY3DP"} | changes), 0
        )
