"""Помощники для показа экранов и рассылки уведомлений."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import date

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message, ReplyKeyboardRemove

from . import keyboards as K
from . import texts as T
from .config import Settings
from .db import Booking, Database
from .i18n import use_lang
from .locale_mw import user_lang
from .utils import now_local, unanswered

log = logging.getLogger(__name__)


def today(settings: Settings) -> date:
    return now_local(settings.tz).date()


async def show(event: CallbackQuery | Message, text: str, markup: InlineKeyboardMarkup | None = None) -> Message | None:
    """Показывает экран: у callback — редактирует сообщение, иначе присылает новое."""
    if isinstance(event, Message):
        return await event.answer(text, reply_markup=markup)
    msg = event.message
    if isinstance(msg, Message) and msg.text is not None:
        try:
            edited = await msg.edit_text(text, reply_markup=markup)
            return edited if isinstance(edited, Message) else msg
        except TelegramBadRequest as e:
            if "not modified" in str(e).lower():
                return msg
            log.debug("Не удалось отредактировать сообщение: %s", e)
    return await event.bot.send_message(event.from_user.id, text, reply_markup=markup)


async def remove_reply_keyboard(bot: Bot, chat_id: int) -> None:
    """Убирает нижнюю клавиатуру (после ввода телефона) без лишних сообщений в чате."""
    try:
        tmp = await bot.send_message(chat_id, "⌛", reply_markup=ReplyKeyboardRemove())
        await bot.delete_message(chat_id, tmp.message_id)
    except TelegramAPIError as e:
        log.debug("Не удалось убрать клавиатуру: %s", e)


async def safe_send(bot: Bot, chat_id: int, text: str, markup=None, *, silent: bool = False) -> Message | None:
    """silent — сообщение придёт без звука."""
    try:
        return await bot.send_message(chat_id, text, reply_markup=markup, disable_notification=silent or None)
    except TelegramAPIError as e:
        log.warning("Не удалось отправить сообщение в %s: %s", chat_id, e)
        return None


@asynccontextmanager
async def speaking_to(db: Database, chat_id: int) -> AsyncIterator[None]:
    """Тексты внутри блока — на языке получателя, а не того, кто нажал кнопку."""
    with use_lang(await user_lang(db, chat_id)):
        yield


def master_recipients(settings: Settings, booking: Booking) -> list[tuple[int, bool]]:
    """Кому уходят уведомления «как мастеру»: (chat_id, демо-копия?)."""
    if booking.salon_id != settings.salon_id:   # иначе заявку увидел бы чужой мастер
        raise ValueError(f"booking {booking.id} is of salon {booking.salon_id}, settings are of {settings.salon_id}")
    result = [(admin_id, False) for admin_id in sorted(settings.admin_ids)]
    if settings.demo_mode and booking.user_id > 0 and booking.user_id not in settings.admin_ids:
        result.append((booking.user_id, True))
    return result


async def no_shows_of(db: Database, booking: Booking) -> int:
    """Сколько раз этот клиент уже не пришёл к этому мастеру."""
    return sum(b.no_show for b in await db.visits_of(booking.salon_id, booking.user_id, booking.phone))


async def send_master_cards(bot: Bot, db: Database, settings: Settings, booking: Booking) -> None:
    d, missed_before = today(settings), await no_shows_of(db, booking)
    cabinet = T.cabinet_line(await db.cabinet_label(booking.salon_id))
    for chat_id, is_demo in master_recipients(settings, booking):
        async with speaking_to(db, chat_id):
            sure = booking.status == "confirmed"   # подтверждается сама: отвечать не нужно
            msg = await safe_send(bot, chat_id, cabinet + T.master_card(booking, d, demo_copy=is_demo, no_shows=missed_before, fresh=sure),
                                  None if sure else K.master_card_kb(booking))
        if msg is not None:
            await db.add_master_card(booking.id, chat_id, msg.message_id, is_demo)
    if not settings.admin_ids and not settings.demo_mode:
        log.warning("ADMIN_IDS не задан — заявку #%s некому отправить", booking.id)


async def refresh_master_cards(bot: Bot, db: Database, settings: Settings, booking_id: int) -> None:
    """Обновляет у мастера карточку заявки после смены статуса."""
    booking = await db.get_booking(booking_id)
    if booking is None:
        return
    d, missed_before = today(settings), await no_shows_of(db, booking)
    missed = unanswered(booking, settings.tz)
    cabinet = T.cabinet_line(await db.cabinet_label(booking.salon_id))
    for chat_id, message_id, is_demo in await db.master_cards(booking_id):
        try:
            async with speaking_to(db, chat_id):
                await bot.edit_message_text(
                    cabinet + T.master_card(booking, d, demo_copy=is_demo, missed=missed, no_shows=missed_before),
                    chat_id=chat_id, message_id=message_id,
                    reply_markup=K.master_card_kb(booking) if booking.status == "pending" and not missed else None,
                )
        except TelegramAPIError as e:
            if "not modified" not in str(e).lower():
                log.debug("Карточка #%s в %s не обновлена: %s", booking_id, chat_id, e)


async def notify_masters(bot: Bot, db: Database, settings: Settings, booking: Booking,
                         make_text: Callable[[], str]) -> None:
    """make_text собирает текст уже на языке каждого получателя."""
    cabinet = T.cabinet_line(await db.cabinet_label(booking.salon_id))
    for chat_id, is_demo in master_recipients(settings, booking):
        async with speaking_to(db, chat_id):
            prefix = T.demo_notice_note() if is_demo else cabinet
            await safe_send(bot, chat_id, prefix + make_text())
