from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=1, max_length=128)
    confirm_password: Optional[str] = Field(default=None, min_length=1, max_length=128)
    full_name: Optional[str] = Field(default=None, max_length=100)
    phone: Optional[str] = Field(default=None, max_length=20)
    restaurant_name: Optional[str] = Field(default=None, max_length=100)
    restaurant_address: Optional[str] = Field(default=None, max_length=255)
    role: Optional[str] = "owner"
    model_config = ConfigDict(from_attributes=True)


class UserLogin(BaseModel):
    username: Optional[str] = None
    email: Optional[str] = None
    password: str = Field(..., min_length=1, max_length=128)
    remember_me: Optional[bool] = False
    tenant_id: Optional[str] = None
    restaurant_id: Optional[int] = None
    model_config = ConfigDict(from_attributes=True)


class UserOut(BaseModel):
    id: int
    tenant_id: str = "default"
    restaurant_id: Optional[int] = None
    username: str
    email: str
    full_name: Optional[str] = None
    phone: Optional[str] = None
    role: str = "owner"
    is_admin: bool = False
    is_super_admin: bool = False
    is_active: bool = True
    is_verified: bool = True
    setup_completed: Optional[bool] = None
    model_config = ConfigDict(from_attributes=True)


class Token(BaseModel):
    access_token: str
    refresh_token: Optional[str] = None
    token_type: str = "bearer"
    user: Optional[UserOut] = None
    model_config = ConfigDict(from_attributes=True)


class RefreshTokenRequest(BaseModel):
    refresh_token: Optional[str] = Field(default=None, min_length=10)
    tenant_id: Optional[str] = None
    restaurant_id: Optional[int] = None


class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=120)


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=10)
    password: str = Field(..., min_length=6, max_length=128)
    confirm_password: str = Field(..., min_length=6, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=6, max_length=128)
    confirm_password: str = Field(..., min_length=6, max_length=128)


class VerifyAccountRequest(BaseModel):
    token: str = Field(..., min_length=10)


class StaffCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: str = Field(..., min_length=5, max_length=120)
    password: Optional[str] = Field(default=None, min_length=6, max_length=128)
    password_hash: Optional[str] = Field(default=None, min_length=20, max_length=512)
    full_name: Optional[str] = Field(default=None, max_length=100)
    phone: Optional[str] = Field(default=None, max_length=20)
    role: str = "cashier"


class StaffUpdate(BaseModel):
    role: Optional[str] = None
    is_active: Optional[bool] = None
    full_name: Optional[str] = Field(default=None, max_length=100)
