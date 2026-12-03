"""Действия с записями, общие для бота и кабинета мастера (Mini App).

Подтверждение, отклонение и отмена записи идут через одни и те же функции, поэтому клиент
получает одинаковые уведомления, а карточки заявок в чате мастера обновляются, откуда бы
мастер ни нажал кнопку.
"""

from __future__ import annotations

from datetime import date

from aiogram import Bot

from . import keyboards as K
from . import texts as T
from .config import Settings
from .db import ACTIVE, Booking, Database, SlotTaken
from .salon import Combo, Salon
from .schedule import load_schedule, owner_for
from .ui import refresh_master_cards, safe_send, today
from .utils import free_starts, now_local


def scope_for(settings: Settings, user_id: int) -> int | None:
    """Мастер видит всё. В демо остальные видят свои записи и демонстрационные примеры."""
    return None if settings.is_admin(user_id) else user_id


def can_manage(settings: Settings, user_id: int, booking: Booking) -> bool:
    if settings.is_admin(user_id):
        return True
    return settings.demo_mode and user_id in (booking.user_id, booking.created_by)


async def decide(bot: Bot, db: Database, settings: Settings, salon: Salon, booking: Booking, accept: bool) -> bool:
    """Подтверждает или отклоняет заявку. False — заявку уже обработали раньше."""
    changed = await db.set_status(booking.id, "confirmed" if accept else "declined", from_statuses=("pending",))
    await refresh_master_cards(bot, db, settings, booking.id)
    if changed:
        booking = await db.get_booking(booking.id)
        if booking.user_id > 0:
            d0 = today(settings)
            if accept:
                await safe_send(bot, booking.user_id, T.client_confirmed(booking, salon, d0), K.confirmed_kb())
            else:
                await safe_send(bot, booking.user_id, T.client_declined(booking, d0), K.declined_kb(booking.id))
    return changed


async def cancel_by_master(bot: Bot, db: Database, settings: Settings, booking: Booking) -> bool:
    """Мастер отменяет запись: время освобождается, клиенту приходит уведомление."""
    changed = await db.set_status(booking.id, "cancelled", from_statuses=ACTIVE, cancelled_by="master")
    await refresh_master_cards(bot, db, settings, booking.id)
    if changed and booking.user_id > 0:
        booking = await db.get_booking(booking.id)
        await safe_send(bot, booking.user_id, T.client_cancelled_by_master(booking, today(settings)),
                        K.declined_kb(booking.id))
    return changed


async def master_free_starts(db: Database, settings: Settings, salon: Salon, user_id: int,
                             combo: Combo, d: date) -> list[int]:
    """Свободное время для записи, которую мастер добавляет сам: без запаса «за час», но не в прошлом."""
    schedule = await load_schedule(db, salon, owner_for(settings, user_id))
    busy = await db.busy_intervals(d.isoformat()) + schedule.blocked(d)
    return free_starts(schedule.hours(d), d, combo.duration, busy, now_local(settings.tz),
                       step=settings.slot_step, lead_minutes=0)


async def create_manual(db: Database, settings: Settings, salon: Salon, user_id: int, combo: Combo,
                        d: date, start: int, name: str, phone: str) -> Booking:
    """Запись, которую мастер добавил сам (клиент позвонил или написал). Сразу подтверждена."""
    if start not in await master_free_starts(db, settings, salon, user_id, combo, d):
        raise SlotTaken
    booking_id = await db.create_booking(
        user_id=0, username=None, client_name=name, phone=phone,
        service_id=combo.id, service_title=combo.title, price=combo.price, duration=combo.duration,
        day=d.isoformat(), start_min=start, status="confirmed", created_by=user_id,
    )
    return await db.get_booking(booking_id)
