"""Старт, главное меню и информационные разделы."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from .. import keyboards as K
from .. import texts as T
from ..config import Settings
from ..db import Database
from ..emoji import E
from ..salon import Salon
from ..schedule import schedule_for
from ..ui import remove_reply_keyboard, show
from .states import BookingForm

router = Router(name="common")


def main_menu_kb(settings: Settings, user_id: int):
    return K.main_menu(show_panel=settings.can_open_panel(user_id), demo=settings.demo_mode)


async def _reset(message_or_cb, state: FSMContext) -> None:
    if await state.get_state() == BookingForm.phone.state:
        await remove_reply_keyboard(message_or_cb.bot, message_or_cb.from_user.id)
    await state.clear()


@router.message(CommandStart())
@router.message(Command("help"))
async def cmd_start(message: Message, state: FSMContext, db: Database, settings: Settings, salon: Salon) -> None:
    await _reset(message, state)
    user = message.from_user
    await db.upsert_user(user.id, user.username, user.full_name)
    await message.answer(
        T.welcome(salon, user.first_name or "друг", settings.demo_mode),
        reply_markup=main_menu_kb(settings, user.id),
    )


@router.message(Command("menu"))
async def cmd_menu(message: Message, state: FSMContext, settings: Settings, salon: Salon) -> None:
    await _reset(message, state)
    await message.answer(T.menu(salon), reply_markup=main_menu_kb(settings, message.from_user.id))


@router.message(Command("id"))
async def cmd_id(message: Message) -> None:
    await message.answer(
        f"{E.person_circle} Ваш Telegram ID: <code>{message.from_user.id}</code>\n\n"
        f"Чтобы получать заявки как мастер, впишите его в ADMIN_IDS в файле .env и перезапустите бота."
    )


@router.callback_query(K.Menu.filter(F.action == "home"))
async def on_home(cb: CallbackQuery, state: FSMContext, settings: Settings, salon: Salon) -> None:
    await _reset(cb, state)
    await show(cb, T.menu(salon), main_menu_kb(settings, cb.from_user.id))
    await cb.answer()


@router.callback_query(K.Menu.filter(F.action == "services"))
async def on_services(cb: CallbackQuery, salon: Salon) -> None:
    await show(cb, T.services_info(salon), K.services_info_kb())
    await cb.answer()


@router.callback_query(K.Menu.filter(F.action == "contacts"))
async def on_contacts(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon) -> None:
    schedule = await schedule_for(db, settings, salon, cb.from_user.id)
    await show(cb, T.contacts(salon, schedule.lines()), K.contacts_kb(salon))
    await cb.answer()


@router.callback_query(K.Menu.filter(F.action == "map"))
async def on_map(cb: CallbackQuery, salon: Salon) -> None:
    await cb.bot.send_venue(
        cb.from_user.id,
        latitude=salon.latitude,
        longitude=salon.longitude,
        title=salon.name,
        address=salon.address,
    )
    await cb.answer()


@router.callback_query(K.Menu.filter(F.action == "about"))
async def on_about(cb: CallbackQuery, settings: Settings) -> None:
    await show(cb, T.about(), K.about_kb(settings.can_open_panel(cb.from_user.id)))
    await cb.answer()
