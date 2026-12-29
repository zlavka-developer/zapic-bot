"""Старт, выбор роли (клиент / мастер), главное меню и информационные разделы."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from .. import keyboards as K
from .. import texts as T
from ..config import Settings
from ..db import Database
from ..emoji import E
from ..places import follow, place_for
from ..profile import show_app_button
from ..roles import CLIENT, MASTER, can_be_master, resolve_role, switch_role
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


def client_screen(settings: Settings, salon: Salon, uid: int, first_name: str = "") -> tuple[str, InlineKeyboardMarkup]:
    """Первый экран клиента. first_name — поздороваться."""
    menu = K.client_menu(settings, uid, salon.can_book)
    if settings.webapp_url:
        return T.invite(salon, first_name, settings.demo_mode), menu
    return T.welcome(salon, first_name, settings.demo_mode) if first_name else T.menu(salon), menu


async def show_home(event: Message | CallbackQuery, db: Database, settings: Settings, salon: Salon,
                    greet: bool = False) -> None:
    """Главный экран своей роли: выбор роли, меню клиента или панель мастера."""
    uid = event.from_user.id
    if settings.lobby:
        return await show(event, T.lobby(_first_name(event), settings.trial_days), K.lobby_kb(settings))
    role = await resolve_role(db, settings, uid)
    if role is None:
        await show(event, T.role_choice(salon, _first_name(event), settings.demo_mode), K.role_kb(settings))
    elif role == MASTER:
        await render_panel(event, db, settings)
    else:
        await show(event, *client_screen(settings, salon, uid, _first_name(event) if greet else ""))


@router.message(CommandStart())
@router.message(Command("help"))
async def cmd_start(message: Message, command: CommandObject, state: FSMContext, db: Database,
                    settings: Settings, salon: Salon) -> None:
    await _reset(message, state)
    user = message.from_user
    await db.upsert_user(user.id, user.username, user.full_name)
    code = (command.args or "").strip() if command.command == "start" else ""
    if code and settings.accounts:   # пришли по ссылке мастера — открываем его запись
        account = await db.account_by_code(code)
        if account is None:
            await message.answer(T.bad_link())
        else:
            await db.set_place(user.id, account.id)
            if account.user_id == user.id:   # мастер проверяет свою ссылку — показываем, что увидит клиент
                await db.set_role(user.id, CLIENT)
            settings, salon = await place_for(db, settings, salon, user.id)
    await show_home(message, db, settings, salon, greet=True)
    await show_app_button(message.bot, settings, message.chat.id)


def in_lobby(_message: Message, settings: Settings) -> bool:
    return settings.lobby


@router.message(Command("book", "my", "master", "role", "demo"), in_lobby)
@router.message(Command("menu"))
async def cmd_menu(message: Message, state: FSMContext, db: Database, settings: Settings, salon: Salon) -> None:
    await _reset(message, state)
    await show_home(message, db, settings, salon)


# ── свой кабинет и демо ──────────────────────────────────────────────────


async def open_own(db: Database, settings: Settings, salon: Salon, uid: int) -> tuple[Settings, Salon]:
    """Возвращает мастера в его собственный кабинет."""
    await db.set_place(uid, settings.own_salon_id)
    await db.set_role(uid, MASTER)
    return await place_for(db, settings, salon, uid)


@router.callback_query(K.Menu.filter(F.action == "mine"))
async def on_mine(cb: CallbackQuery, state: FSMContext, db: Database, settings: Settings, salon: Salon) -> None:
    if not settings.own_salon_id:
        return await cb.answer(_("Кнопка устарела — откройте меню заново: /start"), show_alert=True)
    await _reset(cb, state)
    settings, salon = await open_own(db, settings, salon, cb.from_user.id)
    await render_panel(cb, db, settings)
    await cb.answer()


@router.callback_query(K.Cabinet.filter())
async def on_cabinet(cb: CallbackQuery, callback_data: K.Cabinet, state: FSMContext,
                     db: Database, settings: Settings, salon: Salon) -> None:
    """Перейти в другой свой кабинет."""
    uid = cb.from_user.id
    if callback_data.id not in {a.id for a in await db.accounts_of(uid)}:
        return await cb.answer(_("Кнопка устарела — откройте меню заново: /start"), show_alert=True)
    await _reset(cb, state)
    await db.set_place(uid, callback_data.id)
    await db.set_role(uid, MASTER)
    settings, salon = await place_for(db, settings, salon, uid)
    await render_panel(cb, db, settings)
    await cb.answer()


@router.message(Command("demo"))
async def cmd_demo(message: Message, state: FSMContext, db: Database, settings: Settings, salon: Salon) -> None:
    """Вернуться из записи к мастеру (или своего кабинета) в демо."""
    await _reset(message, state)
    uid = message.from_user.id
    if settings.root.demo_mode and settings.salon_id:
        await db.set_place(uid, 0)
        settings, salon = await place_for(db, settings, salon, uid)
    await show_home(message, db, settings, salon, greet=True)


# ── роль ─────────────────────────────────────────────────────────────────


@router.message(Command("role"))
async def cmd_role(message: Message, state: FSMContext, db: Database, settings: Settings, salon: Salon) -> None:
    await _reset(message, state)
    uid = message.from_user.id
    if not can_be_master(settings, uid) and settings.own_salon_id:   # у чужого мастера — но свой кабинет есть
        settings, salon = await open_own(db, settings, salon, uid)
    if not can_be_master(settings, uid):
        await message.answer(T.master_only(), reply_markup=K.not_master_kb(settings, uid))
        return
    role = await resolve_role(db, settings, uid)
    await message.answer(T.role_choice(salon, _first_name(message), settings.demo_mode), reply_markup=K.role_kb(settings, role))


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
        await show(cb, *client_screen(settings, salon, uid, _first_name(cb)))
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
async def on_services(cb: CallbackQuery, settings: Settings, salon: Salon) -> None:
    await show(cb, T.services_info(salon), K.services_info_kb(settings))
    await cb.answer()


@router.callback_query(K.Menu.filter(F.action == "contacts"))
async def on_contacts(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon) -> None:
    await _show_contacts(cb, db, settings, salon)


@router.callback_query(K.Where.filter())
async def on_where(cb: CallbackQuery, callback_data: K.Where, db: Database, settings: Settings, salon: Salon) -> None:
    booking = await db.get_booking(callback_data.id)
    if booking is not None and booking.user_id == cb.from_user.id:
        settings, salon = await follow(db, settings, salon, booking)
    await _show_contacts(cb, db, settings, salon)


async def _show_contacts(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon) -> None:
    schedule = await schedule_for(db, settings, salon, cb.from_user.id)
    await show(cb, T.contacts(salon, schedule.lines()), K.contacts_kb(settings, salon))
    await cb.answer()


@router.callback_query(K.Menu.filter(F.action == "map"))
async def on_map(cb: CallbackQuery, salon: Salon) -> None:
    if salon.latitude is None:   # кнопка из старого сообщения, а открыт уже другой мастер
        return await cb.answer(_("Кнопка устарела — откройте меню заново: /start"), show_alert=True)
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
    await show(cb, T.about(), K.about_kb(settings, settings.can_open_panel(cb.from_user.id)))
    await cb.answer()
