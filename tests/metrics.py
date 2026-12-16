"""Снимки метрик до и после операции."""

from prometheus_client import REGISTRY


def sample(name: str, **labels: str) -> float:
    """Новый ряд появляется при первом обращении."""
    return REGISTRY.get_sample_value(name, labels) or 0
