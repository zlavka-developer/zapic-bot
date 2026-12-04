"""Старт, выбор роли (клиент / мастер), главное меню и информационные разделы."""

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
from ..roles import MASTER, can_be_master, resolve_role, switch_role
from ..salon import Salon
from ..schedule import schedule_for
from ..ui import remove_reply_keyboard, show
from .master import render_panel
from ..i18n import _
from .states import BookingForm

router = Router(name="common")


async def _reset(message_or_cb, state: FSMContext) -> None:
    if await state.get_state() == BookingForm.phone.state:
        await remove_reply_keyboard(message_or_cb.bot, message_or_cb.from_user.id)
    await state.clear()


def _first_name(event: Message | CallbackQuery) -> str:
    return event.from_user.first_name or _("друг")


async def show_home(event: Message | CallbackQuery, db: Database, settings: Settings, salon: Salon,
                    greet: bool = False) -> None:
    """Главный экран своей роли: выбор роли, меню клиента или панель мастера."""
    uid = event.from_user.id
    role = await resolve_role(db, settings, uid)
    if role is None:
        await show(event, T.role_choice(salon, _first_name(event), settings.demo_mode), K.role_kb())
    elif role == MASTER:
        await render_panel(event, db, settings)
    elif greet:
        await show(event, T.welcome(salon, _first_name(event), settings.demo_mode), K.client_menu(settings, uid))
    else:
        await show(event, T.menu(salon), K.client_menu(settings, uid))


@router.message(CommandStart())
@router.message(Command("help"))
async def cmd_start(message: Message, state: FSMContext, db: Database, settings: Settings, salon: Salon) -> None:
    await _reset(message, state)
    user = message.from_user
    await db.upsert_user(user.id, user.username, user.full_name)
    await show_home(message, db, settings, salon, greet=True)


@router.message(Command("menu"))
async def cmd_menu(message: Message, state: FSMContext, db: Database, settings: Settings, salon: Salon) -> None:
    await _reset(message, state)
    await show_home(message, db, settings, salon)


# ── роль ─────────────────────────────────────────────────────────────────


@router.message(Command("role"))
async def cmd_role(message: Message, state: FSMContext, db: Database, settings: Settings, salon: Salon) -> None:
    await _reset(message, state)
    uid = message.from_user.id
    if not can_be_master(settings, uid):
        await message.answer(T.master_only(), reply_markup=K.client_menu(settings, uid))
        return
    role = await resolve_role(db, settings, uid)
    await message.answer(T.role_choice(salon, _first_name(message), settings.demo_mode), reply_markup=K.role_kb(role))


@router.callback_query(K.Role.filter())
async def on_role(cb: CallbackQuery, callback_data: K.Role, state: FSMContext,
                  db: Database, settings: Settings, salon: Salon) -> None:
    uid = cb.from_user.id
    if not await switch_role(db, settings, uid, callback_data.role):
        return await cb.answer(_("Режим мастера доступен только мастеру"), show_alert=True)
    await _reset(cb, state)
    if callback_data.role == MASTER:
        await render_panel(cb, db, settings)
        await cb.answer(_("Вы в режиме мастера"))
    else:
        await show(cb, T.welcome(salon, _first_name(cb), settings.demo_mode), K.client_menu(settings, uid))
        await cb.answer(_("Вы в режиме клиента"))


@router.message(Command("id"))
async def cmd_id(message: Message) -> None:
    await message.answer(
        f"{E.person_circle} " + _("Ваш Telegram ID: {id}", id=f"<code>{message.from_user.id}</code>") + "\n\n"
        + _("Чтобы получать заявки как мастер, впишите его в ADMIN_IDS в файле .env и перезапустите бота.")
    )


@router.callback_query(K.Menu.filter(F.action == "home"))
async def on_home(cb: CallbackQuery, state: FSMContext, db: Database, settings: Settings, salon: Salon) -> None:
    await _reset(cb, state)
    await show_home(cb, db, settings, salon)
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
