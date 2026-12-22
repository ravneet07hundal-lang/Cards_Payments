"""Test cards the demo can use.

The browser only ever sends a token such as `tok_visa`. The card number is looked
up here, sent to the authorizer, and never logged or written to the database, so
nobody in the audience can type a real card into a public demo.

All numbers are published test numbers, not real accounts.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class TestCard:
    token: str
    brand: str
    pan: str
    expiry: str
    expected: str

    @property
    def last4(self) -> str:
        return self.pan[-4:]

    def public(self) -> dict:
        """What the browser may see: everything except the full number."""
        return {
            "token": self.token,
            "brand": self.brand,
            "last4": self.last4,
            "expiry": self.expiry,
            "expected": self.expected,
        }


TEST_CARDS = {
    card.token: card
    for card in (
        TestCard("tok_visa", "Visa", "4111111111111111", "12/30", "Approved"),
        TestCard("tok_mastercard", "Mastercard", "5555555555554444", "12/30", "Approved"),
        TestCard("tok_amex", "Amex", "378282246310005", "12/30", "Approved"),
        TestCard("tok_low_funds", "Visa", "4000000000009995", "12/30", "Insufficient funds"),
        TestCard("tok_blocked", "Visa", "4000000000000002", "12/30", "Do not honour"),
        TestCard("tok_expired", "Mastercard", "5105105105105100", "01/24", "Expired card"),
    )
}
