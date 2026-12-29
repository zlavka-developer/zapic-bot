"""Переписка клиента и мастера в мини-приложении.

Чат — один на клиента и кабинет. У каждой стороны (client, master) своё: что прочитано, что удалено у себя,
заблокирован ли собеседник, приходят ли уведомления. Удаление, как в Telegram, — только у себя: у второго
переписка остаётся. Сообщения, которые удалили обе стороны, из базы стираются.

О новом сообщении бот пишет в Telegram. Если переписка у человека сейчас открыта, он его и так видит,
поэтому ждём несколько секунд и пишем, только если сообщение осталось непрочитанным.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict
from datetime import timedelta

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

from . import keyboards as K
from . import texts as T
from .config import Settings
from .db import Chat, Database
from .ui import safe_send, speaking_to
from .utils import utc_ago_iso

log = logging.getLogger(__name__)

SIDES = ("client", "master")
MAX_TEXT = 1000        # длиннее не принимаем
PER_MINUTE = 20        # столько сообщений в минуту может отправить один человек в один чат
PAGE = 60              # столько сообщений отдаём за раз
NEAR = 8               # секунд: переписка только что была открыта — сообщение, скорее всего, увидят сами
SAME_NOTE = 20         # секунд: новые сообщения дописываем в уже присланное уведомление, без лишнего звука
IN_NOTE = 5            # столько последних сообщений показываем в уведомлении


def other(side: str) -> str:
    return "master" if side == "client" else "client"


class Refused(Exception):
    """reason: blocked — вы заблокировали, refused — вас заблокировали, away — кабинет закрыт, often — слишком часто."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def clean(text: object) -> str:
    """Текст без управляющих символов и лишних пустых строк; пусто — отправлять нечего."""
    if not isinstance(text, str):
        return ""
    lines = ["".join(c for c in line if c.isprintable()).rstrip() for line in text.replace("\t", " ").splitlines()]
    out: list[str] = []
    for line in lines:
        if line or (out and out[-1]):
            out.append(line)
    return "\n".join(out).strip()


class Chats:
    """Кто сейчас смотрит переписку и какие уведомления отправлены. Живёт в памяти: после перезапуска начнём заново."""

    def __init__(self, bot: Bot, db: Database, near: float = NEAR) -> None:
        self.bot, self.db, self.near = bot, db, near
        self._seen: dict[tuple[int, str], float] = {}    # когда сторона последний раз открывала переписку
        self._told: dict[tuple[int, str], float] = {}    # когда ей отправили уведомление
        self._locks: dict[tuple[int, str], asyncio.Lock] = defaultdict(asyncio.Lock)
        self._tasks: set[asyncio.Task] = set()

    def _later(self, job) -> None:
        task = asyncio.create_task(job)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def settle(self) -> None:
        """Дождаться всех уведомлений (для тестов и остановки)."""
        while self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)

    async def send(self, settings: Settings, chat: Chat, side: str, text: str) -> int:
        """Сохраняет сообщение и сообщает о нём второй стороне. Refused — отправить нельзя."""
        if chat.of(side, "block"):
            raise Refused("blocked")
        if chat.of(other(side), "block"):
            raise Refused("refused")
        account = await self.db.account(chat.salon_id)
        if account is None or account.is_away:
            raise Refused("away")
        if await self.db.chat_sent_since(chat.id, side, utc_ago_iso(timedelta(minutes=1))) >= PER_MINUTE:
            raise Refused("often")
        message_id = await self.db.add_chat_message(chat.id, side, text)
        self._later(self._tell(settings, chat.id, other(side), message_id))
        return message_id

    async def seen(self, chat: Chat, side: str, message_id: int) -> None:
        """Сторона открыла переписку: всё прочитано, уведомление в чате с ботом больше не нужно."""
        self._seen[chat.id, side] = time.monotonic()
        if message_id > chat.of(side, "read"):
            await self.db.set_chat(chat.id, **{f"{side}_read": message_id})
        if chat.of(side, "note"):
            self._later(self._drop_note(chat, side))

    async def _drop_note(self, chat: Chat, side: str) -> None:
        async with self._locks[chat.id, side]:
            fresh = await self.db.chat(chat.id)
            note, to = fresh.of(side, "note"), await self._person(fresh, side)
            if note:
                await self.db.set_chat(chat.id, **{f"{side}_note": None})
                self._told.pop((chat.id, side), None)
                await self._delete(to, note)

    async def _delete(self, to: int, message_id: int) -> None:
        try:
            await self.bot.delete_message(to, message_id)
        except TelegramAPIError as e:   # старше двух суток или удалил сам человек
            log.debug("Уведомление %s у %s не удалено: %s", message_id, to, e)

    async def _person(self, chat: Chat, side: str) -> int:
        """Telegram ID стороны; 0 — кабинет закрыт."""
        if side == "client":
            return chat.user_id
        account = await self.db.account(chat.salon_id)
        return account.user_id if account and not account.is_away else 0

    async def _tell(self, settings: Settings, chat_id: int, side: str, message_id: int) -> None:
        """Уведомление стороне side о сообщении. Одно на чат: новое заменяет прежнее."""
        key = (chat_id, side)
        if time.monotonic() - self._seen.get(key, -self.near) < self.near:
            await asyncio.sleep(self.near)
        async with self._locks[key]:
            chat = await self.db.chat(chat_id)
            to = await self._person(chat, side) if chat else 0
            if not to or chat.of(side, "mute") or chat.of(side, "block") or chat.of(side, "read") >= message_id:
                return
            texts = await self.db.chat_unread_texts(chat, side)
            if not texts:
                return
            if side == "client":
                who, cabinet = (await self.db.account(chat.salon_id)).name, ""
            else:
                who, cabinet = chat.name, await self.db.cabinet_label(chat.salon_id)
            async with speaking_to(self.db, to):
                text = T.cabinet_line(cabinet) + T.chat_note(who, texts[-IN_NOTE:], max(0, len(texts) - IN_NOTE))
                markup = K.chat_kb(settings, side, chat_id)
                note = chat.of(side, "note")
                if note and time.monotonic() - self._told.get(key, -SAME_NOTE) < SAME_NOTE:
                    try:
                        await self.bot.edit_message_text(text, chat_id=to, message_id=note, reply_markup=markup)
                        return
                    except TelegramAPIError as e:
                        log.debug("Уведомление %s не обновлено: %s", note, e)
                sent = await safe_send(self.bot, to, text, markup)
            if sent is None:
                return
            self._told[key] = time.monotonic()
            await self.db.set_chat(chat_id, **{f"{side}_note": sent.message_id})
            read_already = (await self.db.chat(chat_id)).of(side, "read") >= message_id
        if note:
            await self._delete(to, note)
        if read_already:   # открыли переписку, пока уведомление отправлялось
            await self._drop_note(chat, side)
