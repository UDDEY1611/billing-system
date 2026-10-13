"""
rebuild_all.py — writes every missing/empty source file for UH Billing System.

Run:
    python rebuild_all.py
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)


FILES: dict[str, str] = {}

# ===========================================================================
# MODELS
# ===========================================================================
FILES["models/__init__.py"] = '''\
from models.user import User
from models.category import Category
from models.menu_item import MenuItem
from models.customer import Customer
from models.restaurant import Restaurant
from models.table import DiningTable
from models.order import Order
from models.order_item import OrderItem
from models.payment import Payment
from models.bill import Bill
from models.tax import Tax
from models.inventory import InventoryItem, StockMovement

__all__ = [
    "User", "Category", "MenuItem", "Customer", "Restaurant",
    "DiningTable", "Order", "OrderItem", "Payment", "Bill",
    "Tax", "InventoryItem", "StockMovement",
]
'''

FILES["models/user.py"] = '''\
from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime
from sqlalchemy.orm import relationship
from config.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(100))
    email = Column(String(120), unique=True, nullable=True)
    phone = Column(String(20))
    role = Column(String(20), default="cashier", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    last_login = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    orders = relationship("Order", back_populates="created_by_user")
    payments = relationship("Payment", back_populates="processed_by_user")
'''

FILES["models/category.py"] = '''\
from sqlalchemy import Column, Integer, String, Boolean
from sqlalchemy.orm import relationship
from config.database import Base


class Category(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False, index=True)
    description = Column(String(255))
    display_order = Column(Integer, default=0, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)

    items = relationship("MenuItem", back_populates="category")
'''

FILES["models/menu_item.py"] = '''\
from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, ForeignKey, Boolean, DateTime, Text
from sqlalchemy.orm import relationship
from config.database import Base


class MenuItem(Base):
    __tablename__ = "menu_items"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False, index=True)
    description = Column(Text)
    sku = Column(String(50), unique=True, nullable=True, index=True)
    price = Column(Float, nullable=False, default=0.0)
    cost_price = Column(Float, default=0.0)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=True)
    tax_id = Column(Integer, ForeignKey("taxes.id"), nullable=True)
    image_url = Column(String(255))
    is_available = Column(Boolean, default=True, nullable=False)
    is_veg = Column(Boolean, default=True, nullable=False)
    preparation_time = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    category = relationship("Category", back_populates="items")
    tax = relationship("Tax", back_populates="items")
    order_items = relationship("OrderItem", back_populates="menu_item")
    inventory_links = relationship("InventoryItem", back_populates="menu_item")
'''

FILES["models/customer.py"] = '''\
from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, Text
from sqlalchemy.orm import relationship
from config.database import Base


class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False, index=True)
    phone = Column(String(20), unique=True, nullable=True, index=True)
    email = Column(String(120), nullable=True, index=True)
    address = Column(Text)
    loyalty_points = Column(Integer, default=0, nullable=False)
    total_spent = Column(Float, default=0.0, nullable=False)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    orders = relationship("Order", back_populates="customer")
'''

FILES["models/restaurant.py"] = '''\
from sqlalchemy import Column, Integer, String, Float, Boolean, Text
from config.database import Base


class Restaurant(Base):
    __tablename__ = "restaurant"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), default="UH Billing System", nullable=False)
    tagline = Column(String(150))
    address = Column(Text)
    phone = Column(String(20))
    email = Column(String(120))
    gst_number = Column(String(30))
    fssai_number = Column(String(30))
    tax_percent = Column(Float, default=5.0, nullable=False)
    service_charge_percent = Column(Float, default=0.0)
    currency_symbol = Column(String(5), default="₹")
    logo_url = Column(String(255))
    receipt_footer = Column(Text, default="Thank you! Visit again.")
    is_open = Column(Boolean, default=True)
'''

FILES["models/table.py"] = '''\
from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text
from sqlalchemy.orm import relationship
from config.database import Base


class DiningTable(Base):
    __tablename__ = "dining_tables"

    id = Column(Integer, primary_key=True, index=True)
    table_number = Column(String(10), unique=True, nullable=False, index=True)
    capacity = Column(Integer, default=2, nullable=False)
    location = Column(String(50))
    floor = Column(String(20), default="Ground")
    qr_code_url = Column(String(255))
    status = Column(String(20), default="free", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    orders = relationship("Order", back_populates="table")
'''

FILES["models/order.py"] = '''\
from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, ForeignKey, DateTime, Text, Boolean
from sqlalchemy.orm import relationship
from config.database import Base


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    order_number = Column(String(30), unique=True, nullable=True, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True)
    table_id = Column(Integer, ForeignKey("dining_tables.id"), nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    order_type = Column(String(20), default="dine-in", nullable=False)
    status = Column(String(20), default="pending", nullable=False, index=True)
    subtotal = Column(Float, default=0.0, nullable=False)
    tax_amount = Column(Float, default=0.0, nullable=False)
    discount = Column(Float, default=0.0, nullable=False)
    service_charge = Column(Float, default=0.0, nullable=False)
    total_amount = Column(Float, default=0.0, nullable=False)
    notes = Column(Text)
    is_paid = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)

    customer = relationship("Customer", back_populates="orders")
    table = relationship("DiningTable", back_populates="orders")
    created_by_user = relationship("User", back_populates="orders")
    items = relationship("OrderItem", back_populates="order",
                         cascade="all, delete-orphan", order_by="OrderItem.id")
    bill = relationship("Bill", back_populates="order", uselist=False)
    payments = relationship("Payment", back_populates="order")
'''

FILES["models/payment.py"] = '''\
from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, ForeignKey, DateTime, Text
from sqlalchemy.orm import relationship
from config.database import Base


class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False, index=True)
    processed_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    method = Column(String(20), default="cash", nullable=False)
    amount = Column(Float, default=0.0, nullable=False)
    reference = Column(String(100))
    status = Column(String(20), default="success")
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    order = relationship("Order", back_populates="payments")
    processed_by_user = relationship("User", back_populates="payments")
'''

FILES["models/bill.py"] = '''\
from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, ForeignKey, DateTime, Text
from sqlalchemy.orm import relationship
from config.database import Base


class Bill(Base):
    __tablename__ = "bills"

    id = Column(Integer, primary_key=True, index=True)
    bill_number = Column(String(30), unique=True, nullable=False, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), unique=True, nullable=False)
    subtotal = Column(Float, default=0.0, nullable=False)
    tax_percent = Column(Float, default=0.0)
    tax = Column(Float, default=0.0, nullable=False)
    discount = Column(Float, default=0.0, nullable=False)
    service_charge = Column(Float, default=0.0)
    round_off = Column(Float, default=0.0)
    total = Column(Float, default=0.0, nullable=False)
    payment_method = Column(String(20), default="cash")
    payment_status = Column(String(20), default="paid")
    customer_name = Column(String(100))
    customer_phone = Column(String(20))
    notes = Column(Text)
    is_printed = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    order = relationship("Order", back_populates="bill")
'''

FILES["models/tax.py"] = '''\
from sqlalchemy import Column, Integer, String, Float, Boolean
from sqlalchemy.orm import relationship
from config.database import Base


class Tax(Base):
    __tablename__ = "taxes"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), unique=True, nullable=False)
    percent = Column(Float, nullable=False, default=5.0)
    is_active = Column(Boolean, default=True, nullable=False)

    items = relationship("MenuItem", back_populates="tax")
'''

FILES["models/inventory.py"] = '''\
from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, ForeignKey, DateTime, Text
from sqlalchemy.orm import relationship
from config.database import Base


class InventoryItem(Base):
    __tablename__ = "inventory_items"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False, index=True)
    unit = Column(String(20), default="pcs")
    quantity = Column(Float, default=0.0, nullable=False)
    reorder_level = Column(Float, default=0.0)
    cost_per_unit = Column(Float, default=0.0)
    supplier = Column(String(100))
    menu_item_id = Column(Integer, ForeignKey("menu_items.id"), nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    menu_item = relationship("MenuItem", back_populates="inventory_links")
    movements = relationship("StockMovement", back_populates="inventory_item",
                             cascade="all, delete-orphan")


class StockMovement(Base):
    __tablename__ = "stock_movements"

    id = Column(Integer, primary_key=True, index=True)
    inventory_item_id = Column(Integer, ForeignKey("inventory_items.id"),
                               nullable=False, index=True)
    movement_type = Column(String(20), nullable=False)
    quantity = Column(Float, nullable=False)
    reason = Column(String(200))
    reference = Column(String(100))
    recorded_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    inventory_item = relationship("InventoryItem", back_populates="movements")
'''


# ===========================================================================
# UTILS
# ===========================================================================
FILES["utils/__init__.py"] = ""

FILES["utils/security.py"] = '''\
from datetime import datetime, timedelta
from jose import jwt, JWTError
from passlib.context import CryptContext
from config.settings import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return pwd_context.verify(plain, hashed)
    except Exception:
        return False


def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_token(token: str):
    if not token:
        return None
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        return None
'''

FILES["utils/bill_number.py"] = '''\
from datetime import datetime


def generate_bill_number() -> str:
    return f"SC-{datetime.now().strftime('%Y%m%d%H%M%S')}"
'''

FILES["utils/calculations.py"] = '''\
def calculate_subtotal(price: float, quantity: int) -> float:
    return round(price * quantity, 2)


def calculate_tax(subtotal: float, tax_percent: float) -> float:
    return round(subtotal * tax_percent / 100, 2)


def calculate_total(subtotal: float, tax: float, discount: float = 0.0) -> float:
    return round(subtotal + tax - discount, 2)
'''

FILES["utils/validators.py"] = '''\
def is_valid_phone(phone: str) -> bool:
    return phone.isdigit() and 10 <= len(phone) <= 15
'''

FILES["utils/helpers.py"] = '''\
from fastapi import Request
from utils.security import decode_token


def get_current_user_from_cookie(request: Request):
    token = request.cookies.get("access_token")
    if not token:
        return None
    payload = decode_token(token)
    if not payload:
        return None
    return payload
'''

FILES["utils/export.py"] = '''\
import csv
import io
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Iterable


def to_jsonable(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def rows_to_csv(rows, columns=None, headers=None, include_header=True) -> str:
    rows = list(rows)
    if not rows and not columns:
        return ""
    if not columns:
        first = rows[0]
        if hasattr(first, "_mapping"):
            columns = list(first._mapping.keys())
        elif hasattr(first, "__dict__"):
            columns = [k for k in first.__dict__ if not k.startswith("_")]
        else:
            columns = ["value"]
    header_names = headers or columns
    buf = io.StringIO()
    writer = csv.writer(buf)
    if include_header:
        writer.writerow(header_names)
    for row in rows:
        writer.writerow([to_jsonable(getattr(row, c, None)) for c in columns])
    return buf.getvalue()


def timestamped_filename(prefix: str, ext: str = "csv") -> str:
    return f"{prefix}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.{ext}"
'''

FILES["utils/receipt.py"] = '''\
from datetime import datetime

WIDTH_58MM = 32
WIDTH_80MM = 42
WIDTH_A4 = 80


def _rupee(amount) -> str:
    try:
        return f"\\u20b9{float(amount or 0):.2f}"
    except (TypeError, ValueError):
        return "\\u20b90.00"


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
    lines.append(_left_right("TOTAL", _rupee(total), width))
    lines.append(_line(width, "="))
    lines.append(_center("Thank you! Visit again.", width))
    return "\\n".join(lines)


def format_receipt_58(order, bill=None, restaurant=None):
    return format_receipt(order, bill, restaurant, WIDTH_58MM)


def format_receipt_80(order, bill=None, restaurant=None):
    return format_receipt(order, bill, restaurant, WIDTH_80MM)
'''


# ===========================================================================
# SCHEMAS
# ===========================================================================
FILES["schemas/__init__.py"] = ""

FILES["schemas/auth.py"] = '''\
from pydantic import BaseModel


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class LoginRequest(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    id: int
    username: str
    full_name: str | None = None
    role: str

    class Config:
        from_attributes = True
'''

FILES["schemas/category.py"] = '''\
from pydantic import BaseModel


class CategoryCreate(BaseModel):
    name: str
    description: str | None = None


class CategoryOut(CategoryCreate):
    id: int

    class Config:
        from_attributes = True
'''

FILES["schemas/menu.py"] = '''\
from pydantic import BaseModel


class MenuItemCreate(BaseModel):
    name: str
    description: str | None = None
    sku: str | None = None
    price: float
    cost_price: float = 0.0
    category_id: int | None = None
    tax_id: int | None = None
    is_available: bool = True
    is_veg: bool = True
    preparation_time: int = 0
    image_url: str | None = None


class MenuItemUpdate(MenuItemCreate):
    name: str | None = None
    price: float | None = None


class MenuItemOut(MenuItemCreate):
    id: int

    class Config:
        from_attributes = True
'''

FILES["schemas/customer.py"] = '''\
from pydantic import BaseModel


class CustomerCreate(BaseModel):
    name: str
    phone: str | None = None
    email: str | None = None
    address: str | None = None


class CustomerUpdate(CustomerCreate):
    name: str | None = None


class CustomerOut(CustomerCreate):
    id: int

    class Config:
        from_attributes = True
'''

FILES["schemas/order.py"] = '''\
from pydantic import BaseModel
from typing import List


class OrderItemCreate(BaseModel):
    menu_item_id: int
    quantity: int = 1


class OrderCreate(BaseModel):
    customer_id: int | None = None
    table_id: int | None = None
    order_type: str = "dine-in"
    items: List[OrderItemCreate]


class OrderItemOut(BaseModel):
    id: int
    menu_item_id: int
    item_name: str
    quantity: int
    unit_price: float
    subtotal: float

    class Config:
        from_attributes = True


class OrderOut(BaseModel):
    id: int
    customer_id: int | None = None
    status: str
    total_amount: float
    items: List[OrderItemOut] = []

    class Config:
        from_attributes = True


class OrderUpdateStatus(BaseModel):
    status: str
'''

FILES["schemas/order_item.py"] = '''\
from pydantic import BaseModel


class OrderItemUpdate(BaseModel):
    quantity: int | None = None
    notes: str | None = None
'''

FILES["schemas/bill.py"] = '''\
from pydantic import BaseModel


class BillCreate(BaseModel):
    order_id: int
    discount: float = 0.0
    payment_method: str = "cash"


class BillOut(BaseModel):
    id: int
    bill_number: str
    order_id: int
    subtotal: float
    tax: float
    discount: float
    total: float
    payment_method: str

    class Config:
        from_attributes = True
'''

FILES["schemas/payment.py"] = '''\
from datetime import datetime
from pydantic import BaseModel


class PaymentCreate(BaseModel):
    order_id: int
    method: str = "cash"
    amount: float
    reference: str | None = None
    notes: str | None = None


class RefundCreate(BaseModel):
    amount: float | None = None
    reason: str | None = None


class PaymentOut(BaseModel):
    id: int
    order_id: int
    method: str
    amount: float
    reference: str | None = None
    status: str
    notes: str | None = None
    created_at: datetime

    class Config:
        from_attributes = True
'''

FILES["schemas/table.py"] = '''\
from pydantic import BaseModel


class DiningTableCreate(BaseModel):
    table_number: str
    capacity: int = 2
    location: str | None = None
    floor: str = "Ground"
    qr_code_url: str | None = None
    notes: str | None = None


class DiningTableUpdate(BaseModel):
    table_number: str | None = None
    capacity: int | None = None
    location: str | None = None
    floor: str | None = None
    notes: str | None = None
    is_active: bool | None = None


class TableStatusUpdate(BaseModel):
    status: str


class DiningTableOut(BaseModel):
    id: int
    table_number: str
    capacity: int
    location: str | None = None
    floor: str
    status: str
    is_active: bool

    class Config:
        from_attributes = True
'''

FILES["schemas/inventory.py"] = '''\
from datetime import datetime
from pydantic import BaseModel


class InventoryItemCreate(BaseModel):
    name: str
    unit: str = "pcs"
    quantity: float = 0.0
    reorder_level: float = 0.0
    cost_per_unit: float = 0.0
    supplier: str | None = None
    menu_item_id: int | None = None


class InventoryItemUpdate(BaseModel):
    name: str | None = None
    unit: str | None = None
    quantity: float | None = None
    reorder_level: float | None = None
    cost_per_unit: float | None = None
    supplier: str | None = None


class InventoryItemOut(BaseModel):
    id: int
    name: str
    unit: str
    quantity: float
    reorder_level: float
    cost_per_unit: float
    supplier: str | None = None
    menu_item_id: int | None = None

    class Config:
        from_attributes = True


class StockMovementCreate(BaseModel):
    inventory_item_id: int
    movement_type: str
    quantity: float
    reason: str | None = None
    reference: str | None = None


class StockMovementOut(BaseModel):
    id: int
    inventory_item_id: int
    movement_type: str
    quantity: float
    reason: str | None = None
    reference: str | None = None
    created_at: datetime

    class Config:
        from_attributes = True
'''

FILES["schemas/report.py"] = '''\
from datetime import date
from pydantic import BaseModel


class ReportFilter(BaseModel):
    start_date: date | None = None
    end_date: date | None = None
    payment_method: str | None = None
    order_type: str | None = None


class DailySalesRow(BaseModel):
    date: str
    orders: int
    items_sold: int
    subtotal: float
    tax: float
    discount: float
    total: float
'''

FILES["schemas/settings.py"] = '''\
from pydantic import BaseModel


class RestaurantSettings(BaseModel):
    name: str
    tagline: str | None = None
    address: str | None = None
    phone: str | None = None
    email: str | None = None
    gst_number: str | None = None
    tax_percent: float = 5.0
    service_charge_percent: float = 0.0

    class Config:
        from_attributes = True
'''


# ===========================================================================
# SERVICES
# ===========================================================================
FILES["services/__init__.py"] = ""

FILES["services/menu_service.py"] = '''\
from sqlalchemy.orm import Session
from models.menu_item import MenuItem


def list_items(db: Session, category_id=None, available_only=False):
    q = db.query(MenuItem)
    if category_id:
        q = q.filter(MenuItem.category_id == category_id)
    if available_only:
        q = q.filter(MenuItem.is_available == True)
    return q.order_by(MenuItem.name).all()


def get_item(db: Session, item_id: int):
    return db.query(MenuItem).filter(MenuItem.id == item_id).first()


def create_item(db: Session, data: dict):
    item = MenuItem(**data)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def update_item(db: Session, item_id: int, data: dict):
    item = get_item(db, item_id)
    if not item:
        return None
    for k, v in data.items():
        setattr(item, k, v)
    db.commit()
    db.refresh(item)
    return item


def toggle_availability(db: Session, item_id: int):
    item = get_item(db, item_id)
    if not item:
        return None
    item.is_available = not item.is_available
    db.commit()
    db.refresh(item)
    return item


def delete_item(db: Session, item_id: int):
    item = get_item(db, item_id)
    if item:
        db.delete(item)
        db.commit()
    return item
'''

FILES["services/category_service.py"] = '''\
from sqlalchemy.orm import Session
from models.category import Category


def list_categories(db: Session):
    return db.query(Category).order_by(Category.name).all()


def get_category(db: Session, cat_id: int):
    return db.query(Category).filter(Category.id == cat_id).first()


def create_category(db: Session, name: str, description: str = ""):
    cat = Category(name=name, description=description)
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


def update_category(db: Session, cat_id: int, data: dict):
    cat = get_category(db, cat_id)
    if not cat:
        return None
    for k, v in data.items():
        setattr(cat, k, v)
    db.commit()
    db.refresh(cat)
    return cat


def delete_category(db: Session, cat_id: int):
    cat = get_category(db, cat_id)
    if cat:
        db.delete(cat)
        db.commit()
    return cat
'''

FILES["services/customer_service.py"] = '''\
from sqlalchemy.orm import Session
from models.customer import Customer


def list_customers(db: Session):
    return db.query(Customer).order_by(Customer.name).all()


def get_customer(db: Session, customer_id: int):
    return db.query(Customer).filter(Customer.id == customer_id).first()


def get_by_phone(db: Session, phone: str):
    return db.query(Customer).filter(Customer.phone == phone).first()


def create_customer(db: Session, data: dict):
    c = Customer(**data)
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def update_customer(db: Session, customer_id: int, data: dict):
    c = get_customer(db, customer_id)
    if not c:
        return None
    for k, v in data.items():
        setattr(c, k, v)
    db.commit()
    db.refresh(c)
    return c


def delete_customer(db: Session, customer_id: int):
    c = get_customer(db, customer_id)
    if c:
        db.delete(c)
        db.commit()
    return c
'''

FILES["services/order_service.py"] = '''\
from sqlalchemy.orm import Session
from models.order import Order, OrderItem
from models.menu_item import MenuItem
from utils.calculations import calculate_subtotal


def create_order(db: Session, customer_id, items: list[dict], table_id=None,
                 order_type="dine-in", created_by=None):
    order = Order(
        customer_id=customer_id,
        table_id=table_id,
        order_type=order_type,
        status="pending",
        subtotal=0.0,
        total_amount=0.0,
        created_by=created_by,
    )
    db.add(order)
    db.flush()

    total = 0.0
    for it in items:
        menu = db.query(MenuItem).filter(MenuItem.id == it["menu_item_id"]).first()
        if not menu:
            continue
        qty = it.get("quantity", 1)
        sub = calculate_subtotal(menu.price, qty)
        oi = OrderItem(
            order_id=order.id,
            menu_item_id=menu.id,
            item_name=menu.name,
            quantity=qty,
            unit_price=menu.price,
            subtotal=sub,
        )
        db.add(oi)
        total += sub

    order.subtotal = round(total, 2)
    order.total_amount = round(total, 2)
    db.commit()
    db.refresh(order)
    return order


def list_orders(db: Session, limit: int = 200):
    return db.query(Order).order_by(Order.id.desc()).limit(limit).all()


def get_order(db: Session, order_id: int):
    return db.query(Order).filter(Order.id == order_id).first()


def update_status(db: Session, order_id: int, status: str):
    o = get_order(db, order_id)
    if o:
        o.status = status
        db.commit()
        db.refresh(o)
    return o


def complete_order(db: Session, order_id: int):
    return update_status(db, order_id, "completed")
'''

FILES["services/billing_service.py"] = '''\
from sqlalchemy.orm import Session
from models.bill import Bill
from models.order import Order, OrderItem
from models.restaurant import Restaurant
from utils.bill_number import generate_bill_number
from utils.calculations import calculate_tax, calculate_total


def list_bills(db: Session, limit: int = 200):
    return db.query(Bill).order_by(Bill.id.desc()).limit(limit).all()


def get_bill(db: Session, bill_id: int):
    return db.query(Bill).filter(Bill.id == bill_id).first()


def get_bill_by_order(db: Session, order_id: int):
    return db.query(Bill).filter(Bill.order_id == order_id).first()


def create_bill(db: Session, order_id: int, discount: float = 0.0,
                payment_method: str = "cash", notes=None):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise ValueError("Order not found")

    existing = get_bill_by_order(db, order_id)
    if existing:
        raise ValueError(f"Order #{order_id} already has bill {existing.bill_number}")

    subtotal = order.subtotal or 0.0
    if not subtotal:
        items = db.query(OrderItem).filter(OrderItem.order_id == order_id).all()
        subtotal = round(sum(i.subtotal for i in items), 2)

    restaurant = db.query(Restaurant).first()
    tax_percent = restaurant.tax_percent if restaurant else 5.0
    tax = order.tax_amount or calculate_tax(subtotal, tax_percent)

    discount = max(0.0, float(discount or 0.0))
    raw_total = calculate_total(subtotal, tax, discount)
    rounded_total = round(raw_total)
    round_off = round(rounded_total - raw_total, 2)

    bill = Bill(
        bill_number=generate_bill_number(),
        order_id=order.id,
        subtotal=round(subtotal, 2),
        tax_percent=tax_percent,
        tax=round(tax, 2),
        discount=round(discount, 2),
        service_charge=0.0,
        round_off=round_off,
        total=float(rounded_total),
        payment_method=payment_method,
        payment_status="paid",
        customer_name=order.customer.name if order.customer else None,
        customer_phone=order.customer.phone if order.customer else None,
        notes=notes,
    )
    order.status = "completed"
    order.is_paid = True
    db.add(bill)
    db.commit()
    db.refresh(bill)
    return bill


def mark_printed(db: Session, bill_id: int):
    bill = get_bill(db, bill_id)
    if bill:
        bill.is_printed = 1
        db.commit()
        db.refresh(bill)
    return bill
'''

FILES["services/payment_service.py"] = '''\
from sqlalchemy.orm import Session
from sqlalchemy import func
from models.payment import Payment
from models.order import Order


def list_payments(db: Session, order_id=None, method=None, limit: int = 100):
    q = db.query(Payment)
    if order_id:
        q = q.filter(Payment.order_id == order_id)
    if method:
        q = q.filter(Payment.method == method)
    return q.order_by(Payment.id.desc()).limit(limit).all()


def list_for_order(db: Session, order_id: int):
    return db.query(Payment).filter(Payment.order_id == order_id).all()


def get_payment(db: Session, payment_id: int):
    return db.query(Payment).filter(Payment.id == payment_id).first()


def total_paid_for_order(db: Session, order_id: int) -> float:
    val = (db.query(func.coalesce(func.sum(Payment.amount), 0.0))
           .filter(Payment.order_id == order_id, Payment.status == "success")
           .scalar())
    return round(val or 0.0, 2)


def balance_due(db: Session, order_id: int) -> float:
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        return 0.0
    return round(order.total_amount - total_paid_for_order(db, order_id), 2)


def create_payment(db: Session, order_id: int, method: str, amount: float,
                   reference=None, notes=None, processed_by=None):
    method = (method or "cash").lower()
    if amount <= 0:
        raise ValueError("Amount must be greater than 0")

    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise ValueError("Order not found")

    already = total_paid_for_order(db, order_id)
    balance = round(order.total_amount - already, 2)
    if amount > balance + 0.01:
        raise ValueError(f"Payment exceeds balance due (Rs.{balance})")

    p = Payment(
        order_id=order_id, method=method, amount=round(amount, 2),
        reference=reference, notes=notes, processed_by=processed_by,
        status="success",
    )
    db.add(p)
    if abs(balance - amount) < 0.01:
        order.is_paid = True
    db.commit()
    db.refresh(p)
    return p


def refund_payment(db: Session, payment_id: int, amount=None, reason=None,
                   processed_by=None):
    original = get_payment(db, payment_id)
    if not original:
        raise ValueError("Payment not found")
    if original.status == "refunded":
        raise ValueError("Payment already refunded")

    refund_amount = amount if amount is not None else original.amount
    if refund_amount > original.amount:
        raise ValueError("Refund cannot exceed original amount")

    refund = Payment(
        order_id=original.order_id, method=original.method,
        amount=-round(refund_amount, 2),
        reference=f"REFUND of #{original.id}", notes=reason,
        processed_by=processed_by, status="refunded",
    )
    db.add(refund)
    original.status = "refunded"

    order = db.query(Order).filter(Order.id == original.order_id).first()
    if order:
        paid = total_paid_for_order(db, order.id)
        order.is_paid = abs(paid - order.total_amount) < 0.01
    db.commit()
    db.refresh(refund)
    return refund


def order_payment_summary(db: Session, order_id: int) -> dict:
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise ValueError("Order not found")
    payments = list_for_order(db, order_id)
    paid = sum(p.amount for p in payments if p.status == "success")
    return {
        "order_id": order_id,
        "order_total": round(order.total_amount, 2),
        "total_paid": round(paid, 2),
        "balance_due": round(order.total_amount - paid, 2),
        "is_paid": order.is_paid,
        "payments": payments,
    }


def payments_by_method(db: Session):
    rows = (db.query(Payment.method,
                     func.coalesce(func.sum(Payment.amount), 0.0).label("total"),
                     func.count(Payment.id).label("count"))
            .filter(Payment.status == "success")
            .group_by(Payment.method).all())
    return [{"method": m, "total": round(t, 2), "count": int(c)}
            for m, t, c in rows]
'''

FILES["services/dashboard_service.py"] = '''\
from sqlalchemy.orm import Session
from sqlalchemy import func
from models.order import Order
from models.bill import Bill
from models.menu_item import MenuItem
from models.customer import Customer


def get_stats(db: Session) -> dict:
    total_sales = db.query(func.coalesce(func.sum(Bill.total), 0.0)).scalar()
    return {
        "total_orders": db.query(Order).count(),
        "total_bills": db.query(Bill).count(),
        "total_items": db.query(MenuItem).count(),
        "total_customers": db.query(Customer).count(),
        "total_revenue": round(total_sales or 0.0, 2),
    }


def dashboard_summary(db: Session) -> dict:
    return get_stats(db)
'''

FILES["services/report_service.py"] = '''\
from datetime import datetime, date, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import func
from models.bill import Bill
from models.order import Order, OrderItem
from models.payment import Payment


def _range(start_date, end_date):
    if not end_date:
        end_date = date.today()
    if not start_date:
        start_date = end_date - timedelta(days=30)
    s = datetime.combine(start_date, datetime.min.time())
    e = datetime.combine(end_date, datetime.max.time())
    return s, e


def daily_sales(db: Session, start_date=None, end_date=None) -> dict:
    s, e = _range(start_date, end_date)
    bills = db.query(Bill).filter(Bill.created_at.between(s, e)).all()
    by_day = {}
    for b in bills:
        key = b.created_at.strftime("%Y-%m-%d")
        row = by_day.setdefault(key, {"date": key, "orders": 0, "items_sold": 0,
                                       "subtotal": 0.0, "tax": 0.0,
                                       "discount": 0.0, "total": 0.0})
        row["orders"] += 1
        row["subtotal"] += b.subtotal or 0.0
        row["tax"] += b.tax or 0.0
        row["discount"] += b.discount or 0.0
        row["total"] += b.total or 0.0

    order_ids = [b.order_id for b in bills]
    if order_ids:
        item_rows = (db.query(OrderItem.order_id,
                              func.coalesce(func.sum(OrderItem.quantity), 0))
                     .filter(OrderItem.order_id.in_(order_ids))
                     .group_by(OrderItem.order_id).all())
        qty_map = {oid: q for oid, q in item_rows}
        for b in bills:
            key = b.created_at.strftime("%Y-%m-%d")
            by_day[key]["items_sold"] += qty_map.get(b.order_id, 0)

    rows = [by_day[k] for k in sorted(by_day.keys())]
    for r in rows:
        for k in ("subtotal", "tax", "discount", "total"):
            r[k] = round(r[k], 2)

    return {
        "start_date": s.date(), "end_date": e.date(),
        "total_orders": sum(r["orders"] for r in rows),
        "total_items": sum(r["items_sold"] for r in rows),
        "total_subtotal": round(sum(r["subtotal"] for r in rows), 2),
        "total_tax": round(sum(r["tax"] for r in rows), 2),
        "total_discount": round(sum(r["discount"] for r in rows), 2),
        "total_revenue": round(sum(r["total"] for r in rows), 2),
        "rows": rows,
    }


def top_items(db: Session, start_date=None, end_date=None, limit=10):
    s, e = _range(start_date, end_date)
    rows = (db.query(OrderItem.menu_item_id, OrderItem.item_name,
                     func.coalesce(func.sum(OrderItem.quantity), 0).label("qty"),
                     func.coalesce(func.sum(OrderItem.subtotal), 0.0).label("rev"))
            .join(Order, Order.id == OrderItem.order_id)
            .filter(Order.created_at.between(s, e))
            .group_by(OrderItem.menu_item_id, OrderItem.item_name)
            .order_by(func.sum(OrderItem.quantity).desc())
            .limit(limit).all())
    return [{"menu_item_id": m, "item_name": n,
             "quantity_sold": int(q), "revenue": round(r, 2)}
            for m, n, q, r in rows]


def payment_breakdown(db: Session, start_date=None, end_date=None):
    s, e = _range(start_date, end_date)
    rows = (db.query(Payment.method,
                     func.count(Payment.id),
                     func.coalesce(func.sum(Payment.amount), 0.0))
            .filter(Payment.created_at.between(s, e), Payment.status == "success")
            .group_by(Payment.method).all())
    return [{"method": m, "count": int(c), "total": round(t, 2)}
            for m, c, t in rows]


def category_sales(db: Session, start_date=None, end_date=None):
    return []


def dashboard_summary(db: Session) -> dict:
    today = date.today()
    s = datetime.combine(today, datetime.min.time())
    e = datetime.combine(today, datetime.max.time())
    today_rev = (db.query(func.coalesce(func.sum(Bill.total), 0.0))
                 .filter(Bill.created_at.between(s, e)).scalar())
    today_ord = (db.query(func.count(Bill.id))
                 .filter(Bill.created_at.between(s, e)).scalar())
    total_rev = db.query(func.coalesce(func.sum(Bill.total), 0.0)).scalar()
    total_ord = db.query(func.count(Order.id)).scalar()
    return {
        "today_revenue": round(today_rev or 0.0, 2),
        "today_orders": int(today_ord or 0),
        "total_revenue": round(total_rev or 0.0, 2),
        "total_orders": int(total_ord or 0),
    }


def export_daily_sales_csv(db: Session, start_date=None, end_date=None) -> str:
    data = daily_sales(db, start_date, end_date)
    lines = ["date,orders,items_sold,subtotal,tax,discount,total"]
    for r in data["rows"]:
        lines.append(f'{r["date"]},{r["orders"]},{r["items_sold"]},'
                     f'{r["subtotal"]},{r["tax"]},{r["discount"]},{r["total"]}')
    lines.append(f'TOTAL,{data["total_orders"]},{data["total_items"]},'
                 f'{data["total_subtotal"]},{data["total_tax"]},'
                 f'{data["total_discount"]},{data["total_revenue"]}')
    return "\\n".join(lines)
'''


# ===========================================================================
# ROUTES
# ===========================================================================
FILES["routes/__init__.py"] = ""

FILES["routes/menu_routes.py"] = '''\
from fastapi import APIRouter, Depends, Request, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from config.database import get_db
from dependencies.auth import require_login, require_role
from services import menu_service, category_service
from schemas.menu import MenuItemCreate

router = APIRouter(prefix="/menu", tags=["menu"])
templates = Jinja2Templates(directory="templates")


@router.get("/", response_class=HTMLResponse)
def menu_page(request: Request, db: Session = Depends(get_db),
              user: dict = Depends(require_login)):
    items = menu_service.list_items(db)
    cats = category_service.list_categories(db)
    return templates.TemplateResponse("menu.html",
        {"request": request, "items": items, "categories": cats, "user": user})


@router.get("/api")
def api_list(db: Session = Depends(get_db)):
    return menu_service.list_items(db)


@router.post("/api", dependencies=[Depends(require_role("admin", "manager"))])
def api_create(payload: MenuItemCreate, db: Session = Depends(get_db)):
    return menu_service.create_item(db, payload.model_dump())


@router.put("/api/{item_id}", dependencies=[Depends(require_role("admin", "manager"))])
def api_update(item_id: int, payload: MenuItemCreate, db: Session = Depends(get_db)):
    item = menu_service.update_item(db, item_id, payload.model_dump())
    if not item:
        raise HTTPException(404, "Menu item not found")
    return item


@router.delete("/api/{item_id}", dependencies=[Depends(require_role("admin", "manager"))])
def api_delete(item_id: int, db: Session = Depends(get_db)):
    menu_service.delete_item(db, item_id)
    return {"ok": True}
'''

FILES["routes/category_routes.py"] = '''\
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from config.database import get_db
from dependencies.auth import require_login, require_role
from services import category_service
from schemas.category import CategoryCreate

router = APIRouter(prefix="/categories", tags=["categories"])
templates = Jinja2Templates(directory="templates")


@router.get("/", response_class=HTMLResponse)
def categories_page(request: Request, db: Session = Depends(get_db),
                    user: dict = Depends(require_login)):
    cats = category_service.list_categories(db)
    return templates.TemplateResponse("categories.html",
        {"request": request, "categories": cats, "user": user})


@router.get("/api")
def api_list(db: Session = Depends(get_db)):
    return category_service.list_categories(db)


@router.post("/api", dependencies=[Depends(require_role("admin", "manager"))])
def api_create(payload: CategoryCreate, db: Session = Depends(get_db)):
    return category_service.create_category(db, payload.name, payload.description or "")


@router.delete("/api/{cat_id}", dependencies=[Depends(require_role("admin", "manager"))])
def api_delete(cat_id: int, db: Session = Depends(get_db)):
    category_service.delete_category(db, cat_id)
    return {"ok": True}
'''

FILES["routes/customer_routes.py"] = '''\
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from config.database import get_db
from dependencies.auth import require_login, require_role
from services import customer_service
from schemas.customer import CustomerCreate

router = APIRouter(prefix="/customers", tags=["customers"])
templates = Jinja2Templates(directory="templates")


@router.get("/", response_class=HTMLResponse)
def customers_page(request: Request, db: Session = Depends(get_db),
                   user: dict = Depends(require_login)):
    customers = customer_service.list_customers(db)
    return templates.TemplateResponse("customers.html",
        {"request": request, "customers": customers, "user": user})


@router.get("/api")
def api_list(db: Session = Depends(get_db)):
    return customer_service.list_customers(db)


@router.post("/api", dependencies=[Depends(require_role("admin", "manager", "cashier"))])
def api_create(payload: CustomerCreate, db: Session = Depends(get_db)):
    return customer_service.create_customer(db, payload.model_dump())
'''

FILES["routes/order_routes.py"] = '''\
from fastapi import APIRouter, Depends, Request, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from config.database import get_db
from dependencies.auth import require_login
from services import order_service, menu_service, category_service
from schemas.order import OrderCreate

router = APIRouter(prefix="/orders", tags=["orders"])
templates = Jinja2Templates(directory="templates")


@router.get("/", response_class=HTMLResponse)
def orders_page(request: Request, db: Session = Depends(get_db),
                user: dict = Depends(require_login)):
    orders = order_service.list_orders(db)
    return templates.TemplateResponse("orders.html",
        {"request": request, "orders": orders, "user": user})


@router.get("/pos", response_class=HTMLResponse)
def pos_page(request: Request, db: Session = Depends(get_db),
             user: dict = Depends(require_login)):
    items = menu_service.list_items(db)
    cats = category_service.list_categories(db)
    return templates.TemplateResponse("pos.html",
        {"request": request, "items": items, "categories": cats, "user": user})


@router.get("/api")
def api_list(db: Session = Depends(get_db)):
    return order_service.list_orders(db)


@router.post("/api")
def api_create(payload: OrderCreate, db: Session = Depends(get_db),
               user: dict = Depends(require_login)):
    items = [it.model_dump() for it in payload.items]
    return order_service.create_order(db, payload.customer_id, items,
                                       table_id=payload.table_id,
                                       order_type=payload.order_type,
                                       created_by=user.get("id"))


@router.get("/api/{order_id}")
def api_get(order_id: int, db: Session = Depends(get_db)):
    o = order_service.get_order(db, order_id)
    if not o:
        raise HTTPException(404, "Order not found")
    return o
'''

FILES["routes/bill_routes.py"] = '''\
from fastapi import APIRouter, Depends, Request, HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from config.database import get_db
from dependencies.auth import require_login
from services import billing_service, order_service
from models.restaurant import Restaurant
from schemas.bill import BillCreate
from utils.receipt import format_receipt_80

router = APIRouter(prefix="/bills", tags=["bills"])
templates = Jinja2Templates(directory="templates")


@router.get("/", response_class=HTMLResponse)
def bills_page(request: Request, db: Session = Depends(get_db),
               user: dict = Depends(require_login)):
    bills = billing_service.list_bills(db)
    return templates.TemplateResponse("bills.html",
        {"request": request, "bills": bills, "user": user})


@router.get("/api")
def api_list(db: Session = Depends(get_db)):
    return billing_service.list_bills(db)


@router.post("/api")
def api_create(payload: BillCreate, db: Session = Depends(get_db)):
    try:
        return billing_service.create_bill(db, payload.order_id,
                                            payload.discount, payload.payment_method)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/receipt/{bill_id}", response_class=PlainTextResponse)
def print_receipt(bill_id: int, db: Session = Depends(get_db),
                  user: dict = Depends(require_login)):
    bill = billing_service.get_bill(db, bill_id)
    if not bill:
        raise HTTPException(404, "Bill not found")
    order = order_service.get_order(db, bill.order_id)
    restaurant = db.query(Restaurant).first()
    text = format_receipt_80(order, bill, restaurant)
    billing_service.mark_printed(db, bill_id)
    return PlainTextResponse(text, media_type="text/plain")
'''

FILES["routes/payment_routes.py"] = '''\
from fastapi import APIRouter, Depends, Request, HTTPException, Query
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from config.database import get_db
from dependencies.auth import require_login, require_role
from services import payment_service
from schemas.payment import PaymentCreate, RefundCreate

router = APIRouter(prefix="/payments", tags=["payments"])
templates = Jinja2Templates(directory="templates")


@router.get("/", response_class=HTMLResponse)
def payments_page(request: Request, db: Session = Depends(get_db),
                  user: dict = Depends(require_login)):
    payments = payment_service.list_payments(db, limit=100)
    by_method = payment_service.payments_by_method(db)
    return templates.TemplateResponse("payments.html",
        {"request": request, "payments": payments, "by_method": by_method, "user": user})


@router.get("/api")
def api_list(order_id: int | None = None, method: str | None = None,
             db: Session = Depends(get_db)):
    return payment_service.list_payments(db, order_id=order_id, method=method)


@router.get("/api/order/{order_id}/summary")
def api_summary(order_id: int, db: Session = Depends(get_db)):
    try:
        return payment_service.order_payment_summary(db, order_id)
    except ValueError as e:
        raise HTTPException(404, str(e))


@router.get("/api/by-method")
def api_by_method(db: Session = Depends(get_db)):
    return payment_service.payments_by_method(db)


@router.post("/api", dependencies=[Depends(require_role("admin", "manager", "cashier"))])
def api_create(payload: PaymentCreate, db: Session = Depends(get_db),
               user: dict = Depends(require_login)):
    try:
        return payment_service.create_payment(db, payload.order_id, payload.method,
                                               payload.amount, payload.reference,
                                               payload.notes, user.get("id"))
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/api/{payment_id}/refund",
             dependencies=[Depends(require_role("admin", "manager"))])
def api_refund(payment_id: int, payload: RefundCreate,
               db: Session = Depends(get_db), user: dict = Depends(require_login)):
    try:
        return payment_service.refund_payment(db, payment_id, payload.amount,
                                               payload.reason, user.get("id"))
    except ValueError as e:
        raise HTTPException(400, str(e))
'''

FILES["routes/table_routes.py"] = '''\
from fastapi import APIRouter, Depends, Request, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from config.database import get_db
from dependencies.auth import require_login, require_role
from services import table_service
from schemas.table import DiningTableCreate, DiningTableUpdate, TableStatusUpdate

router = APIRouter(prefix="/tables", tags=["tables"])
templates = Jinja2Templates(directory="templates")


@router.get("/", response_class=HTMLResponse)
def tables_page(request: Request, db: Session = Depends(get_db),
                user: dict = Depends(require_login)):
    tables = table_service.list_tables(db)
    return templates.TemplateResponse("tables.html",
        {"request": request, "tables": tables, "user": user})


@router.get("/api")
def api_list(db: Session = Depends(get_db)):
    return table_service.list_tables(db)


@router.get("/api/available")
def api_available(db: Session = Depends(get_db)):
    return table_service.list_available(db)


@router.post("/api", dependencies=[Depends(require_role("admin", "manager"))])
def api_create(payload: DiningTableCreate, db: Session = Depends(get_db)):
    try:
        return table_service.create_table(db, payload.model_dump())
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.put("/api/{table_id}", dependencies=[Depends(require_role("admin", "manager"))])
def api_update(table_id: int, payload: DiningTableUpdate, db: Session = Depends(get_db)):
    t = table_service.update_table(db, table_id, payload.model_dump(exclude_unset=True))
    if not t:
        raise HTTPException(404, "Table not found")
    return t


@router.patch("/api/{table_id}/status",
              dependencies=[Depends(require_role("admin", "manager", "cashier"))])
def api_set_status(table_id: int, payload: TableStatusUpdate, db: Session = Depends(get_db)):
    try:
        t = table_service.set_status(db, table_id, payload.status)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not t:
        raise HTTPException(404, "Table not found")
    return t


@router.delete("/api/{table_id}", dependencies=[Depends(require_role("admin"))])
def api_delete(table_id: int, db: Session = Depends(get_db)):
    table_service.delete_table(db, table_id)
    return {"ok": True}
'''

FILES["routes/inventory_routes.py"] = '''\
from fastapi import APIRouter, Depends, Request, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from config.database import get_db
from dependencies.auth import require_login, require_role
from services import inventory_service
from schemas.inventory import (InventoryItemCreate, InventoryItemUpdate,
                                StockMovementCreate)

router = APIRouter(prefix="/inventory", tags=["inventory"])
templates = Jinja2Templates(directory="templates")


@router.get("/", response_class=HTMLResponse)
def inventory_page(request: Request, db: Session = Depends(get_db),
                   user: dict = Depends(require_login)):
    items = inventory_service.list_items(db)
    low = inventory_service.low_stock_items(db)
    return templates.TemplateResponse("inventory.html",
        {"request": request, "items": items, "low_stock": low, "user": user})


@router.get("/api/items")
def api_items(low_stock_only: bool = False, db: Session = Depends(get_db)):
    if low_stock_only:
        return inventory_service.low_stock_items(db)
    return inventory_service.list_items(db)


@router.post("/api/items", dependencies=[Depends(require_role("admin", "manager"))])
def api_create(payload: InventoryItemCreate, db: Session = Depends(get_db)):
    try:
        return inventory_service.create_item(db, payload.model_dump())
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.put("/api/items/{item_id}", dependencies=[Depends(require_role("admin", "manager"))])
def api_update(item_id: int, payload: InventoryItemUpdate, db: Session = Depends(get_db)):
    item = inventory_service.update_item(db, item_id, payload.model_dump(exclude_unset=True))
    if not item:
        raise HTTPException(404, "Item not found")
    return item


@router.delete("/api/items/{item_id}", dependencies=[Depends(require_role("admin"))])
def api_delete(item_id: int, db: Session = Depends(get_db)):
    inventory_service.delete_item(db, item_id)
    return {"ok": True}


@router.get("/api/movements")
def api_movements(inventory_item_id: int | None = None, movement_type: str | None = None,
                  limit: int = 100, db: Session = Depends(get_db)):
    return inventory_service.list_movements(db, inventory_item_id, movement_type, limit)


@router.post("/api/movements",
             dependencies=[Depends(require_role("admin", "manager", "cashier"))])
def api_movement(payload: StockMovementCreate, db: Session = Depends(get_db)):
    try:
        return inventory_service.record_movement(db, payload.inventory_item_id,
                                                   payload.movement_type, payload.quantity,
                                                   payload.reason, payload.reference)
    except ValueError as e:
        raise HTTPException(400, str(e))
'''

FILES["routes/dashboard_routes.py"] = '''\
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from config.database import get_db
from dependencies.auth import require_login
from services import dashboard_service

router = APIRouter(tags=["dashboard"])
templates = Jinja2Templates(directory="templates")


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(request: Request, db: Session = Depends(get_db),
                   user: dict = Depends(require_login)):
    stats = dashboard_service.get_stats(db)
    return templates.TemplateResponse("dashboard.html",
        {"request": request, "stats": stats, "user": user})


@router.get("/api/dashboard/stats")
def api_stats(db: Session = Depends(get_db)):
    return dashboard_service.get_stats(db)
'''

FILES["routes/report_routes.py"] = '''\
from fastapi import APIRouter, Depends, Request, Query
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from config.database import get_db
from dependencies.auth import require_login
from services import report_service

router = APIRouter(prefix="/reports", tags=["reports"])
templates = Jinja2Templates(directory="templates")


@router.get("/", response_class=HTMLResponse)
def reports_page(request: Request, db: Session = Depends(get_db),
                 user: dict = Depends(require_login)):
    daily = report_service.daily_sales(db)
    top = report_service.top_items(db)
    payments = report_service.payment_breakdown(db)
    summary = report_service.dashboard_summary(db)
    return templates.TemplateResponse("reports.html",
        {"request": request, "daily": daily, "top_items": top,
         "payments": payments, "summary": summary, "user": user})


@router.get("/api/summary")
def api_summary(db: Session = Depends(get_db)):
    return report_service.dashboard_summary(db)


@router.get("/api/daily-sales")
def api_daily(db: Session = Depends(get_db)):
    return report_service.daily_sales(db)


@router.get("/api/top-items")
def api_top(limit: int = 10, db: Session = Depends(get_db)):
    return report_service.top_items(db, limit=limit)


@router.get("/api/payment-breakdown")
def api_payments(db: Session = Depends(get_db)):
    return report_service.payment_breakdown(db)


@router.get("/export/daily-sales.csv", response_class=PlainTextResponse)
def export_csv(db: Session = Depends(get_db), user: dict = Depends(require_login)):
    csv_data = report_service.export_daily_sales_csv(db)
    return PlainTextResponse(csv_data, media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="daily_sales.csv"'})
'''

FILES["routes/settings_routes.py"] = '''\
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from config.database import get_db
from dependencies.auth import require_login, require_role
from models.restaurant import Restaurant
from schemas.settings import RestaurantSettings

router = APIRouter(prefix="/settings", tags=["settings"])
templates = Jinja2Templates(directory="templates")


@router.get("/", response_class=HTMLResponse)
def settings_page(request: Request, db: Session = Depends(get_db),
                  user: dict = Depends(require_login)):
    r = db.query(Restaurant).first()
    return templates.TemplateResponse("settings.html",
        {"request": request, "restaurant": r, "user": user})


@router.get("/api")
def api_get(db: Session = Depends(get_db)):
    return db.query(Restaurant).first()


@router.put("/api", dependencies=[Depends(require_role("admin", "manager"))])
def api_update(payload: RestaurantSettings, db: Session = Depends(get_db)):
    r = db.query(Restaurant).first()
    if not r:
        r = Restaurant()
        db.add(r)
    for k, v in payload.model_dump().items():
        setattr(r, k, v)
    db.commit()
    db.refresh(r)
    return r
'''


# ===========================================================================
# Write everything
# ===========================================================================
def main():
    print("=" * 60)
    print(f"Rebuilding all files in {ROOT}")
    print("=" * 60)

    written = 0
    for rel, content in FILES.items():
        p = ROOT / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
        written += 1
        print(f"  wrote {rel:<45} ({len(content)} bytes)")

    print()
    print(f"Done. Wrote {written} files.")
    print()
    print("Next: python main.py")


if __name__ == "__main__":
    main()