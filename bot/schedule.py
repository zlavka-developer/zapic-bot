"""График мастера: часы и перерывы по дням недели, закрытые дни и закрытые часы.

Слои (верхний важнее; у аккаунта мастера из мини-приложения слой один — его собственный):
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
from .i18n import _
from .utils import clip_ranges, merge_ranges, parse_hm, schedule_lines, schedule_rows, subtract_range, wd_short

MASTER = 0
BLOCK_MINUTES = 60   # отдельную дату мастер закрывает часами
BREAK_STEP = 30      # перерывы — с шагом 30 минут
MAX_BREAKS = 6       # перерывов в одном дне


class ScheduleError(ValueError):
    """Изменение графика нельзя применить; текст — для мастера."""


@dataclass
class Schedule:
    weekly: dict[int, tuple[int, int] | None]
    days_off: set[str] = field(default_factory=set)
    blocks: dict[str, set[int]] = field(default_factory=dict)  # день -> начала закрытых часов
    breaks: dict[int, list[tuple[int, int]]] = field(default_factory=dict)  # день недели -> перерывы

    def hours(self, d: date) -> tuple[int, int] | None:
        """Рабочие часы конкретной даты (None — выходной или день закрыт)."""
        if d.isoformat() in self.days_off:
            return None
        return self.weekly.get(d.weekday())

    def weekday_breaks(self, wd: int) -> list[tuple[int, int]]:
        """Перерывы дня недели в пределах его рабочих часов."""
        return clip_ranges(self.breaks.get(wd, ()), self.weekly.get(wd))

    def all_breaks(self) -> dict[int, list[tuple[int, int]]]:
        return {wd: self.weekday_breaks(wd) for wd in range(7)}

    def breaks_on(self, d: date) -> list[tuple[int, int]]:
        """Перерывы конкретной даты (в закрытый день их нет)."""
        return self.weekday_breaks(d.weekday()) if self.hours(d) else []

    def blocked(self, d: date) -> list[tuple[int, int]]:
        """Закрытые мастером часы этой даты как занятые интервалы."""
        hours = self.weekly.get(d.weekday())
        close = hours[1] if hours else 24 * 60
        return [(s, min(s + BLOCK_MINUTES, close)) for s in sorted(self.blocks.get(d.isoformat(), ()))]

    def closed(self, d: date) -> list[tuple[int, int]]:
        """Всё, на что клиент не может записаться внутри рабочего дня: перерывы и закрытые часы."""
        return self.breaks_on(d) + self.blocked(d)

    def hour_chunks(self, d: date) -> list[int]:
        """Начала часовых отрезков рабочего дня (для кнопок «закрыть час»)."""
        hours = self.weekly.get(d.weekday())
        if not hours:
            return []
        return list(range(hours[0], hours[1], BLOCK_MINUTES))

    def break_chunks(self, d: date) -> set[int]:
        """Часы, целиком попадающие в перерыв: закрывать их отдельно не нужно."""
        breaks = self.weekday_breaks(d.weekday())
        return {c for c in self.hour_chunks(d)
                if any(s <= c and min(c + BLOCK_MINUTES, self.weekly[d.weekday()][1]) <= e for s, e in breaks)}

    @property
    def longest_day(self) -> int:
        return max((h[1] - h[0] for h in self.weekly.values() if h), default=0)

    def lines(self) -> list[str]:
        return schedule_lines(self.weekly, self.all_breaks())

    def rows(self) -> list[dict]:
        return schedule_rows(self.weekly, self.all_breaks())


def owner_for(settings: Settings, user_id: int) -> int:
    """Чей график редактирует / видит пользователь: аккаунт мастера (−id), демо-копия или общий (0)."""
    if settings.salon_id:
        return -settings.salon_id
    if settings.demo_mode and not settings.is_admin(user_id):
        return user_id
    return MASTER


def is_sandbox(owner: int) -> bool:
    """Личная демо-копия графика тестера."""
    return owner > 0


def default_weekly(salon: Salon) -> dict[int, tuple[int, int] | None]:
    return {
        wd: (parse_hm(h[0]), parse_hm(h[1])) if h else None
        for wd, h in ((wd, salon.schedule.get(wd)) for wd in range(7))
    }


async def load_schedule(db: Database, salon: Salon, owner_id: int = MASTER) -> Schedule:
    owners = [MASTER, owner_id] if is_sandbox(owner_id) else [owner_id]
    weekly = default_weekly(salon)
    breaks: dict[int, list[tuple[int, int]]] = {}
    for owner in owners:  # верхний слой перекрывает нижний
        weekly.update(await db.work_hours(owner))
        breaks.update(await db.weekly_breaks(owner))
    days_off: set[str] = set()
    blocks: dict[str, set[int]] = {}
    for owner in owners:
        days_off |= await db.days_off(owner)
        for day, starts in (await db.blocked_hours(owner)).items():
            blocks.setdefault(day, set()).update(starts)
    return Schedule(weekly=weekly, days_off=days_off, blocks=blocks, breaks=breaks)


async def schedule_for(db: Database, settings: Settings, salon: Salon, user_id: int) -> Schedule:
    return await load_schedule(db, salon, owner_for(settings, user_id))


# ── изменения графика (общие для бота и мини-приложения) ─────────────────


async def set_hours(db: Database, owner: int, schedule: Schedule, wd: int, hours: tuple[int, int] | None) -> None:
    """Меняет часы дня недели; перерывы, которые вышли за новые часы, обрезаются."""
    await db.set_work_hours(owner, wd, hours)
    if hours and schedule.breaks.get(wd):
        clipped = clip_ranges(schedule.breaks[wd], hours)
        if clipped != schedule.breaks[wd]:
            await db.set_weekly_breaks(owner, wd, clipped)
    schedule.weekly[wd] = hours


def _check_break(start: int, end: int) -> None:
    if not (isinstance(start, int) and isinstance(end, int)):
        raise ScheduleError(_("Неверное время перерыва"))
    if not 0 <= start < end <= 24 * 60 or start % BREAK_STEP or end % BREAK_STEP:
        raise ScheduleError(_("Перерыв задаётся с шагом 30 минут, начало раньше конца"))


async def add_break(db: Database, owner: int, schedule: Schedule, wd: int, start: int, end: int,
                    everywhere: bool = False) -> list[int]:
    """Добавляет перерыв в день недели wd (или во все рабочие дни). Возвращает дни, где он появился."""
    _check_break(start, end)
    hours = schedule.weekly.get(wd)
    if not everywhere:
        if not hours:
            raise ScheduleError(_("В выходной перерыв не нужен"))
        if start < hours[0] or end > hours[1]:
            raise ScheduleError(_("Перерыв должен быть внутри рабочего времени"))
    targets = [d for d in range(7) if schedule.weekly.get(d)] if everywhere else [wd]
    plans: dict[int, list[tuple[int, int]]] = {}
    for d in targets:
        h = schedule.weekly[d]
        piece = clip_ranges([(start, end)], h)
        if not piece:
            continue   # в этот день перерыв целиком вне рабочих часов
        new = merge_ranges(schedule.weekday_breaks(d) + piece)
        if sum(e - s for s, e in new) >= h[1] - h[0]:
            raise ScheduleError(_("Перерыв занял бы весь день ({day}) — лучше сделать его выходным", day=wd_short(d)))
        if len(new) > MAX_BREAKS:
            raise ScheduleError(_("Не больше {n} перерывов в день", n=MAX_BREAKS))
        plans[d] = new
    if not plans:
        raise ScheduleError(_("Это время не попадает в рабочие часы"))
    for d, new in plans.items():
        await db.set_weekly_breaks(owner, d, new)
        schedule.breaks[d] = new
    return sorted(plans)


async def remove_break(db: Database, owner: int, schedule: Schedule, wd: int, start: int, end: int) -> None:
    """Убирает перерыв (или его часть) из дня недели."""
    _check_break(start, end)
    if not 0 <= wd <= 6:
        raise ScheduleError(_("Неверный день недели"))
    new = subtract_range(schedule.weekday_breaks(wd), start, end)
    await db.set_weekly_breaks(owner, wd, new)
    schedule.breaks[wd] = new
