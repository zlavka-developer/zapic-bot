"""Действия с записями, общие для бота и мини-приложения.

Запись, подтверждение, отклонение и отмена идут через одни и те же функции, поэтому уведомления
одинаковые, а карточки заявок в чате мастера обновляются, откуда бы ни нажали кнопку —
из чата с ботом или из мини-приложения.
"""

from __future__ import annotations

from datetime import date, timedelta

from aiogram import Bot

from . import keyboards as K
from . import texts as T
from .config import Settings
from .db import ACTIVE, Booking, Database, SlotTaken
from .salon import Combo, Salon
from .schedule import Schedule, load_schedule, owner_for, schedule_for
from .ui import notify_masters, refresh_master_cards, safe_send, send_master_cards, speaking_to, today
from .utils import free_starts, minutes_of, now_local, unanswered


class TooMany(Exception):
    """У клиента уже максимум активных записей."""

    def __init__(self, upcoming: list[Booking]) -> None:
        super().__init__("too many active bookings")
        self.upcoming = upcoming


class Closed(Exception):
    """У мастера закончилась подписка: новые записи не принимаются, старые остаются в силе."""


# ── клиент ───────────────────────────────────────────────────────────────


async def available_starts(db: Database, settings: Settings, salon: Salon, combo: Combo, d: date,
                           user_id: int, schedule: Schedule | None = None) -> list[int]:
    """Свободные времена начала: график мастера минус записи и закрытые часы."""
    schedule = schedule or await schedule_for(db, settings, salon, user_id)
    busy = await db.busy_intervals(d.isoformat(), settings.salon_id) + schedule.closed(d)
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


async def book_as_client(bot: Bot, db: Database, settings: Settings, salon: Salon, *, user_id: int,
                         username: str | None, combo: Combo, d: date, start: int, name: str, phone: str,
                         confirm_in_chat: bool = False) -> Booking:
    """Клиент записывается: проверки, заявка в базе, карточка мастеру. SlotTaken / TooMany / Closed — отказ.

    confirm_in_chat — прислать клиенту в чат с ботом «Заявка отправлена» (когда записались из мини-приложения).
    """
    if not salon.is_open:
        raise Closed
    now = now_local(settings.tz)
    upcoming = await db.user_upcoming(user_id, now.date().isoformat(), minutes_of(now), settings.salon_id)
    if len(upcoming) >= settings.max_active_per_user:
        raise TooMany(upcoming)
    if start not in await available_starts(db, settings, salon, combo, d, user_id):
        raise SlotTaken
    booking_id = await db.create_booking(
        user_id=user_id, username=username, client_name=name, phone=phone,
        service_id=combo.id, service_title=combo.title, price=combo.price, duration=combo.duration,
        day=d.isoformat(), start_min=start, salon_id=settings.salon_id, currency=combo.currency,
    )
    booking = await db.get_booking(booking_id)
    if confirm_in_chat:
        details = T.booking_details(booking.service_title, booking.price, booking.duration, booking.day,
                                    booking.start_min, today(settings), booking.client_name, booking.phone, booking.currency)
        await safe_send(bot, user_id, T.booking_sent(details), K.after_booking_kb())
    await send_master_cards(bot, db, settings, booking)
    return booking


async def cancel_by_client(bot: Bot, db: Database, settings: Settings, booking: Booking) -> bool:
    """Клиент отменяет свою запись: время освобождается, мастеру приходит уведомление."""
    changed = await db.set_status(booking.id, "cancelled", from_statuses=ACTIVE, cancelled_by="client")
    if changed:
        await refresh_master_cards(bot, db, settings, booking.id)
        booking = await db.get_booking(booking.id)
        await notify_masters(bot, db, settings, booking, lambda: T.master_client_cancelled(booking, today(settings)))
    return changed


# ── мастер ───────────────────────────────────────────────────────────────


def scope_for(settings: Settings, user_id: int) -> int | None:
    """Мастер видит всё. В демо остальные видят свои записи и демонстрационные примеры."""
    return None if settings.is_admin(user_id) else user_id


def can_manage(settings: Settings, user_id: int, booking: Booking) -> bool:
    if booking.salon_id != settings.salon_id:   # запись другого мастера
        return False
    if settings.is_admin(user_id):
        return True
    return settings.demo_mode and user_id in (booking.user_id, booking.created_by)


async def open_requests(db: Database, settings: Settings, scope_user: int | None) -> list[Booking]:
    """Заявки, которые ждут решения мастера прямо сейчас."""
    now = now_local(settings.tz)
    return await db.pending(now.date().isoformat(), minutes_of(now), scope_user, settings.salon_id)


async def decide(bot: Bot, db: Database, settings: Settings, salon: Salon, booking: Booking, accept: bool) -> bool:
    """Подтверждает или отклоняет заявку. False — её уже обработали или время визита прошло."""
    changed = not unanswered(booking, settings.tz) and await db.set_status(
        booking.id, "confirmed" if accept else "declined", from_statuses=("pending",))
    await refresh_master_cards(bot, db, settings, booking.id)
    if changed:
        booking = await db.get_booking(booking.id)
        if booking.user_id > 0:
            d0 = today(settings)
            async with speaking_to(db, booking.user_id):
                if accept:
                    await safe_send(bot, booking.user_id, T.client_confirmed(booking, salon, d0), K.confirmed_kb(booking.id))
                else:
                    await safe_send(bot, booking.user_id, T.client_declined(booking, d0), K.declined_kb(booking.id))
    return changed


async def cancel_by_master(bot: Bot, db: Database, settings: Settings, booking: Booking) -> bool:
    """Мастер отменяет запись: время освобождается, клиенту приходит уведомление."""
    changed = await db.set_status(booking.id, "cancelled", from_statuses=ACTIVE, cancelled_by="master")
    await refresh_master_cards(bot, db, settings, booking.id)
    if changed and booking.user_id > 0:
        booking = await db.get_booking(booking.id)
        async with speaking_to(db, booking.user_id):
            await safe_send(bot, booking.user_id, T.client_cancelled_by_master(booking, today(settings)),
                            K.declined_kb(booking.id))
    return changed


async def master_free_starts(db: Database, settings: Settings, salon: Salon, user_id: int,
                             combo: Combo, d: date) -> list[int]:
    """Свободное время для записи, которую мастер добавляет сам: без запаса «за час», но не в прошлом."""
    schedule = await load_schedule(db, salon, owner_for(settings, user_id))
    busy = await db.busy_intervals(d.isoformat(), settings.salon_id) + schedule.closed(d)
    return free_starts(schedule.hours(d), d, combo.duration, busy, now_local(settings.tz),
                       step=settings.slot_step, lead_minutes=0)


async def create_manual(db: Database, settings: Settings, salon: Salon, user_id: int, combo: Combo,
                        d: date, start: int, name: str, phone: str) -> Booking:
    """Запись, которую мастер добавил сам (клиент позвонил или написал). Сразу подтверждена."""
    if not salon.is_open:
        raise Closed
    if start not in await master_free_starts(db, settings, salon, user_id, combo, d):
        raise SlotTaken
    booking_id = await db.create_booking(
        user_id=0, username=None, client_name=name, phone=phone,
        service_id=combo.id, service_title=combo.title, price=combo.price, duration=combo.duration,
        day=d.isoformat(), start_min=start, status="confirmed", created_by=user_id,
        salon_id=settings.salon_id, currency=combo.currency,
    )
    return await db.get_booking(booking_id)
