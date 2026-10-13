from decimal import Decimal, ROUND_HALF_UP


def _money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calculate_subtotal(price: float, quantity: int) -> float:
    return float(_money(Decimal(str(price)) * Decimal(quantity)))


def calculate_tax(subtotal: float, tax_percent: float) -> float:
    tax = Decimal(str(subtotal)) * Decimal(str(tax_percent)) / Decimal("100")
    return float(_money(tax))


def calculate_total(subtotal: float, tax: float, discount: float = 0.0) -> float:
    total = Decimal(str(subtotal)) + Decimal(str(tax)) - Decimal(str(discount))
    return float(_money(total))
