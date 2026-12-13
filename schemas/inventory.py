from datetime import datetime
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


class InventoryItemCreate(BaseModel):
    name: str
    unit: str = "pcs"
    quantity: Decimal = Field(default=Decimal("0.000"), ge=0, max_digits=14, decimal_places=3)
    reorder_level: Decimal = Field(default=Decimal("0.000"), ge=0, max_digits=14, decimal_places=3)
    cost_per_unit: Decimal = Field(default=Decimal("0.0000"), ge=0, max_digits=14, decimal_places=4)
    supplier: Optional[str] = None
    menu_item_id: Optional[int] = None


class InventoryItemUpdate(BaseModel):
    name: Optional[str] = None
    unit: Optional[str] = None
    quantity: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=3)
    reorder_level: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=3)
    cost_per_unit: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=4)
    supplier: Optional[str] = None
    menu_item_id: Optional[int] = None


class InventoryItemOut(BaseModel):
    id: int
    name: str
    unit: str
    quantity: Decimal
    reorder_level: Decimal
    cost_per_unit: Decimal
    supplier: Optional[str] = None
    menu_item_id: Optional[int] = None
    model_config = ConfigDict(from_attributes=True)


class StockMovementCreate(BaseModel):
    inventory_item_id: int
    movement_type: str
    quantity: Decimal = Field(..., ge=0, max_digits=14, decimal_places=3)
    reason: Optional[str] = None
    reference: Optional[str] = None


class StockMovementOut(BaseModel):
    id: int
    inventory_item_id: int
    movement_type: str
    quantity: Decimal = Field(..., ge=0, max_digits=14, decimal_places=3)
    reason: Optional[str] = None
    reference: Optional[str] = None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class RecipeIngredientCreate(BaseModel):
    menu_item_id: int
    inventory_item_id: int
    quantity: Decimal = Field(..., gt=0, max_digits=14, decimal_places=3)


class SupplierCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None


class SupplierUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    phone: Optional[str] = Field(default=None, max_length=20)
    email: Optional[str] = Field(default=None, max_length=120)
    address: Optional[str] = Field(default=None, max_length=255)
    is_active: Optional[bool] = None


class PurchaseCreate(BaseModel):
    supplier_id: Optional[int] = None
    inventory_item_id: int = Field(..., gt=0)
    quantity: Decimal = Field(..., gt=0, max_digits=14, decimal_places=3)
    unit_cost: Decimal = Field(..., ge=0, max_digits=14, decimal_places=4)
    amount_paid: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=14, decimal_places=2)
    payment_method: Optional[str] = Field(default=None, max_length=20)
    reference: Optional[str] = Field(default=None, max_length=100)
    idempotency_key: Optional[str] = Field(default=None, max_length=80)
    purchase_date: Optional[datetime] = None

    @field_validator("payment_method")
    @classmethod
    def validate_payment_method(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        method = value.strip().lower()
        if method not in {"cash", "upi", "card", "credit"}:
            raise ValueError("Invalid payment method")
        return method


class ExpenseCreate(BaseModel):
    category: str = Field(..., min_length=1, max_length=80)
    description: Optional[str] = Field(default=None, max_length=255)
    amount: Decimal = Field(..., gt=0, max_digits=14, decimal_places=2)
    payment_method: str = Field(default="cash", max_length=20)
    expense_date: Optional[datetime] = None

    @field_validator("payment_method")
    @classmethod
    def validate_payment_method(cls, value: str) -> str:
        method = value.strip().lower()
        if method not in {"cash", "upi", "card", "bank_transfer"}:
            raise ValueError("Invalid payment method")
        return method


class ExpenseUpdate(BaseModel):
    category: Optional[str] = Field(default=None, min_length=1, max_length=80)
    description: Optional[str] = Field(default=None, max_length=255)
    amount: Optional[Decimal] = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    payment_method: Optional[str] = Field(default=None, max_length=20)
    expense_date: Optional[datetime] = None

    @field_validator("payment_method")
    @classmethod
    def validate_payment_method(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        method = value.strip().lower()
        if method not in {"cash", "upi", "card", "bank_transfer"}:
            raise ValueError("Invalid payment method")
        return method
