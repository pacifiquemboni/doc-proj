from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class CreateUser(BaseModel):
    name: str
    email: str


class UserResponse(BaseModel):
    id: UUID
    name: str
    email: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
