"""Моделька для работы над объявлениями."""

from datetime import datetime

from pydantic import BaseModel, Field


class AnnouncementCreateModel(BaseModel):
    """Под создание."""

    user_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=120)
    description: str
    category: int
    images_qty: int = Field(ge=0)


class AnnouncementModel(AnnouncementCreateModel):
    """Базовое объявление."""

    id: int
    created_at: datetime
