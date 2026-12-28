"""«Мои записи»: просмотр и отмена."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from .. import keyboards as K
from .. import texts as T
from ..actions import cancel_by_client
from ..config import Settings
from ..db import ACTIVE, Database
from ..places import follow
from ..salon import Salon
from ..ui import remove_reply_keyboard, show, today
from ..utils import minutes_of, now_local
from ..i18n import _
from .states import BookingForm

router = Router(name="my_bookings")


async def render_my(event: CallbackQuery | Message, db: Database, settings: Settings, prefix: str = "") -> None:
    now = now_local(settings.tz)
    bookings = await db.user_upcoming(event.from_user.id, now.date().isoformat(), minutes_of(now), settings.salon_id)
    text = T.my_bookings(bookings, now.date())
    if prefix:
        text = prefix + "\n\n" + text
    await show(event, text, K.my_bookings_kb(bookings) if bookings else K.empty_my_kb())


@router.message(Command("my"))
async def cmd_my(message: Message, state: FSMContext, db: Database, settings: Settings) -> None:
    if await state.get_state() == BookingForm.phone.state:
        await remove_reply_keyboard(message.bot, message.chat.id)
    await state.clear()
    await render_my(message, db, settings)


@router.callback_query(K.Menu.filter(F.action == "my"))
async def on_my(cb: CallbackQuery, state: FSMContext, db: Database, settings: Settings) -> None:
    await state.clear()
    await render_my(cb, db, settings)
    await cb.answer()


@router.callback_query(K.My.filter(F.action == "ask"))
async def on_cancel_ask(cb: CallbackQuery, callback_data: K.My, db: Database, settings: Settings,
                        salon: Salon) -> None:
    booking = await db.get_booking(callback_data.id)
    if booking is None or booking.user_id != cb.from_user.id or booking.status not in ACTIVE:
        await cb.answer(_("Эта запись уже неактивна"), show_alert=True)
        return await render_my(cb, db, settings)
    settings, _salon = await follow(db, settings, salon, booking)
    await show(cb, T.cancel_ask(booking, today(settings)), K.cancel_confirm_kb(booking.id))
    await cb.answer()


@router.callback_query(K.My.filter(F.action == "keep"))
async def on_cancel_keep(cb: CallbackQuery, db: Database, settings: Settings) -> None:
    await render_my(cb, db, settings)
    await cb.answer(_("Запись сохранена"))


@router.callback_query(K.My.filter(F.action == "yes"))
async def on_cancel_yes(cb: CallbackQuery, callback_data: K.My, db: Database, settings: Settings,
                        salon: Salon) -> None:
    booking = await db.get_booking(callback_data.id)
    if booking is None or booking.user_id != cb.from_user.id:
        return await cb.answer(_("Запись не найдена"), show_alert=True)
    settings, salon = await follow(db, settings, salon, booking)
    if not await cancel_by_client(cb.bot, db, settings, salon, booking):
        await cb.answer(_("Эта запись уже неактивна"), show_alert=True)
        return await render_my(cb, db, settings)
    await render_my(cb, db, settings, prefix=T.cancelled_ok())
    await cb.answer(_("Запись отменена"))
