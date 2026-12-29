"""Фоновые задачи: напоминания, отзыв после визита, «пора снова к мастеру», подписка мастеров, демо-записи, копия данных."""

from __future__ import annotations

import asyncio
import logging
import random
from dataclasses import replace
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from aiogram import Bot

from . import backup, prepay
from . import keyboards as K
from . import texts as T
from .actions import cancel_unpaid
from .config import Settings
from .accounts import subscription
from .db import Booking, Database, SlotTaken, Wait
from .earned import earned, made
from .paws import paws_of
from .places import open_account
from .salon import Salon
from .schedule import load_schedule, owner_for
from .timezones import resolve_tz
from .ui import safe_send, speaking_to
from .utils import fmt_price, free_starts, now_local, start_dt
from .waitlist import offer

log = logging.getLogger(__name__)

SOON_DAYS = 2   # за столько дней до конца подписки присылаем итог

DEMO_NAMES = ("Мария", "Ольга", "Екатерина", "Светлана", "Дарья", "Ирина", "Наталья", "Алина", "Виктория")


class _Places:
    """Салон и часовой пояс каждой записи: у каждого мастера свои. Запоминает их на один проход."""

    def __init__(self, db: Database, settings: Settings, salon: Salon) -> None:
        self.db, self.settings, self.salon = db, settings.root, salon
        self.salons: dict[int, tuple[Settings, Salon] | None] = {0: (self.settings, salon)}
        self.zones: dict[int, ZoneInfo] = {}

    async def of(self, b: Booking | Wait) -> tuple[Salon, ZoneInfo] | None:
        if b.salon_id not in self.salons:
            account = await self.db.account(b.salon_id)
            self.salons[b.salon_id] = await open_account(self.db, self.settings, account) if account else None
        found = self.salons[b.salon_id]
        if found is None:
            return None
        settings, salon = found
        owner = owner_for(settings, b.user_id)
        if owner not in self.zones:
            self.zones[owner] = await resolve_tz(self.db, settings, owner)
        return salon, self.zones[owner]

    async def opened(self, b: Booking | Wait) -> tuple[Settings, Salon] | None:
        """Настройки места целиком, уже с нужным часовым поясом."""
        place = await self.of(b)
        return (replace(self.salons[b.salon_id][0], tz=place[1]), place[0]) if place else None


async def send_due_reminders(bot: Bot, db: Database, settings: Settings, salon: Salon,
                             now: datetime | None = None) -> int:
    """Напоминания о визите: за REMIND_BEFORE_HOURS часов и второе — за REMIND_SOON_MINUTES минут.

    Не напоминает, если клиент только что получил подтверждение (запись подтвердили уже внутри
    окна напоминания) или до визита осталось слишком мало. Если бот пропустил первое напоминание
    и уже пора второе — отправляет только второе. Время визита считается в часовом поясе
    графика, текст — на языке клиента.
    """
    now = now or now_local(settings.tz)
    places = _Places(db, settings, salon)
    day_window = timedelta(hours=settings.remind_before_hours)
    soon_window = timedelta(minutes=settings.remind_soon_minutes) if settings.remind_soon_minutes > 0 else None
    sent = 0
    # на день раньше: у графика может быть пояс западнее того, что в TIMEZONE
    for b in await db.reminder_candidates((now.date() - timedelta(days=1)).isoformat()):
        place = await places.of(b)
        if place is None:
            continue
        salon, tz = place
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
    places = _Places(db, settings, salon)
    sent = 0
    today = now.date()
    if settings.review_after_hours > 0:
        delay = timedelta(hours=settings.review_after_hours)
        for b in await db.after_visit_candidates("review_asked", (today - timedelta(days=4)).isoformat(),
                                                 today.isoformat()):
            place = await places.of(b)
            if place is None:
                continue
            tz = place[1]
            due = start_dt(b.day, b.end_min, tz) + delay
            if now < due:
                continue
            if now - due > REVIEW_TOO_LATE or await db.get_review(b.id):
                await db.mark(b.id, "review_asked")
                continue
            if not _awake(now.astimezone(tz)):
                continue
            await db.mark(b.id, "review_asked")
            card = await paws_of(db, (await places.opened(b))[0], b.user_id)
            async with speaking_to(db, b.user_id):
                text, markup = T.review_ask(b, now.astimezone(tz).date(), card), K.review_kb(b.id)
            if await safe_send(bot, b.user_id, text, markup):
                sent += 1

    if settings.return_reminders:
        longest = max([s.repeat_days for s in salon.services] + [await db.longest_repeat()])
        day_from = (today - timedelta(days=longest + RETURN_TOO_LATE.days + 1)).isoformat()
        for b in await db.after_visit_candidates("return_asked", day_from, today.isoformat()):
            place = await places.of(b)
            if place is None:
                continue
            master_salon, tz = place
            combo = master_salon.combo(b.service_id.split(","))
            # пока подписка мастера не продлена, записаться нельзя — и звать не нужно
            repeat = combo.repeat_days if combo and master_salon.is_open else 0
            due = start_dt(b.day, b.end_min, tz) + timedelta(days=repeat)
            if repeat and now < due:
                continue
            if (not repeat or now - due > RETURN_TOO_LATE or await db.no_return(b.user_id)
                    or await db.is_blocked(b.salon_id, b.user_id) or await db.has_booking_after(b)):
                await db.mark(b.id, "return_asked")
                continue
            if not _awake(now.astimezone(tz)):
                continue
            await db.mark(b.id, "return_asked")
            async with speaking_to(db, b.user_id):
                local_today = now.astimezone(tz).date()
                text, markup = T.return_ask(b, local_today), K.return_kb(settings, b.id)
            if await safe_send(bot, b.user_id, text, markup):
                await db.add_return_call(b.salon_id, b.user_id)
                sent += 1
    if sent:
        log.info("Отправлено сообщений после визита: %s", sent)
    return sent


