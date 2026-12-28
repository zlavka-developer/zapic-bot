"""Свободное время для записи: график мастера минус записи и закрытые часы."""

from __future__ import annotations

from datetime import date, timedelta

from .config import Settings
from .db import Database
from .salon import Combo, Salon
from .schedule import Schedule, schedule_for
from .ui import today
from .utils import free_starts, now_local


async def available_starts(db: Database, settings: Settings, salon: Salon, combo: Combo, d: date,
                           user_id: int, schedule: Schedule | None = None) -> list[int]:
    """Свободные времена начала."""
    schedule = schedule or await schedule_for(db, settings, salon, user_id)
    busy = await db.busy_intervals(d.isoformat(), settings.salon_id) + schedule.closed(d)
    return _starts(settings, schedule, combo, d, busy)


def _starts(settings: Settings, schedule: Schedule, combo: Combo, d: date, busy: list[tuple[int, int]]) -> list[int]:
    return free_starts(
        schedule.hours(d), d, combo.duration, busy, now_local(settings.tz),
        step=settings.slot_step, lead_minutes=settings.min_lead_minutes,
    )


async def client_slots(db: Database, settings: Settings, salon: Salon, combo: Combo,
                       user_id: int) -> list[tuple[date, list[int]]]:
    """Все дни, открытые для записи, и свободное время в каждом (пустой список — всё занято)."""
    schedule = await schedule_for(db, settings, salon, user_id)
    start = today(settings)
    result = []
    for i in range(settings.booking_days):
        d = start + timedelta(days=i)
        result.append((d, await available_starts(db, settings, salon, combo, d, user_id, schedule)))
    return result


async def available_days(db: Database, settings: Settings, salon: Salon, combo: Combo, user_id: int) -> list[date]:
    return [d for d, starts in await client_slots(db, settings, salon, combo, user_id) if starts]


def can_free_up(settings: Settings, schedule: Schedule, combo: Combo, d: date) -> bool:
    """День заняли другие клиенты: если кто-то отменит, время появится. В выходной или вечером ждать нечего."""
    return bool(_starts(settings, schedule, combo, d, schedule.closed(d)))
