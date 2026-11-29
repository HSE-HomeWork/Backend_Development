"""тут ошибочки...спасибочки."""

from typing import ClassVar


class DatabaseError(Exception):
    """Базовое исключение слоя БД."""

    info: ClassVar[str] = "Ошибка базы данных"

    def __init__(self) -> None:
        """Переопределяем инициализацию, добавляя читаемость."""
        super().__init__(self.info)


class RecordCreationError(DatabaseError):
    """Никак не удалось создать запись."""

    info: ClassVar[str] = "Ошибка во время создании записи"


class RecordNotFoundError(DatabaseError):
    """Что-то не найдено."""

    info: ClassVar[str] = "Запись не найдена"


class RecordRequirementNotFoundError(DatabaseError):
    """Зависимой записи нет."""

    info: ClassVar[str] = "Зависимая запись не найдена"