async def check_prepay(bot: Bot, db: Database, settings: Settings, salon: Salon,
                       now: datetime | None = None) -> int:
    """Клиент записался, а перевод не отметил: один раз предупреждаем, а когда выйдет срок — отменяем запись.

    Без предупреждения не отменяем: если бот был выключен и не успел, даём клиенту ещё час.
    """
    now = now or now_local(settings.tz)
    places = _Places(db, settings, salon)
    done = 0
    for b in await db.prepay_waiting((now.date() - timedelta(days=1)).isoformat()):
        place = await places.opened(b)
        if place is None:
            continue
        tz = place[0].tz
        local, start = now.astimezone(tz), start_dt(b.day, b.start_min, tz)
        until = datetime.fromisoformat(b.pay_until).replace(tzinfo=tz) if b.pay_until else None
        if until and b.prepay_asked:
            if now >= until and local < start and _awake(local):
                done += await cancel_unpaid(bot, db, *place, b)
            continue
        if now < (prepay.warn_at(b, until) if until
                  else datetime.fromisoformat(b.created_at) + timedelta(hours=prepay.NUDGE_AFTER_HOURS)):
            continue
        if start - now < timedelta(hours=1):   # до визита совсем мало: решает мастер
            await db.set_pay_until(b.id, None)
            await db.mark(b.id, "prepay_asked")
            continue
        if not _awake(local):
            continue
        if until and until - now < timedelta(minutes=10):
            later = local + timedelta(hours=1)
            await db.set_pay_until(b.id, later.strftime("%Y-%m-%dT%H:%M") if later < start and _awake(later) else None)
            b = await db.get_booking(b.id)
        await db.mark(b.id, "prepay_asked")
        async with speaking_to(db, b.user_id):
            text = T.prepay_nudge(b, local.date(), await prepay.details_of(db, b))
            done += await safe_send(bot, b.user_id, text, K.sent_kb(b)) is not None
    return done


async def check_waitlist(bot: Bot, db: Database, settings: Settings, salon: Salon,
                         now: datetime | None = None) -> int:
    """Время могло появиться и без отмены: мастер открыл день или добавил часы. Отмены пишут сами, сразу."""
    now = now or now_local(settings.tz)
    await db.drop_old_waits((now.date() - timedelta(days=1)).isoformat())
    places = _Places(db, settings, salon)
    told = 0
    for w in await db.all_waits():
        place = await places.opened(w)
        if place is not None:
            told += await offer(bot, db, *place, [w])
    return told


async def send_subscription_notices(bot: Bot, db: Database, settings: Settings,
                                    now: datetime | None = None) -> int:
    """Мастеру: подписка скоро закончится (за 2 дня, с итогом) и закончилась. Каждое сообщение — один раз,
    сколько бы кабинетов у него ни было."""
    if not settings.accounts:
        return 0
    now = now or now_local(settings.tz)
    sent = 0
    for user_id in dict.fromkeys(a.user_id for a in await db.accounts() if not a.is_away):
        account, cabinets = await db.account_of(user_id), await db.accounts_of(user_id)
        place, salon = await open_account(db, settings, account)
        state = subscription(place, account, now)
        if state["state"] == "over":
            kind = "over"
        elif state["state"] in ("trial", "active") and state["days_left"] <= SOON_DAYS:
            kind = "soon"
        else:
            continue
        if any(a.warned in (kind, "over") for a in cabinets) or not _awake(now.astimezone(place.tz)):
            continue
        if kind == "soon" and settings.subscription_stars and await db.has_payments(account.id):
            continue   # подписка в Stars продлевается сама
        await db.set_warned(account.id, kind)
        total, back = {"visits": 0, "sum": 0}, 0
        for cabinet in cabinets:   # подписка одна, поэтому и итог — по всем кабинетам
            its_place, _salon = await open_account(db, settings, cabinet)
            part = await made(db, its_place, cabinet, salon.currency)
            total |= {**part, "visits": total["visits"] + part["visits"], "sum": total["sum"] + part["sum"]}
            back += (await earned(db, its_place, salon.currency))["sum"]
        total["money"] = fmt_price(back, salon.currency) if back else ""
        async with speaking_to(db, account.user_id):
            text = (T.subscription_over if kind == "over" else T.subscription_soon)(state, total, salon.currency)
            markup = K.extend_kb(settings)
        if await safe_send(bot, account.user_id, text, markup):
            sent += 1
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
            await check_waitlist(bot, db, settings, salon)
            await check_prepay(bot, db, settings, salon)
            await send_subscription_notices(bot, db, settings)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Ошибка в фоновой задаче")
        try:   # отдельно: копия нужна, даже если что-то выше сломалось
            await backup.nightly(bot, db, settings)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Не получилось сделать копию данных")
        await asyncio.sleep(interval)
