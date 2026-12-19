"""Переменные окружения."""

from functools import lru_cache
from typing import Self

from pydantic import (
    Field,
    NonNegativeInt,
    PositiveFloat,
    PositiveInt,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Тут можно поиграться конфигурацией приложения."""

    postgres_host: str
    postgres_port: int
    postgres_db: str
    postgres_user: str
    postgres_password: str

    model_delay_min_s: float = Field(default=0.1, ge=0)
    model_delay_max_s: float = Field(default=6, ge=0)
    model_failure_rate: float = Field(default=0, ge=0, le=1)
    model_timeout_s: PositiveFloat = 3

    model_max_concurrency: NonNegativeInt = 32
    model_queue_timeout_s: PositiveFloat = 0.05

    # Kafka
    kafka_bootstrap: str = "localhost:9092"
    kafka_consumer_group: str = "moderation-worker"
    kafka_client_id: str = "moderation-worker"

    worker_metrics_port: PositiveInt = 8001

    # Redis
    redis_host: str = "localhost"
    redis_port: PositiveInt = 6379
    redis_min_connections: NonNegativeInt = 1
    redis_max_connections: PositiveInt = 10
    # Пять минут покрывают повторные запросы при просмотре
    # объявления. Невостребованные ключи удалятся сами.
    redis_ttl_seconds: PositiveInt = 300

    model_config = SettingsConfigDict(
        env_file=".env",
        frozen=True,
        allow_inf_nan=False,
        extra="ignore",
    )

    @model_validator(mode="after")
    def check_delays(self) -> Self:
        """Проверяет границы задержки модели."""
        if self.model_delay_min_s > self.model_delay_max_s:
            msg = "MODEL_DELAY_MIN_S > MODEL_DELAY_MAX_S"
            raise ValueError(msg)
        return self


@lru_cache
def get_settings() -> Settings:
    """Возвращает готовый экземпляр настроек."""
    return Settings()  # pyright: ignore[reportCallIssue]
