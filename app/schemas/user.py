import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.enums import UserDomain, UserEnv


class UserCreateRequest(BaseModel):
    login: EmailStr
    password: str = Field(min_length=4, max_length=255)
    project_id: uuid.UUID
    env: UserEnv
    domain: UserDomain


class UserResponse(BaseModel):
    id: uuid.UUID
    created_at: datetime
    login: EmailStr
    project_id: uuid.UUID
    env: UserEnv
    domain: UserDomain
    locktime: datetime | None

    model_config = ConfigDict(from_attributes=True)
