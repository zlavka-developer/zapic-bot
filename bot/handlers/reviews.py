"""После визита: оценка и отзыв, раздел «Отзывы», «Пора снова к мастеру» → «Не напоминать»."""

from __future__ import annotations

import contextlib

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from .. import keyboards as K
from .. import reviews as R
from .. import texts as T
from ..config import Settings
from ..db import Database
from ..i18n import _
from ..places import place_of
from ..salon import Salon
from ..ui import notify_masters, show, today
from .states import ReviewForm

router = Router(name="reviews")

MAX_REVIEW = 1000


@router.callback_query(K.Rate.filter(F.action == "rate"))
async def on_rate(cb: CallbackQuery, callback_data: K.Rate, state: FSMContext,
                  db: Database, settings: Settings, salon: Salon) -> None:
    booking = await db.get_booking(callback_data.id)
    if booking is None or booking.user_id != cb.from_user.id or booking.status != "confirmed" \
            or not 1 <= callback_data.n <= 5:
        return await cb.answer(_("Эта запись уже неактивна"), show_alert=True)
    rating = callback_data.n
    is_new = await db.save_rating(booking, rating)
    msg = await show(cb, T.review_rated(rating), K.review_skip_kb(booking.id))
    await state.set_state(ReviewForm.text)
    await state.update_data(review_id=booking.id, review_msg=msg.message_id if msg else None)
    await cb.answer(_("Спасибо!"))
    if is_new:
        settings, _salon = await place_of(db, settings, salon, booking)
        d0 = today(settings)
        await notify_masters(cb.bot, db, settings, booking, lambda: T.master_review(booking, rating, d0))


async def _finish(event: Message | CallbackQuery, state: FSMContext, settings: Settings, booking_id: int) -> None:
    await state.clear()
    if isinstance(event, CallbackQuery):
        await show(event, T.review_thanks(), K.again_kb(settings, booking_id))
    else:
        await event.answer(T.review_thanks(), reply_markup=K.again_kb(settings, booking_id))


@router.callback_query(K.Rate.filter(F.action == "skip"))
async def on_skip(cb: CallbackQuery, callback_data: K.Rate, state: FSMContext, db: Database,
                  settings: Settings) -> None:
    booking = await db.get_booking(callback_data.id)
    if booking is None or booking.user_id != cb.from_user.id:
        return await cb.answer(_("Эта запись уже неактивна"), show_alert=True)
    await _finish(cb, state, settings, booking.id)
    await cb.answer()


@router.message(ReviewForm.text)
async def on_review_text(message: Message, state: FSMContext, db: Database, settings: Settings,
                         salon: Salon) -> None:
    data = await state.get_data()
    booking = await db.get_booking(int(data.get("review_id") or 0))
    review = await db.get_review(booking.id) if booking else None
    if booking is None or review is None or booking.user_id != message.from_user.id:
        await state.clear()
        return
    text = (message.text or "").strip()
    if len(text) < 2 or len(text) > MAX_REVIEW:
        await message.answer(T.review_bad_text(), reply_markup=K.review_skip_kb(booking.id))
        return
    await db.save_review_text(booking.id, text)
    if data.get("review_msg"):  # у прежнего сообщения убираем «Пропустить»
        with contextlib.suppress(TelegramAPIError):
            await message.bot.edit_message_reply_markup(chat_id=message.chat.id, message_id=data["review_msg"],
                                                        reply_markup=None)
    await _finish(message, state, settings, booking.id)
    settings, _salon = await place_of(db, settings, salon, booking)
    await notify_masters(message.bot, db, settings, booking,
                         lambda: T.master_review_comment(booking, review.rating, text))


@router.callback_query(K.Menu.filter(F.action == "reviews"))
async def on_reviews(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon) -> None:
    d0 = today(settings)
    found = await R.for_clients(db, settings, salon, cb.from_user.id, d0)
    await show(cb, T.reviews_page(found.items, found.count, found.avg, d0), K.reviews_kb(settings))
    await cb.answer()


@router.callback_query(K.Again.filter(F.action == "off"))
async def on_return_off(cb: CallbackQuery, db: Database, settings: Settings) -> None:
    await db.set_no_return(cb.from_user.id)
    await show(cb, T.return_off(), K.empty_my_kb(settings))
    await cb.answer()
