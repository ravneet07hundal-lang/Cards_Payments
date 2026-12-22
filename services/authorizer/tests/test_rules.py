from datetime import date

import pytest

from app.rules import decide, is_expired, passes_luhn

TODAY = date(2026, 12, 22)
LIMIT = 500_000  # 5,000.00


@pytest.mark.parametrize(
    ("pan", "expiry", "amount", "code"),
    [
        ("4111111111111111", "12/30", 4999, "00"),
        ("5555555555554444", "12/30", LIMIT, "00"),
        ("378282246310005", "12/30", 100, "00"),
        ("4111111111111111", "12/30", LIMIT + 1, "61"),
        ("4111111111111112", "12/30", 100, "14"),
        ("5105105105105100", "01/24", 100, "54"),
        ("4000000000000002", "12/30", 100, "05"),
        ("4000000000009995", "12/30", 100, "51"),
    ],
)
def test_decisions(pan, expiry, amount, code):
    assert decide(pan, expiry, amount, LIMIT, TODAY).code == code


def test_card_is_valid_until_the_end_of_its_expiry_month():
    assert not is_expired("12/26", TODAY)
    assert is_expired("11/26", TODAY)
    assert is_expired("13/30", TODAY)


def test_luhn_rejects_text_and_short_numbers():
    assert not passes_luhn("41111111abcd1111")
    assert not passes_luhn("0")
