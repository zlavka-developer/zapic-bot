"""Фоновые задачи: напоминания за 24 часа и демонстрационные записи."""

from __future__ import annotations

import asyncio
import logging
import random
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from aiogram import Bot

from . import keyboards as K
from . import texts as T
from .config import Settings
from .db import Database, SlotTaken
from .salon import Salon
from .schedule import load_schedule, owner_for
from .timezones import resolve_tz
from .ui import safe_send, speaking_to
from .utils import free_starts, now_local, start_dt

log = logging.getLogger(__name__)

DEMO_NAMES = ("Мария", "Ольга", "Екатерина", "Светлана", "Дарья", "Ирина", "Наталья", "Алина", "Виктория")


async def send_due_reminders(bot: Bot, db: Database, settings: Settings, salon: Salon,
                             now: datetime | None = None) -> int:
    """Шлёт напоминания тем, у кого визит в ближайшие REMIND_BEFORE_HOURS часов.

    Не напоминает, если запись подтвердили уже внутри этого окна (клиент и так только что
    получил уведомление) или до визита меньше часа. Время визита считается в часовом поясе
    графика, текст — на языке клиента.
    """
    now = now or now_local(settings.tz)
    window = timedelta(hours=settings.remind_before_hours)
    zones: dict[int, ZoneInfo] = {}
    sent = 0
    # на день раньше: у графика может быть пояс западнее того, что в TIMEZONE
    for b in await db.reminder_candidates((now.date() - timedelta(days=1)).isoformat()):
        owner = owner_for(settings, b.user_id)
        if owner not in zones:
            zones[owner] = await resolve_tz(db, settings, owner)
        tz = zones[owner]
        start = start_dt(b.day, b.start_min, tz)
        remind_at = start - window
        if now < remind_at:
            continue
        confirmed_at = datetime.fromisoformat(b.confirmed_at) if b.confirmed_at else None
        if start - now < timedelta(hours=1) or (confirmed_at and confirmed_at >= remind_at):
            await db.mark_reminded(b.id)
            continue
        await db.mark_reminded(b.id)
        async with speaking_to(db, b.user_id):
            text, markup = T.reminder(b, salon, now.astimezone(tz).date()), K.reminder_kb(b.id)
        if await safe_send(bot, b.user_id, text, markup):
            sent += 1
    if sent:
        log.info("Отправлено напоминаний: %s", sent)
    return sent


async def seed_demo_bookings(db: Database, settings: Settings, salon: Salon, now: datetime | None = None) -> int:
    """Добавляет 1–3 примера записей на каждый рабочий день — чтобы было видно, что занятое время скрыто."""
    now = now or now_local(settings.tz)
    schedule = await load_schedule(db, salon)
    created = 0
    for i in range(settings.booking_days):
        d = now.date() + timedelta(days=i)
        day = d.isoformat()
        if schedule.hours(d) is None or await db.is_seeded(day):
            continue
        rng = random.Random(d.toordinal())
        for _n in range(rng.randint(1, 3)):
            service = rng.choice(salon.services)
            busy = await db.busy_intervals(day) + schedule.blocked(d)
            starts = free_starts(schedule.hours(d), d, service.duration, busy, now, step=60,
                                 lead_minutes=settings.min_lead_minutes)
            if not starts:
                continue
            try:
                await db.create_booking(
                    user_id=0, username=None, client_name=rng.choice(DEMO_NAMES),
                    phone="+7 900 000-00-00", service_id=service.id, service_title=service.title,
                    price=service.price, duration=service.duration, day=day,
                    start_min=rng.choice(starts), status="confirmed",
                )
                created += 1
            except SlotTaken:
                pass
        await db.mark_seeded(day)
    return created


async def background_loop(bot: Bot, db: Database, settings: Settings, salon: Salon, interval: int = 60) -> None:
    while True:
        try:
            if settings.demo_mode and settings.demo_seed:
                await seed_demo_bookings(db, settings, salon)
            await send_due_reminders(bot, db, settings, salon)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Ошибка в фоновой задаче")
        await asyncio.sleep(interval)
