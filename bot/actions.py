"""Действия с записями, общие для бота и мини-приложения.

Запись, подтверждение, отклонение и отмена идут через одни и те же функции, поэтому уведомления
одинаковые, а карточки заявок в чате мастера обновляются, откуда бы ни нажали кнопку —
из чата с ботом или из мини-приложения.
"""

from __future__ import annotations

from datetime import date

from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup

from . import keyboards as K
from . import texts as T
from .config import Settings
from .db import ACTIVE, Booking, Database, SlotTaken
from .earned import source_of
from . import prepay
from .paws import discount_for, with_discount
from .salon import Combo, Salon
from .schedule import load_schedule, owner_for
from .slots import available_starts
from .ui import notify_masters, refresh_master_cards, safe_send, send_master_cards, speaking_to, today
from .utils import free_starts, minutes_of, now_local, start_dt, unanswered
from .waitlist import offer_day


async def answer_to_client(db: Database, settings: Settings, salon: Salon, booking: Booking) -> tuple[str, InlineKeyboardMarkup]:
    """Что ответить клиенту сразу после записи: ждём мастера, нужна предоплата или всё уже подтверждено."""
    if booking.status == "confirmed":
        return T.client_confirmed(booking, salon, today(settings)), K.confirmed_kb(booking.id)
    return T.booking_sent(booking, today(settings), await prepay.details_of(db, booking)), K.sent_kb(booking)


async def confirms_itself(db: Database, settings: Settings) -> bool:
    """Мастер выбрал подтверждать новые записи автоматически."""
    account = await db.account(settings.salon_id) if settings.salon_id else None
    return bool(account and account.auto)


class TooMany(Exception):
    """У клиента уже максимум активных записей."""

    def __init__(self, upcoming: list[Booking]) -> None:
        super().__init__("too many active bookings")
        self.upcoming = upcoming


class Closed(Exception):
    """У мастера закончилась подписка: новые записи не принимаются, старые остаются в силе."""


# ── клиент ───────────────────────────────────────────────────────────────


async def book_as_client(bot: Bot, db: Database, settings: Settings, salon: Salon, *, user_id: int,
                         username: str | None, combo: Combo, d: date, start: int, name: str, phone: str,
                         confirm_in_chat: bool = False, source: str | None = None) -> Booking:
    """Клиент записывается: проверки, заявка в базе, карточка мастеру. SlotTaken / TooMany / Closed — отказ.

    confirm_in_chat — ответить клиенту и в чат с ботом (когда записались из мини-приложения).
    Если мастер выбрал подтверждать записи автоматически, запись сразу подтверждена.
    """
    if not salon.can_book:   # подписка закончилась или мастер заблокировал этого клиента
        raise Closed
    now = now_local(settings.tz)
    upcoming = await db.user_upcoming(user_id, now.date().isoformat(), minutes_of(now), settings.salon_id)
    if len(upcoming) >= settings.max_active_per_user:
        raise TooMany(upcoming)
    if start not in await available_starts(db, settings, salon, combo, d, user_id):
        raise SlotTaken
    percent = await discount_for(db, settings, user_id)
    price = with_discount(combo.price, percent)
    ask = await prepay.amount_for(db, settings, user_id, phone, price)
    # с предоплатой запись ждёт мастера в любом случае: только он видит, пришли ли деньги
    sure = not ask and await confirms_itself(db, settings)
    until = prepay.deadline(now, start_dt(d, start, settings.tz), (await db.prepay(settings.salon_id)).hours) if ask else None
    booking_id = await db.create_booking(
        user_id=user_id, username=username, client_name=name, phone=phone, service_id=combo.id,
        service_title=combo.title, price=price, duration=combo.duration,
        day=d.isoformat(), start_min=start, salon_id=settings.salon_id, currency=combo.currency,
        discount=percent, source=await source_of(db, settings, user_id, source),
        prepay=ask, pay_until=until, status="confirmed" if sure else "pending",
    )
    await db.drop_wait_for_day(settings.salon_id, user_id, d.isoformat())   # дождался
    booking = await db.get_booking(booking_id)
    if confirm_in_chat:
        await safe_send(bot, user_id, *await answer_to_client(db, settings, salon, booking))
    await send_master_cards(bot, db, settings, booking)
    return booking


async def mark_paid(bot: Bot, db: Database, settings: Settings, booking: Booking) -> bool:
    """Клиент отметил, что перевёл предоплату: мастеру приходит новая карточка с кнопкой «Деньги пришли»."""
    if booking.status != "pending" or unanswered(booking, settings.tz):
        return False
    changed = await db.set_prepay_state(booking.id, "sent", from_states=("asked",))
    if changed:
        await refresh_master_cards(bot, db, settings, booking.id)
        await send_master_cards(bot, db, settings, await db.get_booking(booking.id))
    return changed


