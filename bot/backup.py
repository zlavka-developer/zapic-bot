"""Копия данных: раз в сутки бот присылает владельцу всю базу одним файлом, запертым паролем.

Всё, что знает бот, лежит в одном файле на сервере. Если с сервером что-то случится, владелец отвечает
на последнюю копию командой /restore — и мастера, клиенты и записи возвращаются.

Файл .zbk: метка, соль, одноразовое число и база (gzip), зашифрованная AES-256-GCM. Ключ шифра получается из
BACKUP_PASSWORD через scrypt. Открыть файл без бота: python -m bot.backup copy.zbk bot.db
"""

from __future__ import annotations

import asyncio
import gzip
import hashlib
import logging
import os
import sqlite3
import tempfile
import time
from datetime import datetime
from pathlib import Path

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import BufferedInputFile, Document
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import texts as T
from .config import Settings
from .db import Copy, Database
from .i18n import _
from .ui import safe_send, speaking_to
from .utils import now_local

log = logging.getLogger(__name__)

MAGIC = b"ZBK1"
HOUR = 4                        # после четырёх утра по TIMEZONE бота
RETRY = 3600                    # не отправилось — пробуем снова через час
MAX_SEND = 49_000_000           # больше 50 МБ бот отправить не может
MAX_DOWNLOAD = 20_000_000       # а скачать из чата — больше 20 МБ
_next_try = 0.0


class BadCopy(Exception):
    """Файл не подходит; текст — для владельца бота."""


# ── файл ─────────────────────────────────────────────────────────────────


def _cipher(password: str, salt: bytes) -> AESGCM:
    return AESGCM(hashlib.scrypt(password.encode(), salt=salt, n=2 ** 15, r=8, p=1, maxmem=64 * 1024 * 1024, dklen=32))


def lock(data: bytes, password: str) -> bytes:
    salt, nonce = os.urandom(16), os.urandom(12)
    return MAGIC + salt + nonce + _cipher(password, salt).encrypt(nonce, gzip.compress(data), MAGIC)


def unlock(data: bytes, password: str) -> bytes:
    if not data.startswith(MAGIC) or len(data) < 48:
        raise BadCopy(_("Это не файл с копией данных."))
    salt, nonce, body = data[4:20], data[20:32], data[32:]
    try:
        return gzip.decompress(_cipher(password, salt).decrypt(nonce, body, MAGIC))
    except InvalidTag:
        raise BadCopy(_("Файл не открылся: он повреждён или заперт другим паролем.")) from None


def _check(path: str) -> Copy:
    """Целая ли база в файле и сколько в ней всего."""
    conn = sqlite3.connect(path)
    try:
        if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise sqlite3.DatabaseError("integrity_check")
        return Copy(*conn.execute(Copy.SQL).fetchone())
    except sqlite3.DatabaseError:
        raise BadCopy(_("В этом файле нет данных бота, или они повреждены.")) from None
    finally:
        conn.close()


async def make(db: Database, password: str) -> tuple[bytes, Copy]:
    """Запертая копия базы — и проверка, что она целая."""
    with tempfile.TemporaryDirectory() as folder:
        path = str(Path(folder) / "copy.db")
        await db.copy_to(path)

        def pack() -> tuple[bytes, Copy]:
            return lock(Path(path).read_bytes(), password), _check(path)
        return await asyncio.to_thread(pack)


# ── отправка ─────────────────────────────────────────────────────────────


async def send(bot: Bot, db: Database, settings: Settings, *chats: int, silent: bool = False) -> int:
    """Присылает копию в личный чат. Возвращает размер файла; 0 — никому не дошло."""
    base = settings.root
    data, info = await make(db, base.backup_password)
    day = now_local(base.tz).date()
    name = f"{(await bot.me()).username}-{day.isoformat()}.zbk"
    sent = 0
    for chat_id in chats:
        async with speaking_to(db, chat_id):
            if len(data) > MAX_SEND:
                log.error("Копия данных слишком большая: %s байт", len(data))
                await safe_send(bot, chat_id, T.backup_too_big(len(data)))
                continue
            try:
                await bot.send_document(chat_id, BufferedInputFile(data, name), caption=T.backup_caption(info, day),
                                        disable_notification=silent or None)
                sent = len(data)
            except TelegramAPIError as e:
                log.error("Копия данных не отправилась: %s", e)
    return sent


async def nightly(bot: Bot, db: Database, settings: Settings, now: datetime | None = None) -> bool:
    """Одна копия в сутки, без звука. Пропустили ночь (сервер стоял) — отправим, как только он поднимется."""
    global _next_try
    base = settings.root
    now = now or now_local(base.tz)
    day = now.date().isoformat()
    if (not base.backup_password or not base.admin_ids or now.hour < HOUR or time.monotonic() < _next_try
            or await db.has_backup(day)):
        return False
    _next_try = time.monotonic() + RETRY
    size = await send(bot, db, settings, *sorted(base.admin_ids), silent=True)
    if not size:
        return False
    _next_try = 0.0
    await db.add_backup(day, size)
    log.info("Копия данных отправлена: %s КБ", max(1, size // 1000))
    return True


# ── возврат данных ───────────────────────────────────────────────────────


async def _open(bot: Bot, settings: Settings, document: Document) -> bytes:
    password = settings.root.backup_password
    if not password:
        raise BadCopy(_("Копии выключены: на сервере не задан BACKUP_PASSWORD."))
    if (document.file_size or 0) > MAX_DOWNLOAD:
        raise BadCopy(_("Файл больше 20 МБ — Telegram не даёт боту его скачать."))
    try:
        file = await bot.download(document)
    except TelegramAPIError as e:
        log.warning("Копия не скачалась: %s", e)
        raise BadCopy(_("Не получилось скачать файл. Попробуйте ещё раз.")) from None
    return await asyncio.to_thread(unlock, file.read(), password)


async def look(bot: Bot, settings: Settings, document: Document) -> Copy:
    """Что лежит в копии. Ничего не меняет."""
    data = await _open(bot, settings, document)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "copy.db"

        def read() -> Copy:
            path.write_bytes(data)
            return _check(str(path))
        return await asyncio.to_thread(read)


async def restore(bot: Bot, db: Database, settings: Settings, document: Document, chat_id: int) -> Copy:
    """Ставит данные из копии вместо нынешних. Нынешние сначала присылает файлом."""
    data = await _open(bot, settings, document)
    new = Path(db.path + ".new")

    def write() -> Copy:
        new.write_bytes(data)
        return _check(str(new))
    try:
        info = await asyncio.to_thread(write)
        if not await send(bot, db, settings, chat_id):
            raise BadCopy(_("Не получилось прислать нынешние данные, поэтому я ничего не менял."))
        await db.replace_with(str(new))
    finally:
        new.unlink(missing_ok=True)
    log.warning("Данные возвращены из копии: мастеров %s, записей %s", info.masters, info.bookings)
    return info


if __name__ == "__main__":
    import getpass
    import sys

    if len(sys.argv) != 3 or Path(sys.argv[2]).exists():
        raise SystemExit("python -m bot.backup copy.zbk bot.db   (bot.db must not exist yet)")
    try:
        opened = unlock(Path(sys.argv[1]).read_bytes(), os.getenv("BACKUP_PASSWORD") or getpass.getpass("BACKUP_PASSWORD: "))
    except BadCopy as error:
        raise SystemExit(str(error)) from None
    Path(sys.argv[2]).write_bytes(opened)
    print(_check(sys.argv[2]))
