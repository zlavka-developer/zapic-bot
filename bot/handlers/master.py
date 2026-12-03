"""Панель мастера: расписание, заявки, подтверждение и отклонение."""

from __future__ import annotations

from datetime import date, timedelta

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from .. import keyboards as K
from .. import texts as T
from ..config import Settings
from ..db import Booking, Database
from ..emoji import E
from ..salon import Salon
from ..schedule import Schedule, schedule_for
from ..ui import refresh_master_cards, remove_reply_keyboard, safe_send, show, today
from ..utils import esc, fmt_date, fmt_price, free_windows, hm, now_local, plural, start_dt
from .states import BookingForm

router = Router(name="master")


def scope_for(settings: Settings, user_id: int) -> int | None:
    """Мастер видит всё. В демо остальные видят свои записи и демонстрационные примеры."""
    return None if settings.is_admin(user_id) else user_id


def can_manage(settings: Settings, user_id: int, booking: Booking) -> bool:
    return settings.is_admin(user_id) or (settings.demo_mode and booking.user_id == user_id)


def _status_icon(b: Booking) -> str:
    return str(E.verified if b.status == "confirmed" else E.pending)


def _booking_line(b: Booking, compact: bool = False) -> str:
    sample = " <i>(пример)</i>" if b.is_demo_sample else ""
    if compact:  # неделя: одна строка на запись, чтобы влезть в лимит сообщения
        return f"{_status_icon(b)} <b>{hm(b.start_min)}</b> {esc(b.service_title)} — {esc(b.client_name)}{sample}"
    phone = f" · {esc(b.phone)}" if not b.is_demo_sample else ""
    return (
        f"{_status_icon(b)} <b>{hm(b.start_min)}–{hm(b.end_min)}</b> {esc(b.service_title)}\n"
        f"      {esc(b.client_name)}{sample}{phone}"
    )


# ── панель ───────────────────────────────────────────────────────────────


async def render_panel(event: CallbackQuery | Message, db: Database, settings: Settings) -> None:
    uid = event.from_user.id
    scope = scope_for(settings, uid)
    d0 = today(settings)
    week = await db.bookings_between(d0.isoformat(), (d0 + timedelta(days=6)).isoformat(), scope)
    today_list = [b for b in week if b.day == d0.isoformat()]
    pending = await db.pending(d0.isoformat(), scope)
    revenue = sum(b.price for b in week)

    text = f"{E.briefcase} <b>Панель мастера</b>\n"
    if settings.demo_mode and scope is not None:
        text += (
            f"\n{E.robot} <i>Демо-режим: вы видите свои тестовые записи и несколько примеров. "
            f"Настоящий мастер видит здесь всех клиентов.</i>\n"
        )
    text += (
        f"\n{E.sun} Сегодня: <b>{plural(len(today_list), 'запись', 'записи', 'записей')}</b>"
        f"\n{E.calendar} На 7 дней: <b>{plural(len(week), 'запись', 'записи', 'записей')}</b>"
        f"\n{E.pending} Ждут подтверждения: <b>{len(pending)}</b>"
        f"\n{E.growth} Ожидаемая выручка за 7 дней: <b>{fmt_price(revenue)}</b>"
    )
    await show(event, text, K.master_panel_kb(len(pending), settings.demo_mode))


async def _guard(cb: CallbackQuery, settings: Settings) -> bool:
    if settings.can_open_panel(cb.from_user.id):
        return True
    await cb.answer("Раздел доступен только мастеру", show_alert=True)
    return False


@router.message(Command("master"))
async def cmd_master(message: Message, state: FSMContext, db: Database, settings: Settings) -> None:
    if not settings.can_open_panel(message.from_user.id):
        await message.answer(f"{E.lock} Панель доступна только мастеру.")
        return
    if await state.get_state() == BookingForm.phone.state:
        await remove_reply_keyboard(message.bot, message.chat.id)
    await state.clear()
    await render_panel(message, db, settings)


@router.callback_query(K.Master.filter(F.action == "panel"))
async def on_panel(cb: CallbackQuery, state: FSMContext, db: Database, settings: Settings) -> None:
    if not await _guard(cb, settings):
        return
    await state.clear()
    await render_panel(cb, db, settings)
    await cb.answer()


# ── расписание ───────────────────────────────────────────────────────────


def _day_block(schedule: Schedule, d: date, bookings: list[Booking], d0: date, compact: bool = False) -> str:
    head = f"<b>{fmt_date(d, d0).capitalize()}</b>"
    if schedule.hours(d) is None and not bookings:
        return f"{head} — выходной"
    if not bookings:
        return f"{head} — записей нет"
    lines = [f"{head} — {plural(len(bookings), 'запись', 'записи', 'записей')}"]
    lines += [_booking_line(b, compact) for b in bookings]
    return "\n".join(lines)


