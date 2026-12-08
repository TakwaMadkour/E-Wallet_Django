from decimal import Decimal, InvalidOperation

from .exceptions import InvalidInput

MAX_MINOR = 9_000_000_000_000_000_000  # stays inside PostgreSQL's bigint range


def to_minor_units(value) -> int:
    """Convert a user-entered EGP amount (e.g. "150.50") to integer piastres (15050)."""
    try:
        amount = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, AttributeError):
        raise InvalidInput("Enter a valid monetary amount.",
                           code="INVALID_AMOUNT")
    if not amount.is_finite() or amount <= 0:
        raise InvalidInput(
            "Amount must be greater than zero.", code="INVALID_AMOUNT")
    if amount.as_tuple().exponent < -2:
        raise InvalidInput(
            "EGP amounts may have at most two decimal places.", code="INVALID_AMOUNT")
    minor = int(amount * 100)
    if minor > MAX_MINOR:
        raise InvalidInput(
            "Amount exceeds the supported monetary limit.", code="INVALID_AMOUNT")
    return minor


def format_money(minor_units: int) -> str:
    sign = "-" if minor_units < 0 else ""
    value = abs(int(minor_units))
    return f"{sign}{value // 100:,}.{value % 100:02d} EGP"
