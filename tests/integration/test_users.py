"""Интеграционные тесты пользователей."""

import pytest

from app.models import UserCreateModel
from app.repository.exceptions import RecordNotFoundError
from app.repository.users import UserRepository


@pytest.mark.integration
async def test_create_user(
    user_repository: UserRepository,
    user_data: UserCreateModel,
) -> None:
    """Проверяет создание пользователя."""
    result = await user_repository.create(user_data)

    assert result.id > 0
    assert (
        result.model_dump(
            include={"first_name", "last_name"},
        )
        == user_data.model_dump()
    )
    assert result.is_verified is False
    assert result.violations_qty == 0

    stored_user = await user_repository.read_by_id(result.id)

    assert stored_user == result


@pytest.mark.integration
async def test_user_not_found(
    user_repository: UserRepository,
) -> None:
    """Проверяет отсутствие пользователя."""
    with pytest.raises(RecordNotFoundError):
        await user_repository.read_by_id(999)


@pytest.mark.integration
async def test_unique_user_ids(
    user_repository: UserRepository,
    user_data: UserCreateModel,
) -> None:
    """Проверяет уникальность идентификаторов."""
    first_user = await user_repository.create(user_data)
    second_user = await user_repository.create(user_data)

    assert first_user.id != second_user.id
