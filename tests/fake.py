"""Поддельный Telegram для сквозных тестов: записывает запросы бота и отвечает как сервер."""

from __future__ import annotations

import itertools
from collections import defaultdict
from datetime import datetime
from typing import Any, Callable

from aiogram import Bot, Dispatcher
from aiogram.client.session.base import BaseSession
from aiogram.methods import (
    CopyMessage,
    CreateInvoiceLink,
    EditMessageText,
    GetChatMember,
    GetMe,
    GetMyDescription,
    GetMyShortDescription,
    SendMessage,
    SendVenue,
    TelegramMethod,
)
from aiogram.types import (
    BotDescription,
    BotShortDescription,
    CallbackQuery,
    Chat,
    ChatMemberMember,
    ChatMemberOwner,
    Contact,
    InlineKeyboardMarkup,
    Message,
    MessageId,
    PhotoSize,
    Update,
    User,
)


def chat_of(chat_id: int) -> Chat:
    return Chat(id=chat_id, type="private") if chat_id > 0 else Chat(id=chat_id, type="supergroup", title="Группа", is_forum=True)


class FakeSession(BaseSession):
    def __init__(self) -> None:
        super().__init__()
        self.calls: list[TelegramMethod] = []
        self.chats: dict[int, dict[int, Message]] = defaultdict(dict)  # chat_id -> message_id -> Message
        self._ids = itertools.count(1000)
        self.group_owners: set[int] = set()   # кто администратор в группах
        self.fail: Callable[[TelegramMethod], Exception | None] | None = None

    async def close(self) -> None:  # pragma: no cover
        pass

    async def stream_content(self, *a, **kw):  # pragma: no cover
        yield b""

    def _store(self, chat_id: int, message_id: int, text: str | None, markup, thread: int | None = None) -> Message:
        msg = Message(
            message_id=message_id,
            date=datetime.now(),
            chat=chat_of(chat_id),
            text=text,
            message_thread_id=thread,
            is_topic_message=bool(thread) or None,
            reply_markup=markup if isinstance(markup, InlineKeyboardMarkup) else None,
        )
        self.chats[chat_id][message_id] = msg
        return msg

    async def make_request(self, bot: Bot, method: TelegramMethod, timeout: int | None = None) -> Any:
        if self.fail is not None:
            error = self.fail(method)
            if error is not None:
                raise error
        self.calls.append(method)
        if isinstance(method, SendMessage):
            return self._store(method.chat_id, next(self._ids), method.text, method.reply_markup, method.message_thread_id).as_(bot)
        if isinstance(method, CopyMessage):
            return MessageId(message_id=next(self._ids))
        if isinstance(method, GetChatMember):
            member = User(id=method.user_id, is_bot=False, first_name="Кто-то")
            return ChatMemberOwner(user=member, is_anonymous=False) if method.user_id in self.group_owners else ChatMemberMember(user=member)
        if isinstance(method, EditMessageText):
            return self._store(method.chat_id, method.message_id, method.text, method.reply_markup).as_(bot)
        if isinstance(method, SendVenue):
            return self._store(method.chat_id, next(self._ids), None, None).as_(bot)
        if isinstance(method, GetMyDescription):
            return BotDescription(description="")
        if isinstance(method, GetMyShortDescription):
            return BotShortDescription(short_description="")
        if isinstance(method, GetMe):
            return User(id=1, is_bot=True, first_name="Bot", username="demo_bot")
        if isinstance(method, CreateInvoiceLink):
            return "https://t.me/$invoice"
        return True

    # ── удобства для тестов ──────────────────────────────────────────────

    def sent_to(self, chat_id: int) -> list[TelegramMethod]:
        return [c for c in self.calls if getattr(c, "chat_id", None) == chat_id]

    def texts_to(self, chat_id: int) -> list[str]:
        return [c.text for c in self.sent_to(chat_id) if isinstance(c, (SendMessage, EditMessageText))]

    def last_with_buttons(self, chat_id: int) -> Message:
        for msg in reversed(list(self.chats[chat_id].values())):
            if msg.reply_markup is not None:
                return msg
        raise AssertionError(f"В чате {chat_id} нет сообщений с кнопками")

    def reset(self) -> None:
        self.calls.clear()


class Client:
    """Пользователь Telegram, который пишет боту и жмёт кнопки."""

    _update_ids = itertools.count(1)

    def __init__(self, dp: Dispatcher, bot: Bot, session: FakeSession, user_id: int, name: str = "Тест",
                 username: str | None = "tester", language_code: str | None = None) -> None:
        self.dp, self.bot, self.session = dp, bot, session
        self.user = User(id=user_id, is_bot=False, first_name=name, username=username, language_code=language_code)

    async def send(self, text: str | None = None, contact_phone: str | None = None, *, chat: int | None = None, thread: int | None = None,
                   reply_to: Message | None = None, photo: bool = False, album: str | None = None) -> None:
        """chat и thread — группа и тема (без них — личный чат с ботом); photo — text станет подписью к фото."""
        msg = Message(
            message_id=next(self.session._ids),
            date=datetime.now(),
            chat=chat_of(chat or self.user.id),
            from_user=self.user,
            text=None if photo else text,
            caption=text if photo else None,
            photo=[PhotoSize(file_id="p", file_unique_id="p", width=9, height=9)] if photo else None,
            media_group_id=album,
            message_thread_id=thread,
            is_topic_message=bool(thread) or None,
            reply_to_message=reply_to,
            contact=Contact(phone_number=contact_phone, first_name=self.user.first_name, user_id=self.user.id)
            if contact_phone else None,
        )
        await self.dp.feed_update(self.bot, Update(update_id=next(self._update_ids), message=msg))

    async def press_data(self, data: str, message: Message | None = None) -> None:
        message = message or self.session.last_with_buttons(self.user.id)
        cq = CallbackQuery(id=str(next(self._update_ids)), from_user=self.user, chat_instance="ci",
                           data=data, message=message)
        await self.dp.feed_update(self.bot, Update(update_id=next(self._update_ids), callback_query=cq))

    def buttons(self, message: Message | None = None) -> list:
        message = message or self.session.last_with_buttons(self.user.id)
        return [b for row in message.reply_markup.inline_keyboard for b in row]

    async def press(self, label: str, message: Message | None = None) -> None:
        message = message or self.session.last_with_buttons(self.user.id)
        for b in self.buttons(message):
            if label in b.text and b.callback_data:
                return await self.press_data(b.callback_data, message)
        raise AssertionError(f"Кнопка «{label}» не найдена: {[b.text for b in self.buttons(message)]}")
