"""Всё, что не попало в другие обработчики."""

from __future__ import annotations

from aiogram import Router
from aiogram.types import CallbackQuery, Message

from .. import keyboards as K
from ..config import Settings
from ..emoji import E

router = Router(name="fallback")


@router.message()
async def unknown_message(message: Message, settings: Settings) -> None:
    await message.answer(
        f"{E.info} Я бот онлайн-записи и понимаю кнопки. Выберите, что нужно:",
        reply_markup=K.main_menu(settings.can_open_panel(message.from_user.id), settings.demo_mode),
    )


@router.callback_query()
async def unknown_callback(cb: CallbackQuery) -> None:
    await cb.answer("Кнопка устарела — откройте меню заново: /start", show_alert=True)
