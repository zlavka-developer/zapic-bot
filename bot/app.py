"""Сборка бота и диспетчера."""

from __future__ import annotations

import asyncio
import contextlib
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from .config import Settings
from .db import Database
from .emoji import runtime
from .handlers import build_router
from .locale_mw import LocaleMiddleware
from .premium_fallback import PremiumFallbackMiddleware
from .profile import setup_menu_button, setup_profile
from .salon import Salon
from .scheduler import background_loop
from .support import check as check_support

log = logging.getLogger(__name__)

def create_bot(settings: Settings, session=None) -> Bot:
    runtime.text = runtime.buttons = settings.premium_emoji
    runtime.styles = True   # цвет кнопок к Premium не относится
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
    dp.update.outer_middleware(LocaleMiddleware())
    dp.include_router(build_router())
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)
    return dp


async def on_startup(bot: Bot, dispatcher: Dispatcher, db: Database, settings: Settings, salon: Salon) -> None:
    me = await bot.get_me()
    log.info("Бот @%s запущен. Демо-режим: %s. Мастера (ADMIN_IDS): %s",
             me.username, "вкл" if settings.demo_mode else "выкл", ", ".join(map(str, settings.admin_ids)) or "—")
    log.info("Ссылки мастеров открывают %s", "сразу мини-приложение" if me.has_main_web_app
             else "чат с ботом: главное мини-приложение в BotFather не включено")
    if not settings.admin_ids:
        log.warning("ADMIN_IDS пуст: заявки получит только сам клиент (в демо-режиме). "
                    "Узнайте свой ID командой /id и впишите в .env")
    if settings.setup_bot_profile:
        await setup_profile(bot, settings.lobby)
        await setup_menu_button(bot, settings)
    await check_support(bot, settings)
    dispatcher["bg_task"] = asyncio.create_task(background_loop(bot, db, settings, salon))


async def on_shutdown(dispatcher: Dispatcher, db: Database) -> None:
    task: asyncio.Task | None = dispatcher.workflow_data.get("bg_task")
    if task:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    await db.close()
