"""Фикстуры тестовых данных."""

import pytest
import pytest_asyncio

from app.models import AnnouncementCreateModel, UserCreateModel
from app.repository.users import UserRepository


@pytest.fixture
def user_data() -> UserCreateModel:
    """Данные нового пользователя."""
    return UserCreateModel(
        first_name="Ivan",
        last_name="Ivanov",
    )


@pytest_asyncio.fixture
async def announcement_data(
    user_repository: UserRepository,
    user_data: UserCreateModel,
) -> AnnouncementCreateModel:
    """Данные нового объявления."""
    user = await user_repository.create(user_data)

    return AnnouncementCreateModel(
        user_id=user.id,
        name="Phone",
        description="Test announcement",
        category=1,
        images_qty=3,
    )
