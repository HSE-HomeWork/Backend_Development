"""Создаёт набор объявлений для k6, не затрагивая старые."""

import asyncio
import json
from pathlib import Path

from app.db.connection_pq import workers_postgres_pool

ITEMS = Path("load/items.json")
SEED = """
    WITH seller AS (
        INSERT INTO users (first_name, last_name)
        VALUES ('Test', 'k6')
        RETURNING id
    )
    INSERT INTO announcements
        (user_id, name, category, images_qty)
    SELECT id, 'k6-' || n, 1, n % 5
    FROM seller CROSS JOIN generate_series(1, 1000) AS n
    RETURNING id
"""


async def seed() -> list[int]:
    """Возвращает выданные PostgreSQL идентификаторы."""
    async with workers_postgres_pool() as pool:
        return [row["id"] for row in await pool.fetch(SEED)]


if __name__ == "__main__":
    ITEMS.write_text(
        json.dumps(asyncio.run(seed())), encoding="utf-8"
    )
