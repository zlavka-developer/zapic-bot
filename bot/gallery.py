"""Картинки мастера: фото работ (хранятся в базе) и готовая картинка для сторис (живёт полчаса в памяти)."""

from __future__ import annotations

import secrets
import time

from yarl import URL

from .config import Settings
from .db import Booking, Database

MAX_PHOTOS = 24
MAX_PHOTO_BYTES = 700 * 1024      # приложение само уменьшает фото перед отправкой
MAX_STORY_BYTES = 3 * 1024 * 1024
STORY_SECONDS = 30 * 60           # Telegram забирает картинку сразу, запас — на медленный интернет
MAX_STORIES = 20


def is_jpeg(data: bytes) -> bool:
    return data[:3] == b"\xff\xd8\xff"


def new_name() -> str:
    return secrets.token_urlsafe(12)


def photo_path(name: str) -> str:
    return f"/photo/{name}.jpg"


def public_url(settings: Settings, path: str) -> str | None:
    """Адрес картинки в интернете; None — мини-приложение не подключено."""
    return str(URL(settings.webapp_url).origin().with_path(path)) if settings.webapp_url else None


async def wanted_photo(db: Database, settings: Settings, booking: Booking) -> str | None:
    """Ссылка на работу, которую клиент выбрал кнопкой «Хочу так же»."""
    if not booking.photo_id:
        return None
    name = next((p["name"] for p in await db.photos(booking.salon_id) if p["id"] == booking.photo_id), None)
    return public_url(settings, photo_path(name)) if name else None


class Stories:
    """Картинки для сторис: нужны только на время публикации, поэтому не в базе."""

    def __init__(self) -> None:
        self._items: dict[str, tuple[float, bytes]] = {}

    def add(self, data: bytes) -> str:
        now = time.monotonic()
        self._items = {k: v for k, v in self._items.items() if v[0] > now}
        while len(self._items) >= MAX_STORIES:   # самая старая — первая
            self._items.pop(next(iter(self._items)))
        name = new_name()
        self._items[name] = (now + STORY_SECONDS, data)
        return name

    def get(self, name: str) -> bytes | None:
        until, data = self._items.get(name, (0.0, None))
        return data if until > time.monotonic() else None
