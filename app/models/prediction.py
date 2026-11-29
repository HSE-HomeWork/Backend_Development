"""Выход из БД свой кайф."""

from pydantic import BaseModel, Field


class PredictionData(BaseModel):
    """Признаки объявления для модерации."""

    is_verified: bool
    images_qty: int = Field(ge=0)
