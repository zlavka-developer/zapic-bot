"""График мастера: часы по дням недели, закрытые дни и закрытые часы.

Слои (верхний важнее):
  1. график из bot/salon.py — по умолчанию;
  2. изменения мастера (owner_id = 0) — их видят все клиенты;
  3. в демо-режиме — личная копия тестера (owner_id = его Telegram ID): видит только он.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from .config import Settings
from .db import Database
from .salon import Salon
from .utils import parse_hm, schedule_lines

MASTER = 0
BLOCK_MINUTES = 60  # мастер закрывает время часами


@dataclass
class Schedule:
    weekly: dict[int, tuple[int, int] | None]
    days_off: set[str] = field(default_factory=set)
    blocks: dict[str, set[int]] = field(default_factory=dict)  # день -> начала закрытых часов

    def hours(self, d: date) -> tuple[int, int] | None:
        """Рабочие часы конкретной даты (None — выходной или день закрыт)."""
        if d.isoformat() in self.days_off:
            return None
        return self.weekly.get(d.weekday())

    def blocked(self, d: date) -> list[tuple[int, int]]:
        """Закрытые мастером часы как занятые интервалы."""
        hours = self.weekly.get(d.weekday())
        close = hours[1] if hours else 24 * 60
        return [(s, min(s + BLOCK_MINUTES, close)) for s in sorted(self.blocks.get(d.isoformat(), ()))]

    def hour_chunks(self, d: date) -> list[int]:
        """Начала часовых отрезков рабочего дня (для кнопок «закрыть час»)."""
        hours = self.weekly.get(d.weekday())
        if not hours:
            return []
        return list(range(hours[0], hours[1], BLOCK_MINUTES))

    @property
    def longest_day(self) -> int:
        return max((h[1] - h[0] for h in self.weekly.values() if h), default=0)

    def lines(self) -> list[str]:
        return schedule_lines(self.weekly)


def owner_for(settings: Settings, user_id: int) -> int:
    """Чей график редактирует / видит пользователь."""
    if settings.demo_mode and not settings.is_admin(user_id):
        return user_id
    return MASTER


def default_weekly(salon: Salon) -> dict[int, tuple[int, int] | None]:
    return {
        wd: (parse_hm(h[0]), parse_hm(h[1])) if h else None
        for wd, h in ((wd, salon.schedule.get(wd)) for wd in range(7))
    }


async def load_schedule(db: Database, salon: Salon, owner_id: int = MASTER) -> Schedule:
    owners = [MASTER] if owner_id == MASTER else [MASTER, owner_id]
    weekly = default_weekly(salon)
    for owner in owners:  # верхний слой перекрывает нижний
        weekly.update(await db.work_hours(owner))
    days_off: set[str] = set()
    blocks: dict[str, set[int]] = {}
    for owner in owners:
        days_off |= await db.days_off(owner)
        for day, starts in (await db.blocked_hours(owner)).items():
            blocks.setdefault(day, set()).update(starts)
    return Schedule(weekly=weekly, days_off=days_off, blocks=blocks)


async def schedule_for(db: Database, settings: Settings, salon: Salon, user_id: int) -> Schedule:
    return await load_schedule(db, salon, owner_for(settings, user_id))
