from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, SecretStr

Role = Literal["hr_admin", "sys_admin"]
Email = Annotated[EmailStr, AfterValidator(str.lower)]


class Login(BaseModel):
    email: Email
    password: SecretStr = Field(min_length=1, max_length=1024)


class AdminCreate(Login):
    password: SecretStr = Field(min_length=12, max_length=1024)
    full_name: str = Field(min_length=1, max_length=200)
    role: Role


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    email: str
    full_name: str
    role: Role
    is_active: bool


class Refresh(BaseModel):
    refresh_token: str = Field(max_length=4096)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