@router.callback_query(K.Master.filter(F.action == "today"))
async def on_today(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon) -> None:
    if not await _guard(cb, settings):
        return
    d0 = today(settings)
    scope = scope_for(settings, cb.from_user.id)
    bookings = await db.bookings_between(d0.isoformat(), d0.isoformat(), scope)
    # «Свободно» считаем по всем активным записям дня, а не только видимым в демо
    schedule = await schedule_for(db, settings, salon, cb.from_user.id)
    all_busy = await db.busy_intervals(d0.isoformat()) + schedule.blocked(d0)
    text = f"{E.sun} <b>Расписание на сегодня</b>\n\n" + _day_block(schedule, d0, bookings, d0)
    if schedule.hours(d0) is not None:
        windows = free_windows(schedule.hours(d0), all_busy)
        text += "\n\n" + (f"{E.eye} Свободно: " + ", ".join(f"{hm(s)}–{hm(e)}" for s, e in windows)
                          if windows else f"{E.lock} Свободных окон нет")
    await show(cb, text, K.master_back_kb())
    await cb.answer()


@router.callback_query(K.Master.filter(F.action == "week"))
async def on_week(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon) -> None:
    if not await _guard(cb, settings):
        return
    d0 = today(settings)
    scope = scope_for(settings, cb.from_user.id)
    bookings = await db.bookings_between(d0.isoformat(), (d0 + timedelta(days=6)).isoformat(), scope)
    schedule = await schedule_for(db, settings, salon, cb.from_user.id)
    blocks = []
    for i in range(7):
        d = d0 + timedelta(days=i)
        blocks.append(_day_block(schedule, d, [b for b in bookings if b.day == d.isoformat()], d0, compact=True))
    text = f"{E.calendar} <b>Расписание на неделю</b>\n\n" + "\n\n".join(blocks)
    await show(cb, text, K.master_back_kb())
    await cb.answer()


# ── заявки ───────────────────────────────────────────────────────────────


async def render_pending(cb: CallbackQuery, db: Database, settings: Settings, prefix: str = "") -> None:
    d0 = today(settings)
    pending = await db.pending(d0.isoformat(), scope_for(settings, cb.from_user.id))
    if not pending:
        text = f"{E.pending} <b>Ждут подтверждения</b>\n\nНовых заявок нет {E.check_circle}"
    else:
        parts = [f"{E.pending} <b>Ждут подтверждения</b>"]
        for b in pending:
            parts.append(
                f"<b>#{b.id} · {fmt_date(b.day, d0)}, {hm(b.start_min)}–{hm(b.end_min)}</b>\n"
                f"{E.brush} {esc(b.service_title)} · {fmt_price(b.price)}\n"
                f"{E.person_circle} {T.client_link(b)} · {esc(b.phone)}"
            )
        text = "\n\n".join(parts)
    if prefix:
        text = prefix + "\n\n" + text
    await show(cb, text, K.master_pending_kb(pending))


@router.callback_query(K.Master.filter(F.action == "pending"))
async def on_pending(cb: CallbackQuery, db: Database, settings: Settings) -> None:
    if not await _guard(cb, settings):
        return
    await render_pending(cb, db, settings)
    await cb.answer()


@router.callback_query(K.Master.filter(F.action.in_({"accept", "decline"})))
async def on_decide(cb: CallbackQuery, callback_data: K.Master, db: Database, settings: Settings, salon: Salon) -> None:
    booking = await db.get_booking(callback_data.id)
    if booking is None or not can_manage(settings, cb.from_user.id, booking):
        return await cb.answer("Недостаточно прав для этой заявки", show_alert=True)

    accept = callback_data.action == "accept"
    changed = await db.set_status(booking.id, "confirmed" if accept else "declined", from_statuses=("pending",))
    cards = await db.master_cards(booking.id)
    is_card = any(chat == cb.message.chat.id and mid == cb.message.message_id for chat, mid, _ in cards) \
        if cb.message else False

    if not changed:
        await cb.answer("Заявка уже обработана", show_alert=True)
    else:
        await cb.answer("Запись подтверждена" if accept else "Запись отклонена")
    await refresh_master_cards(cb.bot, db, settings, booking.id)
    if not is_card:
        prefix = ""
        if changed:
            prefix = (f"{E.verified} Запись #{booking.id} подтверждена" if accept
                      else f"{E.cross} Запись #{booking.id} отклонена")
        await render_pending(cb, db, settings, prefix=prefix)
    if not changed:
        return

    booking = await db.get_booking(booking.id)
    if booking.user_id > 0:
        d0 = today(settings)
        if accept:
            await safe_send(cb.bot, booking.user_id, T.client_confirmed(booking, salon, d0), K.confirmed_kb())
        else:
            await safe_send(cb.bot, booking.user_id, T.client_declined(booking, d0), K.declined_kb(booking.id))


# ── демо: напоминание прямо сейчас ───────────────────────────────────────


@router.callback_query(K.Master.filter(F.action == "remind"))
async def on_test_reminder(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon) -> None:
    if not await _guard(cb, settings):
        return
    d0 = today(settings)
    upcoming = await db.bookings_between(d0.isoformat(), "9999-12-31", cb.from_user.id, statuses=("confirmed",))
    now = now_local(settings.tz)
    own = [b for b in upcoming if b.user_id == cb.from_user.id and start_dt(b.day, b.start_min, settings.tz) > now]
    if not own:
        return await cb.answer(
            "Сначала запишитесь и подтвердите заявку в панели — потом пришлю напоминание.", show_alert=True
        )
    b = own[0]
    await cb.answer("Отправляю напоминание")
    await safe_send(cb.bot, cb.from_user.id, T.reminder(b, salon, d0), K.reminder_kb(b.id))
