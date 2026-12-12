"""Внутренние модели приложения."""

from app.models.announcements import (
    AnnouncementCreateModel,
    AnnouncementModel,
)
from app.models.constants import MAX_NAME_LENGTH
from app.models.prediction import (
    PredictionData,
)
from app.models.user import UserCreateModel, UserModel

__all__ = (
    "MAX_NAME_LENGTH",
    "AnnouncementCreateModel",
    "AnnouncementModel",
    "PredictionData",
    "UserCreateModel",
    "UserModel",
)
