"""Всё, что не попало в другие обработчики."""

from __future__ import annotations

from aiogram import Router
from aiogram.types import CallbackQuery, Message

from .. import keyboards as K
from .. import texts as T
from ..config import Settings
from ..db import Database
from ..emoji import E
from ..i18n import _
from ..roles import CLIENT, MASTER, resolve_role
from ..salon import Salon
from .common import client_screen

router = Router(name="fallback")


@router.message()
async def unknown_message(message: Message, db: Database, settings: Settings, salon: Salon) -> None:
    uid = message.from_user.id
    role = await resolve_role(db, settings, uid)
    if settings.lobby:
        return await message.answer(T.lobby(message.from_user.first_name, settings.trial_days),
                                    reply_markup=K.lobby_kb(settings))
    if role == CLIENT and settings.webapp_url:
        text, markup = client_screen(settings, salon, uid)
        return await message.answer(text, reply_markup=markup)
    markup = K.role_kb(settings) if role is None else K.master_home_kb() if role == MASTER else K.client_menu(settings, uid)
    await message.answer(f"{E.info} " + _("Я бот онлайн-записи и понимаю кнопки. Выберите, что нужно:"),
                         reply_markup=markup)


@router.callback_query()
async def unknown_callback(cb: CallbackQuery) -> None:
    await cb.answer(_("Кнопка устарела — откройте меню заново: /start"), show_alert=True)
