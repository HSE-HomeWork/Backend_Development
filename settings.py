"""Переменные окружения."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Тут можно поиграться конфигурацией приложения."""

    postgres_host: str
    postgres_port: int
    postgres_db: str
    postgres_user: str
    postgres_password: str

    # Kafka
    kafka_bootstrap: str = "localhost:9092"
    kafka_consumer_group: str = "moderation-worker"
    kafka_client_id: str = "moderation-worker"

    model_config = SettingsConfigDict(
        env_file=".env",
        frozen=True,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Возвращает готовый экземпляр настроек."""
    return Settings()  # pyright: ignore[reportCallIssue]
