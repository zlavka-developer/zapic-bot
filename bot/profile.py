"""Профиль бота на каждом языке: команды, описание, кнопка мини-приложения."""

from __future__ import annotations

import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import BotCommand, BotCommandScopeChat, MenuButtonDefault, MenuButtonWebApp, WebAppInfo

from .config import Settings
from .i18n import DEFAULT_LANG, LANGS, _, use_lang

log = logging.getLogger(__name__)


def description(lobby: bool = False) -> str:
    if lobby:   # бот для многих мастеров
        return (
            _("Онлайн-запись к мастеру за минуту — без переписки в директе.") + "\n\n"
            + _("Мастеру:") + "\n"
            + "• " + _("своя ссылка для записи, услуги и график") + "\n"
            + "• " + _("заявки в Telegram и напоминания клиентам") + "\n\n"
            + _("Клиенту:") + "\n"
            + "• " + _("откройте ссылку мастера, выберите услугу и время") + "\n"
            + "• " + _("бот напомнит о визите") + "\n\n"
            + _("Нажмите «Старт», чтобы начать.")
        )
    return (
        _("Онлайн-запись к мастеру за минуту — без переписки в директе.") + "\n\n"
        + "• " + _("Выберите услугу, день и свободное время") + "\n"
        + "• " + _("Мастер подтвердит запись, и вам придёт уведомление") + "\n"
        + "• " + _("За 24 часа до визита бот напомнит о записи") + "\n"
        + "• " + _("Свои записи можно посмотреть и отменить в любой момент") + "\n\n"
        + _("Нажмите «Старт», чтобы записаться.")
    )


def short_description(lobby: bool = False) -> str:
    if lobby:
        return _("Онлайн-запись для мастеров и их клиентов: своя ссылка, график, заявки и напоминания.")
    return _("Онлайн-запись к мастеру 24/7: услуга, день, время — готово. Напоминание за сутки до визита.")


def commands() -> list[BotCommand]:
    return [
        BotCommand(command="start", description=_("Главное меню")),
        BotCommand(command="book", description=_("Записаться")),
        BotCommand(command="my", description=_("Мои записи")),
        BotCommand(command="master", description=_("Панель мастера")),
        BotCommand(command="role", description=_("Сменить роль: клиент или мастер")),
        BotCommand(command="settings", description=_("Настройки: язык и часовой пояс")),
        BotCommand(command="support", description=_("Написать в поддержку")),
        BotCommand(command="privacy", description=_("Условия и конфиденциальность")),
    ]


def app_button(settings: Settings) -> MenuButtonWebApp | MenuButtonDefault:
    if not settings.webapp_url:
        return MenuButtonDefault()
    return MenuButtonWebApp(text=_("Приложение"), web_app=WebAppInfo(url=settings.webapp_url))


async def setup_profile(bot: Bot, lobby: bool = False) -> None:
    """Команды и описания на всех языках: Telegram покажет их по языку приложения пользователя."""
    for lang in LANGS:
        code = None if lang == DEFAULT_LANG else lang
        with use_lang(lang):
            try:
                await bot.set_my_commands(commands(), language_code=code)
                if (await bot.get_my_description(language_code=code)).description != description(lobby):
                    await bot.set_my_description(description(lobby), language_code=code)
                if (await bot.get_my_short_description(language_code=code)).short_description != short_description(lobby):
                    await bot.set_my_short_description(short_description(lobby), language_code=code)
            except TelegramAPIError as e:
                log.warning("Не удалось обновить профиль бота (%s): %s", lang, e)


async def setup_menu_button(bot: Bot, settings: Settings) -> None:
    """Кнопка «Приложение» слева от поля ввода — у всех. Мини-приложение само откроется в режиме
    своей роли: клиенту — запись, мастеру — кабинет."""
    try:
        with use_lang(DEFAULT_LANG):
            await bot.set_chat_menu_button(menu_button=app_button(settings))
    except TelegramAPIError as e:
        log.warning("Не удалось поставить кнопку мини-приложения: %s", e)


async def show_app_button(bot: Bot, settings: Settings, chat_id: int) -> None:
    """Кнопка приложения в чате с человеком. Общую, для всех сразу, Telegram у новых ботов может и не показать."""
    if not settings.webapp_url:
        return
    try:
        await bot.set_chat_menu_button(chat_id=chat_id, menu_button=app_button(settings))
    except TelegramAPIError as e:
        log.debug("Не удалось поставить кнопку приложения в чате %s: %s", chat_id, e)


async def apply_chat_language(bot: Bot, settings: Settings, chat_id: int) -> None:
    """Команды и кнопка приложения в этом чате — на текущем языке (после выбора языка)."""
    try:
        await bot.set_my_commands(commands(), scope=BotCommandScopeChat(chat_id=chat_id))
    except TelegramAPIError as e:
        log.debug("Не удалось обновить команды чата %s: %s", chat_id, e)
    await show_app_button(bot, settings, chat_id)
