"""График мастера: обычная неделя, даты со своими часами и перерывами, закрытые дни и часы.

Слои (верхний важнее; у аккаунта мастера из мини-приложения слой один — его собственный):
  1. график из bot/salon.py — по умолчанию;
  2. изменения мастера (owner_id = 0) — их видят все клиенты;
  3. в демо-режиме — личная копия тестера (owner_id = его Telegram ID): видит только он.
"""

from __future__ import annotations

from collections import Counter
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
USUAL = 7            # «обычный день» хранится в тех же таблицах, что и дни недели 0–6

Shift = tuple[tuple[int, int], tuple[tuple[int, int], ...]]   # часы работы и перерывы внутри них


class ScheduleError(ValueError):
    """Изменение графика нельзя применить; текст — для мастера."""


@dataclass
class Schedule:
    weekly: dict[int, tuple[int, int] | None]
    days_off: set[str] = field(default_factory=set)
    blocks: dict[str, set[int]] = field(default_factory=dict)  # день -> начала закрытых часов
    breaks: dict[int, list[tuple[int, int]]] = field(default_factory=dict)  # день недели -> перерывы
    own: dict[str, Shift] = field(default_factory=dict)  # даты со своим временем: оно важнее дня недели
    usual: Shift | None = None

    def usual_day(self) -> Shift:
        """Время, которое стоит у большинства дней: его мастер меняет сразу для всех, у отдельного дня может быть своё."""
        shifts = [(self.weekly[wd], tuple(self.weekday_breaks(wd))) for wd in range(7) if self.weekly.get(wd)]
        if self.usual and (not shifts or self.usual in shifts):
            return self.usual
        return Counter(shifts).most_common(1)[0][0] if shifts else ((10 * 60, 19 * 60), ())

    def day_hours(self, d: date) -> tuple[int, int] | None:
        """Часы даты по графику, даже если сама дата закрыта."""
        own = self.own.get(d.isoformat())
        return own[0] if own else self.weekly.get(d.weekday())

    def day_breaks(self, d: date) -> list[tuple[int, int]]:
        own = self.own.get(d.isoformat())
        return list(own[1]) if own else self.weekday_breaks(d.weekday())

    def hours(self, d: date) -> tuple[int, int] | None:
        """Рабочие часы конкретной даты (None — выходной или день закрыт)."""
        return None if d.isoformat() in self.days_off else self.day_hours(d)

    def weekday_breaks(self, wd: int) -> list[tuple[int, int]]:
        """Перерывы дня недели в пределах его рабочих часов."""
        return clip_ranges(self.breaks.get(wd, ()), self.weekly.get(wd))

    def all_breaks(self) -> dict[int, list[tuple[int, int]]]:
        return {wd: self.weekday_breaks(wd) for wd in range(7)}

    def breaks_on(self, d: date) -> list[tuple[int, int]]:
        """Перерывы конкретной даты (в закрытый день их нет)."""
        return self.day_breaks(d) if self.hours(d) else []

    def blocked(self, d: date) -> list[tuple[int, int]]:
        """Закрытые мастером часы этой даты как занятые интервалы."""
        hours = self.day_hours(d)
        close = hours[1] if hours else 24 * 60
        return [(s, min(s + BLOCK_MINUTES, close)) for s in sorted(self.blocks.get(d.isoformat(), ()))]

    def closed(self, d: date) -> list[tuple[int, int]]:
        """Всё, на что клиент не может записаться внутри рабочего дня: перерывы и закрытые часы."""
        return self.breaks_on(d) + self.blocked(d)

    def hour_chunks(self, d: date) -> list[int]:
        """Начала часовых отрезков рабочего дня (для кнопок «закрыть час»)."""
        hours = self.day_hours(d)
        if not hours:
            return []
        return list(range(hours[0], hours[1], BLOCK_MINUTES))

    def break_chunks(self, d: date) -> set[int]:
        """Часы, целиком попадающие в перерыв: закрывать их отдельно не нужно."""
        breaks = self.day_breaks(d)
        return {c for c in self.hour_chunks(d)
                if any(s <= c and min(c + BLOCK_MINUTES, self.day_hours(d)[1]) <= e for s, e in breaks)}

    @property
    def longest_day(self) -> int:
        """Сколько услуг подряд вообще влезет. Все дни выходные — мерим по обычному."""
        return max(h[1] - h[0] for h in [*self.weekly.values(), self.usual_day()[0], *(own[0] for own in self.own.values())] if h)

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
    hours, pauses = weekly.pop(USUAL, None), breaks.pop(USUAL, [])
    days_off: set[str] = set()
    own: dict[str, Shift] = {}
    blocks: dict[str, set[int]] = {}
    for owner in owners:
        days_off |= await db.days_off(owner)
        own.update(await db.day_shifts(owner))
        for day, starts in (await db.blocked_hours(owner)).items():
            blocks.setdefault(day, set()).update(starts)
    return Schedule(weekly=weekly, days_off=days_off, blocks=blocks, breaks=breaks, own=own,
                    usual=(hours, tuple(clip_ranges(pauses, hours))) if hours else None)


