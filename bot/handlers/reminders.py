"""Ответы клиента на напоминание: «Приду» / «Отменить»."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.types import CallbackQuery

from .. import keyboards as K
from .. import texts as T
from ..config import Settings
from ..db import Database
from ..i18n import _
from ..places import follow
from ..salon import Salon
from ..ui import notify_masters, refresh_master_cards, show, today

router = Router(name="reminders")


@router.callback_query(K.Remind.filter(F.action == "yes"))
async def on_coming(cb: CallbackQuery, callback_data: K.Remind, db: Database, settings: Settings,
                    salon: Salon) -> None:
    booking = await db.get_booking(callback_data.id)
    if booking is None or booking.user_id != cb.from_user.id or booking.status != "confirmed":
        return await cb.answer(_("Эта запись уже неактивна"), show_alert=True)
    settings, _salon = await follow(db, settings, salon, booking)
    d0 = today(settings)
    first_time = booking.client_answer != "coming"
    await db.set_client_answer(booking.id, "coming")
    await show(cb, T.reminder_coming(booking, d0), K.after_booking_kb())
    await cb.answer(_("Спасибо! Ждём вас"))
    if first_time:
        booking = await db.get_booking(booking.id)
        await refresh_master_cards(cb.bot, db, settings, booking.id)
        await notify_masters(cb.bot, db, settings, booking, lambda: T.master_client_coming(booking, d0))


@router.callback_query(K.Remind.filter(F.action == "no"))
async def on_not_coming(cb: CallbackQuery, callback_data: K.Remind, db: Database, settings: Settings,
                        salon: Salon) -> None:
    booking = await db.get_booking(callback_data.id)
    if booking is None or booking.user_id != cb.from_user.id or booking.status not in ("pending", "confirmed"):
        return await cb.answer(_("Эта запись уже неактивна"), show_alert=True)
    settings, _salon = await follow(db, settings, salon, booking)
    await show(cb, T.cancel_ask(booking, today(settings)), K.cancel_confirm_kb(booking.id))
    await cb.answer()
