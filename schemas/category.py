from typing import Optional
from pydantic import BaseModel, ConfigDict


class CategoryCreate(BaseModel):
    name: str
    description: Optional[str] = None


class CategoryOut(CategoryCreate):
    id: int
    model_config = ConfigDict(from_attributes=True)