async def schedule_for(db: Database, settings: Settings, salon: Salon, user_id: int) -> Schedule:
    return await load_schedule(db, salon, owner_for(settings, user_id))


# ── изменения графика (общие для бота и мини-приложения) ─────────────────


def parse_shift(data: object) -> Shift:
    """Рабочий день из запроса мини-приложения: {hours: [с, до], breaks: [[с, до], …]}."""
    hours, breaks = (data.get("hours"), data.get("breaks")) if isinstance(data, dict) else (None, None)

    def pair(x: object) -> bool:
        return isinstance(x, list) and len(x) == 2 and all(type(m) is int for m in x)

    if (not pair(hours) or not 0 <= hours[0] <= hours[1] - 60 or hours[1] > 24 * 60
            or hours[0] % BREAK_STEP or hours[1] % BREAK_STEP):
        raise ScheduleError(_("Рабочий день — минимум 1 час, начало раньше конца"))
    if not isinstance(breaks, list) or not all(pair(x) for x in breaks):
        raise ScheduleError(_("Неверное время перерыва"))
    for start, end in breaks:
        _check_break(start, end)
    inside = clip_ranges(breaks, (hours[0], hours[1]))
    if len(inside) > MAX_BREAKS:
        raise ScheduleError(_("Не больше {n} перерывов в день", n=MAX_BREAKS))
    if sum(e - s for s, e in inside) >= hours[1] - hours[0]:
        raise ScheduleError(_("Перерыв занял бы весь день"))
    return (hours[0], hours[1]), tuple(inside)


async def set_week(db: Database, owner: int, usual: object, days: object) -> None:
    """Вся неделя сразу: обычный день и семь дней недели (None — выходной)."""
    if not isinstance(days, list) or len(days) != 7:
        raise ScheduleError(_("Неверный день недели"))
    week = {USUAL: parse_shift(usual), **{wd: parse_shift(x) if x is not None else None for wd, x in enumerate(days)}}
    for wd, shift in week.items():
        await db.set_work_hours(owner, wd, shift[0] if shift else None)
        await db.set_weekly_breaks(owner, wd, list(shift[1]) if shift else [])
    for day in await db.days_off(owner):   # день недели и так выходной — отдельная отметка больше не нужна
        if week[date.fromisoformat(day).weekday()] is None:
            await db.set_day_off(owner, day, False)


async def set_day(db: Database, owner: int, schedule: Schedule, d: date, shift: Shift | None) -> None:
    """Одна дата: свои часы и перерывы или выходной (None). Всё как у дня недели — отдельно не храним."""
    day, hours = d.isoformat(), schedule.weekly.get(d.weekday())
    same = bool(hours) and shift == (hours, tuple(schedule.weekday_breaks(d.weekday())))
    await db.set_day_shift(owner, day, None if same else shift)
    await db.set_day_off(owner, day, shift is None and bool(hours))
    await db.open_hours(owner, day)   # часы, закрытые в чате, приложение показывает перерывами — они уже в shift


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
