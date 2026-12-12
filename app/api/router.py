"""Роутинг всего проекта."""

from fastapi import APIRouter

from app.api.moderation.router import router as moderation

router = APIRouter()

router.include_router(moderation)
