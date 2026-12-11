"""Фоновые задачи: напоминания, отзыв после визита, «пора снова к мастеру» и демонстрационные записи."""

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
    """Напоминания о визите: за REMIND_BEFORE_HOURS часов и второе — за REMIND_SOON_MINUTES минут.

    Не напоминает, если клиент только что получил подтверждение (запись подтвердили уже внутри
    окна напоминания) или до визита осталось слишком мало. Если бот пропустил первое напоминание
    и уже пора второе — отправляет только второе. Время визита считается в часовом поясе
    графика, текст — на языке клиента.
    """
    now = now or now_local(settings.tz)
    day_window = timedelta(hours=settings.remind_before_hours)
    soon_window = timedelta(minutes=settings.remind_soon_minutes) if settings.remind_soon_minutes > 0 else None
    zones: dict[int, ZoneInfo] = {}
    sent = 0
    # на день раньше: у графика может быть пояс западнее того, что в TIMEZONE
    for b in await db.reminder_candidates((now.date() - timedelta(days=1)).isoformat()):
        owner = owner_for(settings, b.user_id)
        if owner not in zones:
            zones[owner] = await resolve_tz(db, settings, owner)
        tz = zones[owner]
        start = start_dt(b.day, b.start_min, tz)
        confirmed_at = datetime.fromisoformat(b.confirmed_at) if b.confirmed_at else None
        if start <= now:
            await db.mark(b.id, "reminded", "reminded_soon")
            continue
        if soon_window is None and not b.reminded_soon:
            await db.mark(b.id, "reminded_soon")
        if soon_window is not None and now >= start - soon_window:
            # пора второе напоминание; первое после него уже не нужно
            await db.mark(b.id, "reminded", "reminded_soon")
            just_confirmed = confirmed_at is not None and now - confirmed_at < soon_window
            if b.reminded_soon or just_confirmed or start - now < timedelta(minutes=20):
                continue
            async with speaking_to(db, b.user_id):
                text, markup = T.reminder_soon(b, salon, now.astimezone(tz).date()), K.reminder_soon_kb(b.id)
            if await safe_send(bot, b.user_id, text, markup):
                sent += 1
            continue
        if b.reminded:
            continue
        remind_at = start - day_window
        if now < remind_at:
            continue
        await db.mark(b.id, "reminded")
        if start - now < timedelta(hours=1) or (confirmed_at and confirmed_at >= remind_at):
            continue
        async with speaking_to(db, b.user_id):
            text, markup = T.reminder(b, salon, now.astimezone(tz).date()), K.reminder_kb(b.id)
        if await safe_send(bot, b.user_id, text, markup):
            sent += 1
    if sent:
        log.info("Отправлено напоминаний: %s", sent)
    return sent


# Сообщения «после визита» не шлём ночью: только с 10:00 до 21:00 по времени мастера
QUIET_UNTIL, QUIET_FROM = 10, 21
REVIEW_TOO_LATE = timedelta(days=2)    # дольше — уже не спрашиваем, как прошёл визит
RETURN_TOO_LATE = timedelta(days=7)    # бот был выключен дольше — не догоняем старые визиты


def _awake(local: datetime) -> bool:
    return QUIET_UNTIL <= local.hour < QUIET_FROM


async def send_after_visit(bot: Bot, db: Database, settings: Settings, salon: Salon,
                           now: datetime | None = None) -> int:
    """Просьба оценить визит (через REVIEW_AFTER_HOURS часов) и «пора снова к мастеру» (через repeat_days услуги)."""
    now = now or now_local(settings.tz)
    zones: dict[int, ZoneInfo] = {}

    async def tz_of(b) -> ZoneInfo:
        owner = owner_for(settings, b.user_id)
        if owner not in zones:
            zones[owner] = await resolve_tz(db, settings, owner)
        return zones[owner]

    sent = 0
    today = now.date()
    if settings.review_after_hours > 0:
        delay = timedelta(hours=settings.review_after_hours)
        for b in await db.after_visit_candidates("review_asked", (today - timedelta(days=4)).isoformat(),
                                                 today.isoformat()):
            tz = await tz_of(b)
            due = start_dt(b.day, b.end_min, tz) + delay
            if now < due:
                continue
            if now - due > REVIEW_TOO_LATE or await db.get_review(b.id):
                await db.mark(b.id, "review_asked")
                continue
            if not _awake(now.astimezone(tz)):
                continue
            await db.mark(b.id, "review_asked")
            async with speaking_to(db, b.user_id):
                text, markup = T.review_ask(b, now.astimezone(tz).date()), K.review_kb(b.id)
            if await safe_send(bot, b.user_id, text, markup):
                sent += 1

    if settings.return_reminders:
        longest = max((s.repeat_days for s in salon.services), default=0)
        day_from = (today - timedelta(days=longest + RETURN_TOO_LATE.days + 1)).isoformat()
        for b in await db.after_visit_candidates("return_asked", day_from, today.isoformat()):
            combo = salon.combo(b.service_id.split(","))
            repeat = combo.repeat_days if combo else 0
            tz = await tz_of(b)
            due = start_dt(b.day, b.end_min, tz) + timedelta(days=repeat)
            if repeat and now < due:
                continue
            if (not repeat or now - due > RETURN_TOO_LATE or await db.no_return(b.user_id)
                    or await db.has_booking_after(b.user_id, b.day, b.start_min)):
                await db.mark(b.id, "return_asked")
                continue
            if not _awake(now.astimezone(tz)):
                continue
            await db.mark(b.id, "return_asked")
            async with speaking_to(db, b.user_id):
                local_today = now.astimezone(tz).date()
                text, markup = T.return_ask(b, local_today), K.return_kb(b.id)
            if await safe_send(bot, b.user_id, text, markup):
                sent += 1
    if sent:
        log.info("Отправлено сообщений после визита: %s", sent)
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
            await send_after_visit(bot, db, settings, salon)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Ошибка в фоновой задаче")
        await asyncio.sleep(interval)
