"""Общие фикстуры для тестирования."""

pytest_plugins = (
    "tests.fixtures.database",
    "tests.fixtures.repositories",
    "tests.fixtures.data",
    "tests.fixtures.client",
)
