"""Кнопки под приглашением «Есть свободное время»: записаться на те же услуги одним нажатием."""

from __future__ import annotations

from datetime import date

from aiogram import Router
from aiogram.types import CallbackQuery

from .. import keyboards as K
from .. import prepay
from .. import texts as T
from ..actions import Closed, TooMany, book_as_client
from ..config import Settings
from ..db import Database, SlotTaken
from ..fill import pick_times
from ..i18n import _
from ..places import follow
from ..salon import Salon
from ..slots import available_starts
from ..ui import show, today

router = Router(name="fill")


@router.callback_query(K.Fill.filter())
async def on_take(cb: CallbackQuery, callback_data: K.Fill, db: Database, settings: Settings, salon: Salon) -> None:
    last = await db.get_booking(callback_data.id)
    if last is None or last.user_id != cb.from_user.id:
        return await cb.answer(_("Это предложение уже неактуально"), show_alert=True)
    settings, salon = await follow(db, settings, salon, last)
    combo, d = salon.combo(last.service_id.split(",")), date.fromisoformat(callback_data.day)
    if combo is None:
        return await cb.answer(_("Такой услуги нет"), show_alert=True)
    try:
        booking = await book_as_client(
            cb.bot, db, settings, salon, user_id=last.user_id, username=cb.from_user.username, combo=combo,
            d=d, start=callback_data.m, name=last.client_name, phone=last.phone, source="fill",
        )
    except TooMany:
        return await cb.answer(T.too_many_alert(settings.max_active_per_user), show_alert=True)
    except Closed:
        return await cb.answer(_("Сейчас мастер не принимает онлайн-запись"), show_alert=True)
    except SlotTaken:
        left = await available_starts(db, settings, salon, combo, d, last.user_id)
        await show(cb, T.fill_offer(last, combo.title, salon, d, today(settings)) if left else T.fill_missed(),
                   K.fill_kb(settings, last.id, d, pick_times(left)))
        return await cb.answer(_("Это время уже заняли"), show_alert=True)
    await show(cb, T.booking_sent(booking, today(settings), await prepay.details_of(db, booking)), K.sent_kb(booking))
    await cb.answer()
