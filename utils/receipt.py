from datetime import datetime
from typing import Optional
from utils.branding import restaurant_display_name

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
    name = restaurant_display_name(getattr(restaurant, "name", None))
    lines.append(_center(str(name).upper(), width))
    phone = getattr(restaurant, "phone", None)
    if phone:
        lines.append(_center(f"Tel: {phone}", width))
    lines.append(_line(width, "="))

    bill_number = getattr(bill, "bill_number", None) or f"ORDER-{getattr(order, 'id', '?')}"
    lines.append(_left_right(f"Bill: {bill_number}", "", width))
    if getattr(bill, "payment_method", None):
        lines.append(_left_right("Payment:", str(bill.payment_method).upper(), width))
    lines.append(_line(width, "-"))

    items = []
    if order and hasattr(order, "items") and order.items is not None:
        try:
            items = list(order.items)
        except Exception:
            items = []
    if not items and bill and hasattr(bill, "order") and bill.order and hasattr(bill.order, "items"):
        try:
            items = list(bill.order.items)
        except Exception:
            items = []

    for it in items:
        item_name = getattr(it, "item_name", None) or (it.get("item_name") if isinstance(it, dict) else "Item")
        qty = getattr(it, "quantity", None) or (it.get("quantity") if isinstance(it, dict) else 1)
        sub = getattr(it, "subtotal", None) or (it.get("subtotal") if isinstance(it, dict) else 0)
        lines.append(_left_right(f"{item_name} x{qty}", _rupee(sub), width))

    lines.append(_line(width, "="))
    total = getattr(bill, "total", None) or getattr(order, "total_amount", 0)
    lines.append(_left_right("TOTAL", _rupee(total), width))
    lines.append(_line(width, "="))
    lines.append(_center("Thank you! Visit again.", width))
    return "\n".join(lines)


def format_receipt_58(order, bill=None, restaurant=None):
    return format_receipt(order, bill, restaurant, WIDTH_58MM)


def format_receipt_80(order, bill=None, restaurant=None):
    return format_receipt(order, bill, restaurant, WIDTH_80MM)
