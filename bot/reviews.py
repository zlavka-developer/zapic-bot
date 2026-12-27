"""Отзывы: какие показывать клиентам и мастеру.

Клиентам видны только оценки 4–5 с текстом, мастеру — все. В демо каждый тестер видит
свои отзывы и несколько примеров, чужие тестовые отзывы не показываются.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from .config import Settings
from .db import Database, Review
from .i18n import _
from .salon import Salon


@dataclass(frozen=True)
class ReviewList:
    items: list[Review]
    count: int      # сколько всего оценок
    avg: float      # средняя оценка


def demo_samples(salon: Salon, today: date) -> list[Review]:
    """Примеры отзывов для демо — чтобы раздел не был пустым."""
    samples = [
        (_("Мария"), 5, _("Очень аккуратный маникюр, покрытие держится уже три недели. Записываюсь снова!"),
         "mani_gel", 6),
        (_("Екатерина"), 5, _("Брови — идеально, форму подобрали с первого раза. Спасибо!"), "brows", 11),
        (_("Ольга"), 4, _("Удобно, что записалась в Telegram за минуту и пришло напоминание. Педикюр отличный."),
         "pedi", 17),
    ]
    result = []
    for name, rating, text, service_id, ago in samples:
        service = salon.service(service_id)
        day = (today - timedelta(days=ago)).isoformat()
        result.append(Review(booking_id=0, user_id=0, client_name=name, rating=rating, text=text, created_at=day,
                             day=day, service_title=service.title if service else ""))
    return result


def _merge(own: list[Review], own_stats: tuple[int, float], samples: list[Review]) -> tuple[list[Review], int, float]:
    count = own_stats[0] + len(samples)
    total = own_stats[0] * own_stats[1] + sum(r.rating for r in samples)
    return own + samples, count, (total / count if count else 0.0)


async def for_clients(db: Database, settings: Settings, salon: Salon, uid: int, today: date, limit: int = 8) -> ReviewList:
    if settings.demo_mode and not settings.is_admin(uid):
        own = [r for r in await db.reviews(where="r.user_id=?", params=(uid,), limit=limit) if r.is_public]
        items, count, avg = _merge(own, await db.review_stats(uid), demo_samples(salon, today))
        return ReviewList(items[:limit], count, avg)
    items = await db.reviews(where="r.rating>=4 AND COALESCE(r.text, '')<>''", limit=limit,
                             salon_id=settings.salon_id)
    count, avg = await db.review_stats(salon_id=settings.salon_id)
    return ReviewList(items, count, avg)


async def for_master(db: Database, settings: Settings, salon: Salon, uid: int, today: date, limit: int = 12) -> ReviewList:
    if settings.demo_mode and not settings.is_admin(uid):
        own = await db.reviews(where="r.user_id=?", params=(uid,), limit=limit)
        items, count, avg = _merge(own, await db.review_stats(uid), demo_samples(salon, today))
        return ReviewList(items[:limit], count, avg)
    count, avg = await db.review_stats(salon_id=settings.salon_id)
    return ReviewList(await db.reviews(limit=limit, salon_id=settings.salon_id), count, avg)
