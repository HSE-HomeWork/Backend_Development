"""Модельки для работы над юзерами."""

from datetime import datetime

from pydantic import BaseModel, Field

from app.models.constants import MAX_NAME_LENGTH


class UserCreateModel(BaseModel):
    """Модель под создание."""

    first_name: str = Field(
        min_length=1, max_length=MAX_NAME_LENGTH
    )
    last_name: str = Field(
        min_length=1, max_length=MAX_NAME_LENGTH
    )


class UserModel(UserCreateModel):
    """Базовый пользователь."""

    id: int
    is_verified: bool
    violations_qty: int = Field(ge=0)
    created_at: datetime
