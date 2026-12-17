"""Роутинг всего проекта."""

from fastapi import APIRouter

from app.api.health import router as health
from app.api.moderation.router import router as moderation

router = APIRouter()

router.include_router(moderation)
router.include_router(health)
