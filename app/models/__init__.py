"""День за днём я бурю.
Работа такая.
Мы бурим - и деревня растёт.
А старейшина в награду выдаёт нам на ужин
по котлете из крото-свинины.
Получается, я бурю ради котлет?
Нет….
"""  # noqa: D205, RUF002

from app.models.announcements import (
    AnnouncementCreateModel,
    AnnouncementModel,
)
from app.models.constants import MAX_NAME_LENGTH
from app.models.prediction import (
    PredictionData,
)
from app.models.tasks import TaskDataResponse, TaskRequestEvent
from app.models.user import UserCreateModel, UserModel

__all__ = (
    "MAX_NAME_LENGTH",
    "AnnouncementCreateModel",
    "AnnouncementModel",
    "PredictionData",
    "TaskDataResponse",
    "TaskRequestEvent",
    "UserCreateModel",
    "UserModel",
)
