"""Сборка бота и диспетчера."""

from __future__ import annotations

import asyncio
import contextlib
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, MenuButtonDefault, MenuButtonWebApp, WebAppInfo

from .config import Settings
from .db import Database
from .emoji import runtime
from .handlers import build_router
from .premium_fallback import PremiumFallbackMiddleware
from .salon import Salon
from .scheduler import background_loop

log = logging.getLogger(__name__)

BOT_DESCRIPTION = (
    "Онлайн-запись к мастеру за минуту — без переписки в директе.\n\n"
    "• Выберите услугу, день и свободное время\n"
    "• Мастер подтвердит запись, и вам придёт уведомление\n"
    "• За 24 часа до визита бот напомнит о записи\n"
    "• Свои записи можно посмотреть и отменить в любой момент\n\n"
    "Нажмите «Старт», чтобы записаться."
)
BOT_SHORT_DESCRIPTION = "Онлайн-запись к мастеру 24/7: услуга, день, время — готово. Напоминание за сутки до визита."

COMMANDS = [
    BotCommand(command="start", description="Главное меню"),
    BotCommand(command="book", description="Записаться"),
    BotCommand(command="my", description="Мои записи"),
    BotCommand(command="master", description="Панель мастера"),
]


def create_bot(settings: Settings, session=None) -> Bot:
    runtime.text = runtime.buttons = runtime.styles = settings.premium_emoji
    bot = Bot(
        token=settings.bot_token,
        session=session,
        default=DefaultBotProperties(
            parse_mode=ParseMode.HTML,
            link_preview_is_disabled=True,
        ),
    )
    bot.session.middleware(PremiumFallbackMiddleware())
    return bot


def create_dispatcher(db: Database, settings: Settings, salon: Salon) -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())
    dp["db"] = db
    dp["settings"] = settings
    dp["salon"] = salon
    dp.include_router(build_router())
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)
    return dp


async def setup_profile(bot: Bot) -> None:
    """Команды, описание и короткое описание бота — чтобы не настраивать вручную в @BotFather."""
    try:
        await bot.set_my_commands(COMMANDS)
        if (await bot.get_my_description()).description != BOT_DESCRIPTION:
            await bot.set_my_description(BOT_DESCRIPTION)
        if (await bot.get_my_short_description()).short_description != BOT_SHORT_DESCRIPTION:
            await bot.set_my_short_description(BOT_SHORT_DESCRIPTION)
    except TelegramAPIError as e:
        log.warning("Не удалось обновить профиль бота: %s", e)


async def setup_menu_button(bot: Bot, settings: Settings) -> None:
    """Кнопка «Кабинет» слева от поля ввода. В демо — у всех, иначе только у мастеров."""
    try:
        if not settings.webapp_url:
            return
        button = MenuButtonWebApp(text="Кабинет", web_app=WebAppInfo(url=settings.webapp_url))
        if settings.demo_mode:
            await bot.set_chat_menu_button(menu_button=button)
            return
        await bot.set_chat_menu_button(menu_button=MenuButtonDefault())
        for admin_id in settings.admin_ids:
            await bot.set_chat_menu_button(chat_id=admin_id, menu_button=button)
    except TelegramAPIError as e:
        log.warning("Не удалось поставить кнопку кабинета: %s", e)


async def on_startup(bot: Bot, dispatcher: Dispatcher, db: Database, settings: Settings, salon: Salon) -> None:
    me = await bot.get_me()
    log.info("Бот @%s запущен. Демо-режим: %s. Мастера (ADMIN_IDS): %s",
             me.username, "вкл" if settings.demo_mode else "выкл", ", ".join(map(str, settings.admin_ids)) or "—")
    if not settings.admin_ids:
        log.warning("ADMIN_IDS пуст: заявки получит только сам клиент (в демо-режиме). "
                    "Узнайте свой ID командой /id и впишите в .env")
    if settings.setup_bot_profile:
        await setup_profile(bot)
        await setup_menu_button(bot, settings)
    dispatcher["bg_task"] = asyncio.create_task(background_loop(bot, db, settings, salon))


async def on_shutdown(dispatcher: Dispatcher, db: Database) -> None:
    task: asyncio.Task | None = dispatcher.workflow_data.get("bg_task")
    if task:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    await db.close()
