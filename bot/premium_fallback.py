"""Страховка для премиум-эмодзи.

Если Telegram отклонит запрос из-за премиум-эмодзи (например, у владельца бота нет Premium),
запрос повторяется с обычными эмодзи, а бот дальше работает без премиум-иконок.
"""

from __future__ import annotations

import logging

from aiogram import Bot
from aiogram.client.session.middlewares.base import BaseRequestMiddleware, NextRequestMiddlewareType
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import TelegramMethod
from aiogram.methods.base import Response, TelegramType
from aiogram.types import InlineKeyboardMarkup, ReplyKeyboardMarkup

from .emoji import FALLBACKS, TG_EMOJI_RE, runtime, strip_tg_emoji

log = logging.getLogger(__name__)

SUSPICIOUS = ("emoji", "icon", "style", "premium", "button", "entit", "document_invalid")


def _degrade_markup(markup, strip_style: bool):
    if isinstance(markup, InlineKeyboardMarkup):
        rows_attr, rows = "inline_keyboard", markup.inline_keyboard
    elif isinstance(markup, ReplyKeyboardMarkup):
        rows_attr, rows = "keyboard", markup.keyboard
    else:
        return markup, False

    changed = False
    new_rows = []
    for row in rows:
        new_row = []
        for button in row:
            update: dict = {}
            if button.icon_custom_emoji_id:
                fb = FALLBACKS.get(button.icon_custom_emoji_id, "")
                update["icon_custom_emoji_id"] = None
                update["text"] = f"{fb} {button.text}".strip()
            if strip_style and getattr(button, "style", None):
                update["style"] = None
            if update:
                changed = True
                button = button.model_copy(update=update)
            new_row.append(button)
        new_rows.append(new_row)
    if not changed:
        return markup, False
    return markup.model_copy(update={rows_attr: new_rows}), True


def degrade(method: TelegramMethod, *, buttons: bool, text: bool, styles: bool = False) -> TelegramMethod | None:
    """Копия запроса без премиум-иконок на кнопках и/или без премиум-эмодзи в тексте."""
    update: dict = {}
    if buttons or styles:
        markup = getattr(method, "reply_markup", None)
        if markup is not None:
            new_markup, changed = _degrade_markup(markup, strip_style=styles)
            if changed:
                update["reply_markup"] = new_markup
    if text:
        for field in ("text", "caption"):
            value = getattr(method, field, None)
            if isinstance(value, str) and TG_EMOJI_RE.search(value):
                update[field] = strip_tg_emoji(value)
    return method.model_copy(update=update) if update else None


class PremiumFallbackMiddleware(BaseRequestMiddleware):
    async def __call__(
        self,
        make_request: NextRequestMiddlewareType[TelegramType],
        bot: Bot,
        method: TelegramMethod[TelegramType],
    ) -> Response[TelegramType]:
        if not (runtime.buttons and runtime.text and runtime.styles):
            degraded = degrade(method, buttons=not runtime.buttons, text=not runtime.text,
                               styles=not runtime.styles)
            if degraded is not None:
                method = degraded
        try:
            return await make_request(bot, method)
        except TelegramBadRequest as error:
            if not any(word in str(error).lower() for word in SUSPICIOUS):
                raise
            # 1) без иконок на кнопках
            only_icons = degrade(method, buttons=True, text=False) if runtime.buttons else None
            if only_icons is not None:
                try:
                    result = await make_request(bot, only_icons)
                except TelegramBadRequest:
                    pass
                else:
                    runtime.buttons = False
                    log.warning("Telegram отклонил премиум-иконки на кнопках (%s). "
                                "Дальше кнопки будут с обычными эмодзи.", error)
                    return result
            # 2) без премиум-эмодзи вообще, но кнопки остаются цветными
            colored = degrade(method, buttons=True, text=True) if runtime.styles else None
            if colored is not None:
                try:
                    result = await make_request(bot, colored)
                except TelegramBadRequest:
                    pass
                else:
                    runtime.buttons = runtime.text = False
                    log.warning("Telegram отклонил премиум-эмодзи (%s). Дальше бот работает с обычными эмодзи. "
                                "Проверьте, что у владельца бота активен Telegram Premium.", error)
                    return result
            # 3) и без цвета кнопок
            plain = degrade(method, buttons=True, text=True, styles=True)
            if plain is None:
                raise
            try:
                result = await make_request(bot, plain)
            except TelegramBadRequest:
                raise error from None
            runtime.buttons = runtime.text = runtime.styles = False
            log.warning("Telegram отклонил премиум-эмодзи (%s). Дальше бот работает с обычными эмодзи. "
                        "Проверьте, что у владельца бота активен Telegram Premium.", error)
            return result
