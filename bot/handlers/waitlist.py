"""Кнопки под сообщением «Освободилось время»: занять его или больше не ждать."""

from __future__ import annotations

from datetime import date

from aiogram import F, Router
from aiogram.types import CallbackQuery

from .. import keyboards as K
from .. import prepay
from .. import texts as T
from ..actions import Closed, TooMany, book_as_client
from ..config import Settings
from ..db import Database, SlotTaken
from ..i18n import _
from ..places import follow
from ..salon import Salon
from ..ui import show, today
from ..waitlist import MAX_TIMES, options

router = Router(name="waitlist")


@router.callback_query(K.Hot.filter(F.action == "take"))
async def on_take(cb: CallbackQuery, callback_data: K.Hot, db: Database, settings: Settings, salon: Salon) -> None:
    w = await db.wait(callback_data.id)
    if w is None or w.user_id != cb.from_user.id:
        return await cb.answer(_("Это предложение уже неактуально"), show_alert=True)
    settings, salon = await follow(db, settings, salon, w)
    combo, _starts = await options(db, settings, salon, w)
    if combo is None:
        return await cb.answer(_("Такой услуги нет"), show_alert=True)
    try:
        booking = await book_as_client(
            cb.bot, db, settings, salon, user_id=w.user_id, username=cb.from_user.username, combo=combo,
            d=date.fromisoformat(w.day), start=callback_data.m, name=w.name, phone=w.phone, source="wait",
        )
    except TooMany:
        return await cb.answer(T.too_many_alert(settings.max_active_per_user), show_alert=True)
    except Closed:
        return await cb.answer(_("Сейчас мастер не принимает онлайн-запись"), show_alert=True)
    except SlotTaken:
        _combo, left = await options(db, settings, salon, w)
        await show(cb, T.hot_offer(w, combo.title, today(settings)) if left else T.hot_missed(w, today(settings)),
                   K.hot_kb(w.id, left[:MAX_TIMES]))
        return await cb.answer(_("Это время уже заняли"), show_alert=True)
    await show(cb, T.booking_sent(booking, today(settings), await prepay.details_of(db, booking)), K.sent_kb(booking))
    await cb.answer(_("Успели! Время ваше"))


@router.callback_query(K.Hot.filter(F.action == "leave"))
async def on_leave(cb: CallbackQuery, callback_data: K.Hot, db: Database) -> None:
    await db.drop_wait(callback_data.id, cb.from_user.id)
    await show(cb, T.hot_left(), K.after_booking_kb())
    await cb.answer()