async def cancel_unpaid(bot: Bot, db: Database, settings: Settings, salon: Salon, booking: Booking) -> bool:
    """Срок вышел, а перевод не отмечен: время достаётся другим, клиент и мастер узнают сразу."""
    changed = await db.cancel_unpaid(booking.id)
    if changed:
        await refresh_master_cards(bot, db, settings, booking.id)
        booking = await db.get_booking(booking.id)
        async with speaking_to(db, booking.user_id):
            await safe_send(bot, booking.user_id, T.client_unpaid(booking, today(settings), salon), K.unpaid_kb(settings, booking.id))
        told = await offer_day(bot, db, settings, salon, booking.day, skip_user=booking.user_id)
        await notify_masters(bot, db, settings, booking, lambda: T.master_client_cancelled(booking, today(settings), told))
    return changed


async def cancel_by_client(bot: Bot, db: Database, settings: Settings, salon: Salon, booking: Booking) -> bool:
    """Клиент отменяет свою запись: время достаётся тем, кто его ждал, мастеру приходит уведомление."""
    changed = await db.set_status(booking.id, "cancelled", from_statuses=ACTIVE, cancelled_by="client")
    if changed:
        await refresh_master_cards(bot, db, settings, booking.id)
        booking = await db.get_booking(booking.id)
        told = await offer_day(bot, db, settings, salon, booking.day, skip_user=booking.user_id)
        await notify_masters(bot, db, settings, booking, lambda: T.master_client_cancelled(booking, today(settings), told))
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


async def decide(bot: Bot, db: Database, settings: Settings, salon: Salon, booking: Booking, accept: bool,
                 prepaid: bool = True) -> bool:
    """Подтверждает или отклоняет заявку. False — её уже обработали или время визита прошло.

    Если мастер просил предоплату, подтверждение значит «деньги пришли»; prepaid=False — принимает без неё.
    """
    changed = not unanswered(booking, settings.tz) and await db.set_status(
        booking.id, "confirmed" if accept else "declined", from_statuses=("pending",))
    if changed and accept:
        await db.set_prepay_state(booking.id, "got" if prepaid else "off", from_states=prepay.OPEN)
    await refresh_master_cards(bot, db, settings, booking.id)
    if changed:
        booking = await db.get_booking(booking.id)
        if booking.user_id > 0:
            d0 = today(settings)
            async with speaking_to(db, booking.user_id):
                if accept:
                    await safe_send(bot, booking.user_id, T.client_confirmed(booking, salon, d0), K.confirmed_kb(booking.id))
                else:
                    await safe_send(bot, booking.user_id, T.client_declined(booking, d0, salon), K.declined_kb(settings, booking.id))
        if not accept:
            await offer_day(bot, db, settings, salon, booking.day, skip_user=booking.user_id)
    return changed


async def cancel_by_master(bot: Bot, db: Database, settings: Settings, salon: Salon, booking: Booking) -> bool:
    """Мастер отменяет запись: время освобождается, клиенту приходит уведомление."""
    changed = await db.set_status(booking.id, "cancelled", from_statuses=ACTIVE, cancelled_by="master")
    await refresh_master_cards(bot, db, settings, booking.id)
    if changed and booking.user_id > 0:
        booking = await db.get_booking(booking.id)
        async with speaking_to(db, booking.user_id):
            await safe_send(bot, booking.user_id, T.client_cancelled_by_master(booking, today(settings), salon),
                            K.declined_kb(settings, booking.id))
    if changed:
        await offer_day(bot, db, settings, salon, booking.day, skip_user=booking.user_id)
    return changed


async def set_no_show(db: Database, settings: Settings, booking: Booking, value: bool) -> bool:
    """«Не пришёл» и обратно. Можно, когда визит уже начался; клиенту об этом не пишем."""
    if start_dt(booking.day, booking.start_min, settings.tz) > now_local(settings.tz):
        return False
    return await db.set_no_show(booking.id, value)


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
    percent = await discount_for(db, settings, 0, phone)
    booking_id = await db.create_booking(
        user_id=0, username=None, client_name=name, phone=phone, service_id=combo.id,
        service_title=combo.title, price=with_discount(combo.price, percent), duration=combo.duration,
        day=d.isoformat(), start_min=start, status="confirmed", created_by=user_id,
        salon_id=settings.salon_id, currency=combo.currency, discount=percent,
    )
    return await db.get_booking(booking_id)
