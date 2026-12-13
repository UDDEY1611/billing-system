from decimal import Decimal, ROUND_HALF_UP


_CENT = Decimal("0.01")
_MILLI = Decimal("0.001")


def as_decimal(value) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value if value is not None else 0))


def round_money(value) -> Decimal:
    """Round a monetary value to cents using standard half-up rounding."""
    return as_decimal(value).quantize(_CENT, rounding=ROUND_HALF_UP)


def round_quantity(value) -> Decimal:
    return as_decimal(value).quantize(_MILLI, rounding=ROUND_HALF_UP)


def calculate_subtotal(price, quantity: int) -> Decimal:
    return round_money(as_decimal(price) * quantity)


def calculate_tax(subtotal, tax_percent) -> Decimal:
    tax = as_decimal(subtotal) * as_decimal(tax_percent) / Decimal("100")
    return round_money(tax)


def calculate_total(subtotal, tax, discount=0) -> Decimal:
    total = as_decimal(subtotal) + as_decimal(tax) - as_decimal(discount)
    return round_money(total)
