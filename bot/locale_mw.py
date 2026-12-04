"""Язык и часовой пояс для каждого апдейта: кто пишет — на том языке и отвечаем."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, User

from .config import Settings
from .db import Database
from .i18n import DEFAULT_LANG, lang_from_code, reset_lang, set_lang
from .profile import apply_chat_language
from .schedule import owner_for
from .timezones import resolve_tz


async def user_lang(db: Database, user_id: int, code: str | None = None) -> str:
    """Выбранный язык человека, иначе — по языку его Telegram.

    code — language_code из апдейта: запоминаем его, чтобы и уведомления (когда человек
    сам ничего не нажимал) приходили на понятном ему языке.
    """
    return (await detect_lang(db, user_id, code))[0]


async def detect_lang(db: Database, user_id: int, code: str | None = None) -> tuple[str, bool]:
    """(язык, сменился ли он сам — по настройке Telegram — с прошлого раза)."""
    chosen, seen = await db.get_langs(user_id)
    if chosen:
        return chosen, False
    if code is None:
        return seen or DEFAULT_LANG, False
    auto = lang_from_code(code)
    if auto == seen:
        return auto, False
    await db.set_tg_lang(user_id, auto)
    return auto, (seen or DEFAULT_LANG) != auto


async def user_settings(db: Database, settings: Settings, user_id: int) -> Settings:
    """Настройки с часовым поясом того графика, который видит пользователь."""
    tz = await resolve_tz(db, settings, owner_for(settings, user_id))
    return settings if tz.key == settings.tz.key else replace(settings, tz=tz)


class LocaleMiddleware(BaseMiddleware):
    async def __call__(self, handler, event: TelegramObject, data: dict[str, Any]) -> Any:
        user: User | None = data.get("event_from_user")
        lang = None
        changed = False
        if user is not None:
            db: Database = data["db"]
            lang, changed = await detect_lang(db, user.id, user.language_code)
            data["settings"] = await user_settings(db, data["settings"], user.id)
        token = set_lang(lang)
        data["lang"] = lang
        if changed and data.get("bot") is not None:
            # кнопка «Приложение» у поля ввода общая для всех — у этого чата делаем её на его языке
            await apply_chat_language(data["bot"], data["settings"], user.id)
        try:
            return await handler(event, data)
        finally:
            reset_lang(token)
