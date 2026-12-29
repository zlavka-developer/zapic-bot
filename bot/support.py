"""Поддержка: человек задаёт вопрос в приложении или в чате с ботом, ответ приходит туда же.

Вопросы приходят в группу SUPPORT_CHAT (в тему SUPPORT_TOPIC) с кнопкой «Ответить». Если группы нет или бот
в неё не попал, вопрос получает владелец бота в личку: ни один не теряется.

Вопрос — это номер. Пока на него не ответили, новые сообщения того же человека идут дополнением к нему.
"""

from __future__ import annotations

import logging
import time
from datetime import timedelta

from aiogram import Bot
from aiogram.enums import ChatMemberStatus
from aiogram.exceptions import TelegramAPIError
from aiogram.types import CallbackQuery, Message, User

from . import keyboards as K
from . import texts as T
from .config import Settings
from .db import Database, Ticket
from .i18n import DEFAULT_LANG, _, use_lang
from .locale_mw import user_lang
from .ui import safe_send, speaking_to
from .utils import utc_ago_iso

log = logging.getLogger(__name__)

MAX_ANSWER = 3500              # вместе с заголовком должно поместиться в одно сообщение Telegram
PER_WINDOW, WINDOW = 10, 10    # столько сообщений за столько минут может отправить один человек
ANSWER_WITHIN = 15 * 60        # секунд: нажали «Ответить» и передумали — потом ничего случайно не уйдёт
MEDIA = ("photo", "video", "document", "animation", "voice", "audio", "video_note", "sticker")


class TooOften(Exception):
    pass


class Nowhere(Exception):
    """Вопрос некому отправить."""


def is_staff_chat(settings: Settings, message: Message) -> bool:
    """Сюда приходят вопросы: группа поддержки или личка владельца бота."""
    root = settings.root
    return message.chat.id == root.support_chat or (message.chat.type == "private" and root.is_admin(message.chat.id))


async def may_answer(bot: Bot, settings: Settings, event: Message | CallbackQuery) -> bool:
    """Отвечают владелец бота и администраторы группы, а не любой её участник."""
    message = event.message if isinstance(event, CallbackQuery) else event
    if settings.root.is_admin(event.from_user.id):
        return True
    if isinstance(event, Message) and event.sender_chat and event.sender_chat.id == message.chat.id:
        return True   # администратор, который пишет от имени группы
    try:
        member = await bot.get_chat_member(message.chat.id, event.from_user.id)
    except TelegramAPIError as e:
        log.warning("Поддержка: не узнали, администратор ли %s: %s", event.from_user.id, e)
        return False
    return member.status in (ChatMemberStatus.CREATOR, ChatMemberStatus.ADMINISTRATOR)


async def _post(bot: Bot, settings: Settings, text: str, markup=None, media: Message | None = None) -> list[Message]:
    """Отправляет вопрос в группу, а если не вышло — владельцу. media — фото или файл, который прислал человек."""
    root = settings.root
    places = [(root.support_chat, root.support_topic or None)] if root.support_chat else []
    for group in (places, [(admin_id, None) for admin_id in sorted(root.admin_ids)]):
        sent = []
        for chat_id, topic in group:
            try:
                sent.append(await bot.send_message(chat_id, text, reply_markup=markup, message_thread_id=topic))
                if media:
                    await bot.copy_message(chat_id, media.chat.id, media.message_id, message_thread_id=topic)
            except TelegramAPIError as e:
                log.warning("Поддержка: вопрос не дошёл в %s: %s", chat_id, e)
        if sent:
            return sent
    return []


async def ask(bot: Bot, db: Database, settings: Settings, user: User, text: str, *,
              media: Message | None = None) -> tuple[Ticket, int]:
    """Вопрос от человека. Возвращает его номер и номер сообщения в переписке."""
    if await db.support_sent_since(user.id, utc_ago_iso(timedelta(minutes=WINDOW))) >= PER_WINDOW:
        raise TooOften
    ticket, is_new = await db.open_ticket(user.id)
    message_id = await db.add_support_message(ticket.id, user.id, "user", text)
    person_lang = await user_lang(db, user.id)
    own = await db.accounts_of(user.id)
    place = await db.account(settings.salon_id) if settings.salon_id else None
    with use_lang(DEFAULT_LANG):
        card = T.support_card(ticket.id, is_new, user, person_lang, own, place, text)
        sent = await _post(bot, settings, card, K.support_card_kb(ticket.id), media)
    if not sent:
        await db.drop_support_message(message_id)
        raise Nowhere
    for m in sent:
        await db.add_support_card(m.chat.id, m.message_id, ticket.id, "card")
    return ticket, message_id


async def answer(bot: Bot, db: Database, settings: Settings, ticket: Ticket, message: Message, *,
                 first: bool = True) -> bool:
    """Ответ из группы уходит человеку. first=False — следующее фото того же альбома. False — в чат с ботом не дошло."""
    who = ticket.user_id
    async with speaking_to(db, who):
        text = message.text or message.caption or ""
        await db.add_support_message(ticket.id, who, "team", text or _("Файл — в чате с ботом"))
        sent = []
        if first:
            quoted = message.html_text if message.text else ""
            sent.append(await safe_send(bot, who, T.support_answer(ticket.id, quoted), K.support_kb(settings)))
        if not message.text and sent != [None]:
            try:
                sent.append(await bot.copy_message(who, message.chat.id, message.message_id))
            except TelegramAPIError as e:
                log.warning("Поддержка: файл не дошёл до %s: %s", who, e)
                sent.append(None)
    for m in sent:
        if m is not None:
            await db.add_support_card(who, m.message_id, ticket.id, "user")
    if not ticket.answered:
        await db.set_answered(ticket.id)
        for chat_id, message_id in await db.support_cards(ticket.id, "card"):
            try:
                with use_lang(DEFAULT_LANG):
                    await bot.edit_message_reply_markup(chat_id=chat_id, message_id=message_id,
                                                        reply_markup=K.support_card_kb(ticket.id, answered=True))
            except TelegramAPIError as e:
                log.debug("Поддержка: карточка вопроса %s не обновлена: %s", ticket.id, e)
    return None not in sent


def deadline() -> float:
    return time.time() + ANSWER_WITHIN


async def check(bot: Bot, settings: Settings) -> None:
    """При запуске: видит ли бот группу поддержки. Только для журнала — вопросы дойдут в любом случае."""
    if not settings.support_chat:
        return
    try:
        chat = await bot.get_chat(settings.support_chat)
        log.info("Поддержка: группа найдена, тем в ней %s", "нет" if not chat.is_forum else "можно много")
    except TelegramAPIError as e:
        log.warning("Поддержка: бота нет в группе, вопросы получит владелец в личку (%s)", e)
