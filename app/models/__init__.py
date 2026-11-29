"""День за днём я бурю.
Работа такая.
Мы бурим - и деревня растёт.
А старейшина в награду выдаёт нам на ужин
по котлете из крото-свинины.
Получается, я бурю ради котлет?
Нет….
"""  # noqa: D205, RUF002

from models.announcements import (
    AnnouncementCreateModel,
    AnnouncementModel,
)
from models.constants import MAX_NAME_LENGTH
from models.prediction import (
    PredictionData,
)
from models.user import UserCreateModel, UserModel

__all__ = (
    "MAX_NAME_LENGTH",
    "AnnouncementCreateModel",
    "AnnouncementModel",
    "PredictionData",
    "UserCreateModel",
    "UserModel",
)
