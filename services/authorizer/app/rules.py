"""Authorisation rules for the demo issuer.

Returns ISO 8583 style response codes, the same two-digit codes a card switch
sends back to a merchant.
"""

import re
from dataclasses import dataclass
from datetime import date

RESPONSE_TEXT = {
    "00": "Approved",
    "05": "Do not honour",
    "14": "Invalid card number",
    "51": "Insufficient funds",
    "54": "Expired card",
    "61": "Exceeds approval limit",
}

# Published test card numbers. They are not real accounts.
BLOCKED_CARDS = {"4000000000000002"}
LOW_FUNDS_CARDS = {"4000000000009995"}


@dataclass(frozen=True)
class Decision:
    code: str

    @property
    def approved(self) -> bool:
        return self.code == "00"

    @property
    def text(self) -> str:
        return RESPONSE_TEXT[self.code]


def passes_luhn(pan: str) -> bool:
    """Check digit test used on every card number."""
    if not re.fullmatch(r"\d{12,19}", pan):
        return False
    total = 0
    for position, digit in enumerate(reversed(pan)):
        value = int(digit)
        if position % 2 == 1:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return total % 10 == 0


def is_expired(expiry: str, today: date) -> bool:
    """`expiry` is MM/YY. A card is valid to the end of its expiry month."""
    match = re.fullmatch(r"(0[1-9]|1[0-2])/(\d{2})", expiry)
    if not match:
        return True
    month, year = int(match.group(1)), 2000 + int(match.group(2))
    return (year, month) < (today.year, today.month)


def decide(
    pan: str, expiry: str, amount_minor: int, limit_minor: int, today: date
) -> Decision:
    if not passes_luhn(pan):
        return Decision("14")
    if is_expired(expiry, today):
        return Decision("54")
    if pan in BLOCKED_CARDS:
        return Decision("05")
    if pan in LOW_FUNDS_CARDS:
        return Decision("51")
    if amount_minor > limit_minor:
        return Decision("61")
    return Decision("00")
