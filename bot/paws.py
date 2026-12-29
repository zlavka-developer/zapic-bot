"""Карта с лапками: за каждый визит кошка ставит лапку, на полной карте следующий визит — со скидкой.

Отдельного счётчика нет: лапки считаются по записям, поэтому отменённый визит сам убирает лапку,
а отменённая запись со скидкой — возвращает скидку. Визит со скидкой начинает новую карту.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from .config import Settings
from .db import Booking, Database, PawCard
from .i18n import _
from .utils import minutes_of, now_local

GOALS = (3, 5, 8, 10)
PERCENTS = (5, 10, 15, 20, 30, 50)


@dataclass(frozen=True)
class Paws:
    goal: int
    percent: int
    count: int
    booked: Booking | None   # скидка уже стоит в этой будущей записи

    @property
    def ready(self) -> bool:
        return self.count >= self.goal and self.booked is None


def count(card: PawCard, bookings: Iterable[Booking], now: tuple[str, int]) -> Paws:
    """now — сегодняшний день и минуты от полуночи по времени мастера."""
    paws, booked = 0, None
    for b in sorted(bookings, key=lambda b: (b.day, b.start_min)):
        past = (b.day, b.end_min) <= now
        if b.day < card.since or b.no_show or (past and b.status != "confirmed"):   # без ответа мастера визита не было
            continue
        if b.discount:
            if past:
                paws = 0
            else:
                booked = b
        elif past:
            paws += 1
    return Paws(card.goal, card.percent, card.goal if booked else min(paws, card.goal), booked)


def now_key(settings: Settings) -> tuple[str, int]:
    now = now_local(settings.tz)
    return now.date().isoformat(), minutes_of(now)


async def active_card(db: Database, settings: Settings) -> PawCard | None:
    card = await db.paw_card(settings.salon_id) if settings.salon_id else None
    return card if card and card.active else None


async def paws_of(db: Database, settings: Settings, user_id: int, phone: str = "") -> Paws | None:
    """Карта клиента у этого мастера; None — мастер карту не включал. Без Telegram (user_id=0) ищем по телефону."""
    card = await active_card(db, settings)
    if card is None:
        return None
    visits = await db.visits_for_paws(settings.salon_id, user_id, phone, card.since)
    return count(card, visits, now_key(settings))


async def discount_for(db: Database, settings: Settings, user_id: int, phone: str = "") -> int:
    """Скидка в процентах на новую запись; 0 — карта ещё не полная."""
    paws = await paws_of(db, settings, user_id, phone)
    return paws.percent if paws and paws.ready else 0


def with_discount(price: int, percent: int) -> int:
    return round(price * (100 - percent) / 100)


def parse(data: dict) -> dict:
    """Условия из запроса мастера; ValueError — текст для него."""
    goal, percent = data.get("goal"), data.get("percent")
    if goal not in GOALS or percent not in PERCENTS or isinstance(goal, bool) or isinstance(percent, bool):
        raise ValueError(_("Выберите число визитов и скидку из списка"))
    return {"goal": goal, "percent": percent, "active": bool(data.get("active"))}
