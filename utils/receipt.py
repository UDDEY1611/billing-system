from datetime import datetime

WIDTH_58MM = 32
WIDTH_80MM = 42
WIDTH_A4 = 80


def _rupee(amount) -> str:
    try:
        return f"\u20b9{float(amount or 0):.2f}"
    except (TypeError, ValueError):
        return "\u20b90.00"


def _line(width: int, char: str = "-") -> str:
    return char * width


def _center(text: str, width: int) -> str:
    return str(text).center(width)


def _left_right(left: str, right: str, width: int) -> str:
    left, right = str(left), str(right)
    if len(left) + len(right) >= width:
        left = left[: max(0, width - len(right) - 1)]
    dots = "." * (width - len(left) - len(right))
    return f"{left}{dots}{right}"


def format_receipt(order, bill=None, restaurant=None, width: int = WIDTH_80MM) -> str:
    lines = []
    name = getattr(restaurant, "name", None) or "UH Billing System"
    lines.append(_center(name.upper(), width))
    lines.append(_line(width, "="))
    bill_number = getattr(bill, "bill_number", None) or f"ORDER-{getattr(order, 'id', '?')}"
    lines.append(_left_right(f"Bill: {bill_number}", "", width))
    lines.append(_line(width))
    for it in getattr(order, "items", None) or []:
        item_name = getattr(it, "item_name", "Item")
        qty = getattr(it, "quantity", 0)
        sub = getattr(it, "subtotal", 0)
        lines.append(_left_right(f"{item_name} x{qty}", _rupee(sub), width))
    lines.append(_line(width, "="))
    total = getattr(bill, "total", None) or getattr(order, "total_amount", 0)
    parcel = getattr(bill, "parcel_charge", 0) if bill else 0
    if parcel and parcel > 0:
        lines.append(_left_right("Parcel", _rupee(parcel), width))
    lines.append(_left_right("TOTAL", _rupee(total), width))
    lines.append(_line(width, "="))
    lines.append(_center("Thank you! Visit again.", width))
    return "\n".join(lines)


def format_receipt_58(order, bill=None, restaurant=None):
    return format_receipt(order, bill, restaurant, WIDTH_58MM)


def format_receipt_80(order, bill=None, restaurant=None):
    return format_receipt(order, bill, restaurant, WIDTH_80MM)
