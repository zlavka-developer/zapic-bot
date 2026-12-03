"""«Мои записи»: просмотр и отмена."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from .. import keyboards as K
from .. import texts as T
from ..config import Settings
from ..db import ACTIVE, Database
from ..ui import notify_masters, refresh_master_cards, remove_reply_keyboard, show, today
from ..utils import minutes_of, now_local
from .states import BookingForm

router = Router(name="my_bookings")


async def render_my(event: CallbackQuery | Message, db: Database, settings: Settings, prefix: str = "") -> None:
    now = now_local(settings.tz)
    bookings = await db.user_upcoming(event.from_user.id, now.date().isoformat(), minutes_of(now))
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
async def on_cancel_ask(cb: CallbackQuery, callback_data: K.My, db: Database, settings: Settings) -> None:
    booking = await db.get_booking(callback_data.id)
    if booking is None or booking.user_id != cb.from_user.id or booking.status not in ACTIVE:
        await cb.answer("Эта запись уже неактивна", show_alert=True)
        return await render_my(cb, db, settings)
    await show(cb, T.cancel_ask(booking, today(settings)), K.cancel_confirm_kb(booking.id))
    await cb.answer()


@router.callback_query(K.My.filter(F.action == "keep"))
async def on_cancel_keep(cb: CallbackQuery, db: Database, settings: Settings) -> None:
    await render_my(cb, db, settings)
    await cb.answer("Запись сохранена")


@router.callback_query(K.My.filter(F.action == "yes"))
async def on_cancel_yes(cb: CallbackQuery, callback_data: K.My, db: Database, settings: Settings) -> None:
    booking = await db.get_booking(callback_data.id)
    if booking is None or booking.user_id != cb.from_user.id:
        return await cb.answer("Запись не найдена", show_alert=True)
    changed = await db.set_status(booking.id, "cancelled", from_statuses=ACTIVE, cancelled_by="client")
    if not changed:
        await cb.answer("Эта запись уже неактивна", show_alert=True)
        return await render_my(cb, db, settings)
    await render_my(cb, db, settings, prefix=T.cancelled_ok())
    await cb.answer("Запись отменена")
    await refresh_master_cards(cb.bot, db, settings, booking.id)
    booking = await db.get_booking(booking.id)
    await notify_masters(cb.bot, settings, booking, T.master_client_cancelled(booking, today(settings)))
