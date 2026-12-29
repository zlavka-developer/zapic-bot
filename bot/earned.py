"""«Zabook вернул вам»: визиты, которых без бота не было бы, и деньги за них.

Считаем честно, только три случая: клиент из листа ожидания занял освободившееся время (source = wait),
клиент записался сам в течение двух недель после «пора снова к мастеру» (source = return) или после того,
как мастер нажал «Заполнить окошки» (source = fill).
В сумму попадает визит, который уже прошёл: будущие показываем отдельно, отменённые пропадают сами.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta

from .config import Settings
from .db import Account, Booking, Database
from .paws import now_key
from .utils import utc_ago_iso

PERIOD_DAYS = 30
CALL_DAYS = 14      # столько дней запись после приглашения считаем заслугой бота
LAST_SHOWN = 8


async def source_of(db: Database, settings: Settings, user_id: int, source: str | None) -> str | None:
    """Откуда взялась запись клиента. Одно приглашение — одна запись; отменил и записался снова — считается новая."""
    if source or user_id <= 0:
        return source
    return await db.called_back(settings.salon_id, user_id, utc_ago_iso(timedelta(days=CALL_DAYS)))


def count(bookings: Iterable[Booking], now: tuple[str, int]) -> dict:
    """now — сегодняшний день и минуты от полуночи по времени мастера."""
    since = (date.fromisoformat(now[0]) - timedelta(days=PERIOD_DAYS - 1)).isoformat()
    rows = sorted(bookings, key=lambda b: (b.day, b.start_min), reverse=True)
    done = [b for b in rows if (b.day, b.end_min) <= now]
    month = [b for b in done if b.day >= since]

    def pack(items: list[Booking]) -> dict:
        return {"visits": len(items), "sum": sum(b.price for b in items)}

    return {
        **pack(month),
        "wait": pack([b for b in month if b.source == "wait"]),
        "back": pack([b for b in month if b.source == "return"]),
        "fill": pack([b for b in month if b.source == "fill"]),
        "ahead": pack([b for b in rows if (b.day, b.end_min) > now]),
        "all": pack(done),
        "last": [{"name": b.client_name, "day": b.day, "price": b.price, "source": b.source}
                 for b in month[:LAST_SHOWN]],
    }


async def earned(db: Database, settings: Settings, currency: str) -> dict | None:
    """Для мастера с аккаунтом. Записи в прежней валюте не складываем с нынешними."""
    if not settings.salon_id:
        return None
    return count(await db.brought(settings.salon_id, currency), now_key(settings))


async def made(db: Database, settings: Settings, account: Account, currency: str) -> dict:
    """Итог перед оплатой: сколько записей сделано в Zabook — за весь пробный период или за 30 дней подписки."""
    since = utc_ago_iso(timedelta(days=PERIOD_DAYS)) if account.paid else account.created_at
    rows = await db.made_since(settings.salon_id, currency, since)
    return {"visits": len(rows), "sum": sum(b.price for b in rows), "trial": not account.paid}
