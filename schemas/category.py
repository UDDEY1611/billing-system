from pydantic import BaseModel


class CategoryCreate(BaseModel):
    name: str
    description: str | None = None


class CategoryOut(CategoryCreate):
    id: int

    class Config:
        from_attributes = True
