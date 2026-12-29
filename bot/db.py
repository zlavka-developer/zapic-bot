"""Хранилище на SQLite (aiosqlite)."""

from __future__ import annotations

import asyncio
import json
import os
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import ClassVar
from zoneinfo import ZoneInfo

import aiosqlite

from .utils import client_key, overlaps, start_dt, utc_ago_iso, utc_now_iso
from .i18n import _

ACTIVE = ("pending", "confirmed")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id     INTEGER PRIMARY KEY,
    username    TEXT,
    full_name   TEXT,
    name        TEXT,
    phone       TEXT,
    created_at  TEXT NOT NULL,
    role        TEXT,                        -- client / master: кем человек пользуется ботом
    lang        TEXT,                        -- ru / uk / en: выбранный язык (NULL — по языку Telegram)
    tg_lang     TEXT,                        -- язык по настройке Telegram: им пишем, пока человек не выбрал сам
    no_return   INTEGER NOT NULL DEFAULT 0,  -- 1: попросил не напоминать «пора снова к мастеру»
    theme_mode  TEXT,                        -- мини-приложение: light / dark (NULL — как в Telegram)
    theme_color TEXT,                        -- мини-приложение: #rrggbb, mono — чёрный, пусто — синий (NULL — как у мастера)
    theme_ui    TEXT                         -- мини-приложение: ios / android (NULL или пусто — по телефону)
);

CREATE TABLE IF NOT EXISTS bookings (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER NOT NULL,          -- 0 = демонстрационная запись
    username      TEXT,
    client_name   TEXT NOT NULL,
    phone         TEXT NOT NULL,
    service_id    TEXT NOT NULL,
    service_title TEXT NOT NULL,
    price         INTEGER NOT NULL,
    duration      INTEGER NOT NULL,
    day           TEXT NOT NULL,             -- YYYY-MM-DD (местное время мастера)
    start_min     INTEGER NOT NULL,
    end_min       INTEGER NOT NULL,
    status        TEXT NOT NULL DEFAULT 'pending',  -- pending/confirmed/declined/cancelled
    cancelled_by  TEXT,
    client_answer TEXT,                      -- 'coming' после «Приду»
    reminded      INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL,
    confirmed_at  TEXT,
    updated_at    TEXT,
    created_by    INTEGER,                   -- кто добавил вручную в кабинете мастера (NULL — клиент через бота)
    reminded_soon INTEGER NOT NULL DEFAULT 0,  -- второе напоминание (за пару часов) отправлено или уже не нужно
    review_asked  INTEGER NOT NULL DEFAULT 0,  -- после визита попросили оценку
    return_asked  INTEGER NOT NULL DEFAULT 0,  -- позвали записаться снова
    cancel_seen   INTEGER NOT NULL DEFAULT 0,  -- мастер посмотрел отмену клиента в мини-приложении
    salon_id      INTEGER NOT NULL DEFAULT 0,  -- чья запись: masters.id; 0 — салон из bot/salon.py (демо)
    currency      TEXT NOT NULL DEFAULT 'RUB', -- валюта цены на момент записи
    discount      INTEGER NOT NULL DEFAULT 0,  -- скидка в процентах по карте с лапками; price — уже со скидкой
    source        TEXT,                        -- кого привёл бот (bot/earned.py): wait — из листа ожидания, return — позвали снова,
                                               -- fill — «Заполнить окошки»; import — мастер перенёс из своих заметок
    photo_id      INTEGER,                     -- не используется: были фото работ
    prepay        INTEGER NOT NULL DEFAULT 0,  -- предоплата, которую просим у клиента (bot/prepay.py)
    prepay_state  TEXT,                        -- asked — ждём перевод, sent — клиент отметил перевод, got — деньги у мастера, off — без неё
    prepay_asked  INTEGER NOT NULL DEFAULT 0,  -- напомнили о предоплате
    no_show       INTEGER NOT NULL DEFAULT 0   -- 1: клиент не пришёл
);
CREATE INDEX IF NOT EXISTS ix_bookings_day ON bookings(day, status);
CREATE INDEX IF NOT EXISTS ix_bookings_user ON bookings(user_id, status);

-- карточки заявок, отправленные мастеру: чтобы обновлять их при смене статуса
CREATE TABLE IF NOT EXISTS master_cards (
    booking_id  INTEGER NOT NULL,
    chat_id     INTEGER NOT NULL,
    message_id  INTEGER NOT NULL,
    is_demo     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (booking_id, chat_id, message_id)
);

CREATE TABLE IF NOT EXISTS seeded_days (
    day TEXT PRIMARY KEY
);

-- аккаунты мастеров: каждый создаёт свой в мини-приложении. id — это salon_id записей и услуг
CREATE TABLE IF NOT EXISTS masters (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,           -- Telegram ID мастера; у одного человека может быть несколько кабинетов
    code       TEXT NOT NULL UNIQUE,       -- часть личной ссылки: t.me/<бот>?start=<code>
    name       TEXT NOT NULL,              -- название: салон или имя мастера
    master     TEXT NOT NULL,              -- имя мастера
    tagline    TEXT NOT NULL DEFAULT '',   -- чем занимается
    address    TEXT NOT NULL DEFAULT '',
    directions TEXT NOT NULL DEFAULT '',
    phone      TEXT NOT NULL DEFAULT '',
    telegram   TEXT,
    instagram  TEXT,
    currency   TEXT NOT NULL,
    created_at TEXT NOT NULL,
    paid_until TEXT NOT NULL,              -- до какого момента открыта запись (UTC)
    paid       INTEGER NOT NULL DEFAULT 0, -- 0 — идёт пробный период, 1 — подписку уже продлевали
    warned     TEXT,                       -- последнее напоминание о подписке: soon / over
    asked_at   TEXT,                       -- когда мастер последний раз просил продлить
    key        TEXT,                       -- ключ: с ним в кабинет входят с другого Telegram; у кабинетов одного мастера он общий
    auto       INTEGER NOT NULL DEFAULT 0  -- 1 — новые записи подтверждаются сами, 0 — мастер отвечает на каждую
);
-- входы в кабинеты по ключу: чей кабинет, с какого аккаунта на какой перешёл
CREATE TABLE IF NOT EXISTS key_moves (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    salon_id  INTEGER NOT NULL,
    from_user INTEGER NOT NULL,
    to_user   INTEGER NOT NULL,
    at        TEXT NOT NULL
);
-- ночные копии базы, которые бот отправил владельцу (bot/backup.py)
CREATE TABLE IF NOT EXISTS backups (
    day     TEXT PRIMARY KEY,
    size    INTEGER NOT NULL,
    sent_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS master_services (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    salon_id    INTEGER NOT NULL,
    title       TEXT NOT NULL,
    price       INTEGER NOT NULL,
    duration    INTEGER NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    repeat_days INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_services_salon ON master_services(salon_id);
-- к каким мастерам человек заходил по ссылке — чтобы переключаться между ними
CREATE TABLE IF NOT EXISTS visits (
    user_id  INTEGER NOT NULL,
    salon_id INTEGER NOT NULL,
    last_at  TEXT NOT NULL,
    PRIMARY KEY (user_id, salon_id)
);
-- оплаты подписки в Telegram Stars; charge_id не даёт засчитать один платёж дважды
CREATE TABLE IF NOT EXISTS payments (
    charge_id  TEXT PRIMARY KEY,
    salon_id   INTEGER NOT NULL,
    user_id    INTEGER NOT NULL,
    stars      INTEGER NOT NULL,
    paid_until TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- график мастера и личные копии тестеров. owner_id: 0 — салон из bot/salon.py,
-- больше нуля — демо-копия тестера (его Telegram ID), меньше нуля — аккаунт мастера (−masters.id)
CREATE TABLE IF NOT EXISTS work_hours (
    owner_id   INTEGER NOT NULL,
    weekday    INTEGER NOT NULL,           -- 0 = понедельник, 7 = обычный день (время для всех сразу)
    open_min   INTEGER,                    -- NULL = выходной
    close_min  INTEGER,
    PRIMARY KEY (owner_id, weekday)
);
CREATE TABLE IF NOT EXISTS days_off (
    owner_id INTEGER NOT NULL,
    day      TEXT NOT NULL,
    PRIMARY KEY (owner_id, day)
);
-- дата со своими часами и перерывами («780-840,960-990»)
CREATE TABLE IF NOT EXISTS day_shifts (
    owner_id  INTEGER NOT NULL,
    day       TEXT NOT NULL,
    start_min INTEGER NOT NULL,
    end_min   INTEGER NOT NULL,
    breaks    TEXT NOT NULL,
    PRIMARY KEY (owner_id, day)
);
CREATE TABLE IF NOT EXISTS blocked_hours (
    owner_id  INTEGER NOT NULL,
    day       TEXT NOT NULL,
    start_min INTEGER NOT NULL,
    PRIMARY KEY (owner_id, day, start_min)
);
-- настройки владельца графика (мастер = 0, тестер в демо = его ID): часовой пояс
CREATE TABLE IF NOT EXISTS prefs (
    owner_id INTEGER PRIMARY KEY,
    tz       TEXT
);
-- отзывы после визита: одна оценка на запись, текст — по желанию клиента
CREATE TABLE IF NOT EXISTS reviews (
    booking_id  INTEGER PRIMARY KEY,
    user_id     INTEGER NOT NULL,
    client_name TEXT NOT NULL,
    rating      INTEGER NOT NULL,          -- 1–5
    text        TEXT,
    created_at  TEXT NOT NULL,
    updated_at  TEXT
);
-- перерывы по дням недели: "780-840,960-990"; пустая строка — перерывов нет (перекрывает нижний слой)
CREATE TABLE IF NOT EXISTS weekly_breaks (
    owner_id INTEGER NOT NULL,
    weekday  INTEGER NOT NULL,
    breaks   TEXT NOT NULL,
    PRIMARY KEY (owner_id, weekday)
);
-- заметки мастера о клиенте; owner_id — как у графика, client — ключ из utils.client_key
CREATE TABLE IF NOT EXISTS client_notes (
    owner_id   INTEGER NOT NULL,
    client     TEXT NOT NULL,
    note       TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (owner_id, client)
);
-- лист ожидания: клиент ждёт свободное время в занятый день (bot/waitlist.py)
CREATE TABLE IF NOT EXISTS waitlist (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    salon_id   INTEGER NOT NULL,
    user_id    INTEGER NOT NULL,
    username   TEXT,
    name       TEXT NOT NULL,
    phone      TEXT NOT NULL,
    day        TEXT NOT NULL,
    services   TEXT NOT NULL,               -- id услуг через запятую
    offered    INTEGER NOT NULL DEFAULT 0,  -- 1: про свободное время уже написали; занято снова — опять 0
    created_at TEXT NOT NULL,
    UNIQUE (salon_id, user_id, day)
);
-- карта с лапками: визит — лапка, на полной карте скидка (bot/paws.py)
CREATE TABLE IF NOT EXISTS paw_cards (
    salon_id INTEGER PRIMARY KEY,
    goal     INTEGER NOT NULL,              -- сколько визитов нужно
    percent  INTEGER NOT NULL,
    since    TEXT NOT NULL,                 -- визиты считаем с этого дня
    active   INTEGER NOT NULL DEFAULT 1
);
-- переписка клиента и мастера (bot/chats.py). У каждой стороны своё: до какого сообщения прочитала (read), до какого
-- удалила у себя (gone), заблокировала ли собеседника (block), выключила ли уведомления (mute) и номер уведомления
-- о новых сообщениях в чате с ботом (note)
CREATE TABLE IF NOT EXISTS chats (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    salon_id     INTEGER NOT NULL,
    user_id      INTEGER NOT NULL,           -- клиент
    name         TEXT NOT NULL,              -- как клиента видит мастер
    created_at   TEXT NOT NULL,
    client_read  INTEGER NOT NULL DEFAULT 0,
    client_gone  INTEGER NOT NULL DEFAULT 0,
    client_block INTEGER NOT NULL DEFAULT 0,
    client_mute  INTEGER NOT NULL DEFAULT 0,
    client_note  INTEGER,
    master_read  INTEGER NOT NULL DEFAULT 0,
    master_gone  INTEGER NOT NULL DEFAULT 0,
    master_block INTEGER NOT NULL DEFAULT 0,
    master_mute  INTEGER NOT NULL DEFAULT 0,
    master_note  INTEGER,
    UNIQUE (salon_id, user_id)
);
CREATE TABLE IF NOT EXISTS chat_messages (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id    INTEGER NOT NULL,
    side       TEXT NOT NULL,                -- client / master: кто написал
    text       TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_chat_messages ON chat_messages(chat_id, id);
-- поддержка (bot/support.py): вопрос с номером, сообщения человека и ответы. Пока answered=0, новые сообщения
-- этого человека дополняют тот же вопрос
CREATE TABLE IF NOT EXISTS support_tickets (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    answered   INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_support_tickets ON support_tickets(user_id, answered);
CREATE TABLE IF NOT EXISTS support_messages (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id  INTEGER NOT NULL,
    user_id    INTEGER NOT NULL,             -- чья это переписка
    side       TEXT NOT NULL,                -- user — спросил человек, team — ответили мы
    text       TEXT NOT NULL,
    seen       INTEGER NOT NULL DEFAULT 0,   -- ответ открывали в приложении
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_support_messages ON support_messages(user_id, id);
-- сообщения бота, на которые можно ответить: card — вопрос в группе, ask — «напишите ответ», user — ответ у человека
CREATE TABLE IF NOT EXISTS support_cards (
    chat_id    INTEGER NOT NULL,
    message_id INTEGER NOT NULL,
    ticket_id  INTEGER NOT NULL,
    kind       TEXT NOT NULL,
    PRIMARY KEY (chat_id, message_id)
);
-- кошка, которую выбрал мастер: её видят и клиенты (пусто — белая)
CREATE TABLE IF NOT EXISTS salon_looks (
    salon_id INTEGER PRIMARY KEY,
    look     TEXT NOT NULL                  -- mono — чёрный кот и чёрное оформление
);
-- картинка для сторис: что мастер поменял в её виде (JSON, bot/accounts.py: parse_story_style)
CREATE TABLE IF NOT EXISTS story_styles (
    salon_id INTEGER PRIMARY KEY,
    style    TEXT NOT NULL
);
-- кого бот позвал «пора снова к мастеру»: запись после этого — его заслуга (bot/earned.py)
CREATE TABLE IF NOT EXISTS return_calls (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    salon_id     INTEGER NOT NULL,
    user_id      INTEGER NOT NULL,
    last_booking INTEGER NOT NULL,          -- последняя запись в базе в этот момент: новые идут после неё
    sent_at      TEXT NOT NULL,
    kind         TEXT NOT NULL DEFAULT 'return'  -- return — «пора снова», fill — мастер нажал «Заполнить окошки»
);
CREATE INDEX IF NOT EXISTS ix_return_calls ON return_calls(salon_id, user_id);
-- предоплата: сколько просить, с кого и куда переводить; деньги идут мастеру напрямую (bot/prepay.py)
CREATE TABLE IF NOT EXISTS prepay (
    salon_id INTEGER PRIMARY KEY,
    who      TEXT NOT NULL,                 -- all — со всех, new — кто впервые или в прошлый раз не пришёл
    amount   INTEGER NOT NULL,
    details  TEXT NOT NULL,                 -- карта, телефон или ссылка
    active   INTEGER NOT NULL DEFAULT 1,
    hours    INTEGER NOT NULL DEFAULT 6     -- столько ждём перевод, потом бот отменяет запись; 0 — без срока
);
-- клиенты из старых заметок мастера, у которых ещё нет ни одной записи (bot/importer.py)
CREATE TABLE IF NOT EXISTS known_clients (
    salon_id   INTEGER NOT NULL,
    client     TEXT NOT NULL,               -- ключ из utils.client_key
    name       TEXT NOT NULL,
    phone      TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (salon_id, client)
);
"""


@dataclass(frozen=True)
class Booking:
    id: int
    user_id: int
    username: str | None
    client_name: str
    phone: str
    service_id: str
    service_title: str
    price: int
    duration: int
    day: str
    start_min: int
    end_min: int
    status: str
    cancelled_by: str | None
    client_answer: str | None
    reminded: int
    created_at: str
    confirmed_at: str | None
    updated_at: str | None
    created_by: int | None = None
    reminded_soon: int = 0
    review_asked: int = 0
    return_asked: int = 0
    cancel_seen: int = 0
    salon_id: int = 0
    currency: str = "RUB"
    discount: int = 0
    source: str | None = None
    photo_id: int | None = None
    prepay: int = 0
    prepay_state: str | None = None
    prepay_asked: int = 0
    no_show: int = 0
    pay_until: str | None = None    # до какого времени ждём перевод; пусто — срока нет

    @property
    def income(self) -> int:
        """Сколько мастер заработал: если клиент не пришёл — только предоплата, если она была."""
        if not self.no_show:
            return self.price
        return self.prepay if self.prepay_state == "got" else 0

    @property
    def is_manual(self) -> bool:
        """Мастер добавил запись сам (клиент позвонил или написал в директ)."""
        return self.created_by is not None

    @property
    def shown_name(self) -> str:
        """Имя клиента для показа: у примеров из демо — на языке интерфейса."""
        if self.is_demo_sample:
            return _(self.client_name)
        return self.client_name

    @property
    def is_demo_sample(self) -> bool:
        return self.user_id == 0 and not self.is_manual and not self.salon_id


@dataclass(frozen=True)
class Review:
    booking_id: int
    user_id: int
    client_name: str
    rating: int
    text: str | None
    created_at: str
    day: str = ""             # дата визита
    service_title: str = ""

    @property
    def is_public(self) -> bool:
        """Хорошая оценка с текстом — её показываем другим клиентам."""
        return self.rating >= 4 and bool(self.text)


@dataclass(frozen=True)
class Wait:
    """Клиент ждёт свободное время в этот день."""

    id: int
    salon_id: int
    user_id: int
    username: str | None
    name: str
    phone: str
    day: str
    services: str
    offered: int
    created_at: str


@dataclass(frozen=True)
class PawCard:
    """Условия карты с лапками у мастера."""

    salon_id: int
    goal: int
    percent: int
    since: str
    active: int


@dataclass(frozen=True)
class Prepay:
    """Условия предоплаты у мастера."""

    salon_id: int
    who: str
    amount: int
    details: str
    active: int
    hours: int = 6


@dataclass(frozen=True)
class User:
    user_id: int
    username: str | None
    full_name: str | None
    name: str | None
    phone: str | None


@dataclass(frozen=True)
class Account:
    """Аккаунт мастера."""

    id: int
    user_id: int
    code: str
    name: str
    master: str
    tagline: str
    address: str
    directions: str
    phone: str
    telegram: str | None
    instagram: str | None
    currency: str
    created_at: str
    paid_until: str
    paid: int
    warned: str | None
    asked_at: str | None = None
    key: str | None = field(default=None, repr=False)
    auto: int = 0

    @property
    def is_away(self) -> bool:
        """Хозяин ушёл в другой кабинет: в этот можно вернуться только по ключу."""
        return self.user_id <= 0


@dataclass
class Copy:
    """Сколько всего в базе — чтобы сравнить копию с нынешними данными."""

    masters: int
    bookings: int

    SQL: ClassVar[str] = """SELECT (SELECT COUNT(*) FROM masters),
                                (SELECT COUNT(*) FROM bookings WHERE salon_id=0 OR salon_id IN (SELECT id FROM masters))"""


class SlotTaken(Exception):
    pass


@dataclass
class Chat:
    """Переписка клиента с кабинетом мастера; client_* и master_* — своё у каждой стороны (см. таблицу chats)."""

    id: int
    salon_id: int
    user_id: int
    created_at: str
    name: str
    client_read: int
    client_gone: int
    client_block: int
    client_mute: int
    client_note: int | None
    master_read: int
    master_gone: int
    master_block: int
    master_mute: int
    master_note: int | None

    def of(self, side: str, what: str) -> int:
        return getattr(self, f"{side}_{what}") or 0


@dataclass
class ChatMessage:
    id: int
    side: str
    text: str
    created_at: str


@dataclass(frozen=True)
class Ticket:
    """Вопрос в поддержку."""

    id: int
    user_id: int
    answered: int
    created_at: str


class TooManyCabinets(Exception):
    pass


@dataclass
class Elsewhere:
    """Занятое время мастера в другом его кабинете — уже в часовом поясе того кабинета, для которого спросили."""

    day: str
    start_min: int
    end_min: int
    cabinet: str


def _person(name: str) -> str:
    """Имя мастера для сравнения: «Алёна» и «алена » — один человек."""
    return " ".join(name.casefold().replace("ё", "е").split())


def _in_zone(b: Booking, there: str | None, here: str | None) -> list[tuple[str, int, int]]:
    """Время записи в другом часовом поясе; если визит переходит через полночь — двумя кусками."""
    if there == here or not there or not here:
        return [(b.day, b.start_min, b.end_min)]
    start = start_dt(b.day, b.start_min, ZoneInfo(there)).astimezone(ZoneInfo(here))
    begin = start.hour * 60 + start.minute
    end = begin + b.end_min - b.start_min
    pieces = [(start.date().isoformat(), begin, min(end, 1440))]
    if end > 1440:
        pieces.append(((start.date() + timedelta(days=1)).isoformat(), 0, end - 1440))
    return pieces


def _write_ranges(ranges) -> str:
    """[(780, 840), (960, 990)] -> '780-840,960-990'."""
    return ",".join(f"{a}-{b}" for a, b in ranges)


def _read_ranges(text: str) -> list[tuple[int, int]]:
    return [(int(a), int(b)) for a, b in (part.split("-") for part in text.split(",") if part)]


class Database:
    def __init__(self, path: str) -> None:
        self.path = path
        self._conn: aiosqlite.Connection | None = None
        self._booking_lock = asyncio.Lock()

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("База не открыта: вызовите await db.connect()")
        return self._conn

    async def connect(self) -> None:
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(self.path, isolation_level=None)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.execute("PRAGMA journal_mode=WAL")
        await self._conn.execute("PRAGMA foreign_keys=ON")
        await self._conn.executescript(SCHEMA)
        await self._migrate()

    async def _migrate(self) -> None:
        """Добавляет новые колонки в базу, созданную прошлой версией бота."""
        async with self.conn.execute("PRAGMA table_info(bookings)") as cur:
            columns = {row[1] for row in await cur.fetchall()}
        if "created_by" not in columns:
            await self.conn.execute("ALTER TABLE bookings ADD COLUMN created_by INTEGER")
        for flag in ("reminded_soon", "review_asked", "return_asked"):
            if flag not in columns:
                await self.conn.execute(f"ALTER TABLE bookings ADD COLUMN {flag} INTEGER NOT NULL DEFAULT 0")
                if flag == "reminded_soon":
                    # прошедшие визиты не трогаем: второе напоминание — только для будущих
                    await self.conn.execute("UPDATE bookings SET reminded_soon=1 WHERE day < date('now')")
                if flag in ("review_asked", "return_asked"):
                    # после обновления не просим отзыв за старые визиты и не зовём тех, кто был давно
                    await self.conn.execute(f"UPDATE bookings SET {flag}=1 WHERE day < date('now', '-2 day')")
        if "cancel_seen" not in columns:
            await self.conn.execute("ALTER TABLE bookings ADD COLUMN cancel_seen INTEGER NOT NULL DEFAULT 0")
            # о старых отменах мастер уже знает из чата
            await self.conn.execute("UPDATE bookings SET cancel_seen=1 WHERE status='cancelled'")
        if "salon_id" not in columns:   # всё, что было до аккаунтов, — записи салона из bot/salon.py
            await self.conn.execute("ALTER TABLE bookings ADD COLUMN salon_id INTEGER NOT NULL DEFAULT 0")
        if "currency" not in columns:
            await self.conn.execute("ALTER TABLE bookings ADD COLUMN currency TEXT NOT NULL DEFAULT 'RUB'")
        number = "INTEGER NOT NULL DEFAULT 0"
        for column, kind in (("discount", number), ("source", "TEXT"), ("photo_id", "INTEGER"), ("prepay", number),
                             ("prepay_state", "TEXT"), ("prepay_asked", number), ("no_show", number), ("pay_until", "TEXT")):
            if column not in columns:
                await self.conn.execute(f"ALTER TABLE bookings ADD COLUMN {column} {kind}")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS ix_bookings_salon ON bookings(salon_id, day, status)")
        async with self.conn.execute("PRAGMA table_info(users)") as cur:
            columns = {row[1] for row in await cur.fetchall()}
        if "salon_id" not in columns:   # чья запись открыта у человека; 0 — салон из bot/salon.py
            await self.conn.execute("ALTER TABLE users ADD COLUMN salon_id INTEGER NOT NULL DEFAULT 0")
        async with self.conn.execute("PRAGMA table_info(return_calls)") as cur:
            if "kind" not in {row[1] for row in await cur.fetchall()}:
                await self.conn.execute("ALTER TABLE return_calls ADD COLUMN kind TEXT NOT NULL DEFAULT 'return'")
        async with self.conn.execute("PRAGMA table_info(masters)") as cur:
            found = {row[1] for row in await cur.fetchall()}
        if "key" not in found:
            await self.conn.execute("ALTER TABLE masters ADD COLUMN key TEXT")
        if "auto" not in found:
            await self.conn.execute("ALTER TABLE masters ADD COLUMN auto INTEGER NOT NULL DEFAULT 0")
        await self._allow_many_cabinets()
        await self.conn.execute("CREATE INDEX IF NOT EXISTS ix_masters_key ON masters(key)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS ix_masters_user ON masters(user_id)")
        await self.conn.execute("UPDATE prepay SET who='new' WHERE who='risky'")   # вариант «кто подвёл» убран
        async with self.conn.execute("PRAGMA table_info(prepay)") as cur:
            if "hours" not in {row[1] for row in await cur.fetchall()}:
                await self.conn.execute("ALTER TABLE prepay ADD COLUMN hours INTEGER NOT NULL DEFAULT 6")
        if "role" not in columns:
            await self.conn.execute("ALTER TABLE users ADD COLUMN role TEXT")
        if "lang" not in columns:
            await self.conn.execute("ALTER TABLE users ADD COLUMN lang TEXT")
        if "tg_lang" not in columns:
            await self.conn.execute("ALTER TABLE users ADD COLUMN tg_lang TEXT")
        if "no_return" not in columns:
            await self.conn.execute("ALTER TABLE users ADD COLUMN no_return INTEGER NOT NULL DEFAULT 0")
        if "theme_mode" not in columns:
            await self.conn.execute("ALTER TABLE users ADD COLUMN theme_mode TEXT")
        if "theme_color" not in columns:
            await self.conn.execute("ALTER TABLE users ADD COLUMN theme_color TEXT")
        if "theme_ui" not in columns:
            await self.conn.execute("ALTER TABLE users ADD COLUMN theme_ui TEXT")

    async def _allow_many_cabinets(self) -> None:
        """Раньше кабинет у человека мог быть только один (UNIQUE у user_id). Убрать это SQLite умеет одним способом:
        пересобрать таблицу. Колонки, номера и ссылки остаются прежними, всё сразу или ничего."""
        async with self.conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='masters'") as cur:
            sql = (await cur.fetchone())[0]
        single = re.compile(r"(user_id\s+INTEGER NOT NULL) UNIQUE")
        if not single.search(sql):
            return
        table = re.sub(r"^CREATE TABLE \S+", "CREATE TABLE masters_new", single.sub(r"\1", sql), count=1)
        try:
            await self.conn.executescript(f"""
                BEGIN;
                {table};
                INSERT INTO masters_new SELECT * FROM masters;
                UPDATE sqlite_sequence SET seq=(SELECT seq FROM sqlite_sequence WHERE name='masters')
                    WHERE name='masters_new';
                DROP TABLE masters;
                ALTER TABLE masters_new RENAME TO masters;
                COMMIT;
            """)
        except BaseException:
            if self.conn.in_transaction:
                await self.conn.execute("ROLLBACK")
            raise

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    # ── копия базы ───────────────────────────────────────────────────────

    async def copy_to(self, path: str) -> None:
        """Целая копия базы одним файлом. Файла path ещё не должно быть."""
        await self.conn.execute("VACUUM INTO ?", (path,))

    async def replace_with(self, path: str) -> None:
        """Ставит на место базы файл path (он лежит рядом с ней). Прежняя база остаётся в <имя>.before."""
        before = self.path + ".before"
        async with self._booking_lock:
            await self.close()   # вместе с этим SQLite дописывает в файл всё, что было в журнале
            try:
                os.replace(self.path, before)
                os.replace(path, self.path)
                await self.connect()
            except BaseException:
                await self.close()
                if os.path.exists(before):
                    os.replace(before, self.path)
                await self.connect()
                raise

    async def totals(self) -> Copy:
        async with self.conn.execute(Copy.SQL) as cur:
            return Copy(*await cur.fetchone())

    async def has_backup(self, day: str) -> bool:
        async with self.conn.execute("SELECT 1 FROM backups WHERE day=?", (day,)) as cur:
            return await cur.fetchone() is not None

    async def add_backup(self, day: str, size: int) -> None:
        await self.conn.execute("INSERT OR REPLACE INTO backups(day, size, sent_at) VALUES (?, ?, ?)",
                                (day, size, utc_now_iso()))

    # ── пользователи ─────────────────────────────────────────────────────

    async def upsert_user(self, user_id: int, username: str | None, full_name: str | None) -> None:
        await self.conn.execute(
            """INSERT INTO users(user_id, username, full_name, created_at) VALUES (?, ?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET username=excluded.username, full_name=excluded.full_name""",
            (user_id, username, full_name, utc_now_iso()),
        )

    async def get_user(self, user_id: int) -> User | None:
        async with self.conn.execute(
            "SELECT user_id, username, full_name, name, phone FROM users WHERE user_id=?", (user_id,)
        ) as cur:
            row = await cur.fetchone()
        return User(**dict(row)) if row else None

    async def save_contacts(self, user_id: int, name: str, phone: str) -> None:
        await self.conn.execute(
            """INSERT INTO users(user_id, name, phone, created_at) VALUES (?, ?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET name=excluded.name, phone=excluded.phone""",
            (user_id, name, phone, utc_now_iso()),
        )

    async def get_role(self, user_id: int) -> str | None:
        async with self.conn.execute("SELECT role FROM users WHERE user_id=?", (user_id,)) as cur:
            row = await cur.fetchone()
        return row[0] if row else None

    async def set_role(self, user_id: int, role: str) -> None:
        await self.conn.execute(
            """INSERT INTO users(user_id, role, created_at) VALUES (?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET role=excluded.role""",
            (user_id, role, utc_now_iso()),
        )

    async def get_lang(self, user_id: int) -> str | None:
        return (await self.get_langs(user_id))[0]

    async def get_langs(self, user_id: int) -> tuple[str | None, str | None]:
        """(выбранный язык, язык Telegram)."""
        async with self.conn.execute("SELECT lang, tg_lang FROM users WHERE user_id=?", (user_id,)) as cur:
            row = await cur.fetchone()
        return (row[0], row[1]) if row else (None, None)

    async def set_tg_lang(self, user_id: int, lang: str) -> None:
        await self.conn.execute(
            """INSERT INTO users(user_id, tg_lang, created_at) VALUES (?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET tg_lang=excluded.tg_lang""",
            (user_id, lang, utc_now_iso()),
        )

    async def set_lang(self, user_id: int, lang: str) -> None:
        await self.conn.execute(
            """INSERT INTO users(user_id, lang, created_at) VALUES (?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET lang=excluded.lang""",
            (user_id, lang, utc_now_iso()),
        )

    async def get_look(self, user_id: int) -> tuple[str | None, str | None, str | None]:
        """Тема мини-приложения (light / dark), свой цвет (#rrggbb, mono, пусто — синий) и вид (ios / android, пусто —
        по телефону); None — ещё не выбирал."""
        async with self.conn.execute("SELECT theme_mode, theme_color, theme_ui FROM users WHERE user_id=?", (user_id,)) as cur:
            row = await cur.fetchone()
        return (row[0], row[1], row[2]) if row else (None, None, None)

    async def set_theme_mode(self, user_id: int, mode: str) -> None:
        await self.conn.execute(
            """INSERT INTO users(user_id, theme_mode, created_at) VALUES (?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET theme_mode=excluded.theme_mode""",
            (user_id, mode, utc_now_iso()),
        )

    async def set_theme_color(self, user_id: int, color: str | None) -> None:
        await self.conn.execute(
            """INSERT INTO users(user_id, theme_color, created_at) VALUES (?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET theme_color=excluded.theme_color""",
            (user_id, color, utc_now_iso()),
        )

    async def set_theme_ui(self, user_id: int, ui: str) -> None:
        await self.conn.execute(
            """INSERT INTO users(user_id, theme_ui, created_at) VALUES (?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET theme_ui=excluded.theme_ui""",
            (user_id, ui, utc_now_iso()),
        )

    async def salon_look(self, salon_id: int) -> str:
        async with self.conn.execute("SELECT look FROM salon_looks WHERE salon_id=?", (salon_id,)) as cur:
            row = await cur.fetchone()
        return row[0] if row else ""

    async def set_salon_look(self, salon_id: int, look: str) -> None:
        await self.conn.execute(
            "INSERT INTO salon_looks(salon_id, look) VALUES (?, ?) ON CONFLICT(salon_id) DO UPDATE SET look=excluded.look",
            (salon_id, look),
        )

    async def story_style(self, salon_id: int) -> dict:
        async with self.conn.execute("SELECT style FROM story_styles WHERE salon_id=?", (salon_id,)) as cur:
            row = await cur.fetchone()
        return json.loads(row[0]) if row else {}

    async def set_story_style(self, salon_id: int, style: dict) -> None:
        await self.conn.execute(
            "INSERT INTO story_styles(salon_id, style) VALUES (?, ?) ON CONFLICT(salon_id) DO UPDATE SET style=excluded.style",
            (salon_id, json.dumps(style, ensure_ascii=False)),
        )

    async def get_tz(self, owner_id: int) -> str | None:
        async with self.conn.execute("SELECT tz FROM prefs WHERE owner_id=?", (owner_id,)) as cur:
            row = await cur.fetchone()
        return row[0] if row else None

    async def set_tz(self, owner_id: int, tz: str | None) -> None:
        await self.conn.execute(
            "INSERT INTO prefs(owner_id, tz) VALUES (?, ?) ON CONFLICT(owner_id) DO UPDATE SET tz=excluded.tz",
            (owner_id, tz),
        )

    # ── аккаунты мастеров ────────────────────────────────────────────────

    PROFILE_FIELDS = ("name", "master", "tagline", "address", "directions", "phone", "telegram", "instagram", "currency")

    # подписка одна на все кабинеты человека, поэтому срок — самый поздний из них
    _ACCOUNTS = """SELECT m.*, (SELECT MAX(o.paid_until) FROM masters o WHERE o.user_id=m.user_id) AS shared_until,
                          (SELECT MAX(o.paid) FROM masters o WHERE o.user_id=m.user_id) AS shared_paid
                   FROM masters m """

    async def _accounts(self, rest: str, params: tuple = ()) -> list[Account]:
        async with self.conn.execute(self._ACCOUNTS + rest, params) as cur:
            rows = [dict(row) for row in await cur.fetchall()]
        for row in rows:
            row["paid_until"], row["paid"] = row.pop("shared_until"), row.pop("shared_paid")
        return [Account(**row) for row in rows]

    async def account(self, salon_id: int) -> Account | None:
        return next(iter(await self._accounts("WHERE m.id=?", (salon_id,))), None)

    async def account_of(self, user_id: int) -> Account | None:
        """Кабинет человека; если их несколько — тот, который он открывал последним."""
        return next(iter(await self._accounts(
            "LEFT JOIN visits v ON v.user_id=m.user_id AND v.salon_id=m.id WHERE m.user_id=?"
            " ORDER BY v.last_at DESC, m.id DESC LIMIT 1", (user_id,))), None)

    async def accounts_of(self, user_id: int) -> list[Account]:
        """Все кабинеты человека, первый — самый старый."""
        return await self._accounts("WHERE m.user_id=? ORDER BY m.id", (user_id,))

    async def cabinet_label(self, salon_id: int) -> str:
        """Название кабинета, если у его хозяина их несколько: тогда в сообщениях видно, о каком речь."""
        account = await self.account(salon_id) if salon_id else None
        many = account and not account.is_away and len(await self.accounts_of(account.user_id)) > 1
        return account.name if many else ""

    async def account_by_code(self, code: str) -> Account | None:
        return next(iter(await self._accounts("WHERE m.code=?", (code,))), None)

    async def accounts_by_key(self, key: str) -> list[Account]:
        """Кабинеты, которые открывает этот ключ."""
        return await self._accounts("WHERE m.key=? ORDER BY m.id", (key,))

    _SAME_KEY = "(id=? OR key=(SELECT key FROM masters WHERE id=?))"

    async def set_key(self, salon_id: int, key: str) -> None:
        """Меняет ключ этому кабинету и всем, у кого он с ним общий."""
        await self.conn.execute(f"UPDATE masters SET key=? WHERE {self._SAME_KEY}", (key, salon_id, salon_id))

    async def key_moves(self, salon_id: int) -> list[tuple[int, int, str]]:
        """Кто и когда входил по ключу: (с какого аккаунта, на какой, время), старые первыми."""
        async with self.conn.execute(
            "SELECT from_user, to_user, at FROM key_moves WHERE salon_id=? ORDER BY id", (salon_id,)
        ) as cur:
            return [tuple(row) for row in await cur.fetchall()]

    async def _script(self, statements: str) -> None:
        """Несколько запросов сразу или ни одного: по отдельности между ними вклинились бы чужие."""
        try:
            await self.conn.executescript(f"BEGIN;{statements}COMMIT;")
        except BaseException:
            if self.conn.in_transaction:
                await self.conn.execute("ROLLBACK")
            raise

    async def move_accounts(self, salon_ids: list[int], user_id: int) -> list[Account]:
        """Переносит кабинеты на другой Telegram-аккаунт. Возвращает, какие перешли и у кого они были до этого.

        Записи, услуги, график, заметки и ссылка привязаны к номеру кабинета и остаются как есть. Свои кабинеты
        нового хозяина тоже остаются: он будет переключаться между ними.
        """
        async with self._booking_lock:
            found = [await self.account(int(i)) for i in salon_ids]
            moved = [a for a in found if a is not None and a.user_id != user_id]
            new, now, script = int(user_id), utc_now_iso(), ""
            for a in moved:   # все значения — числа и дата, не ввод человека
                old, sid = int(a.user_id), int(a.id)
                script += f"""
                    UPDATE masters SET user_id={new} WHERE id={sid};
                    INSERT INTO key_moves(salon_id, from_user, to_user, at) VALUES ({sid}, {old}, {new}, '{now}');
                    -- цвет приложения едет вместе с мастером, если на новом аккаунте он ничего не выбирал
                    UPDATE users SET (theme_mode, theme_color) =
                            (SELECT o.theme_mode, o.theme_color FROM users o WHERE o.user_id={old})
                        WHERE user_id={new} AND theme_mode IS NULL AND theme_color IS NULL
                          AND EXISTS (SELECT 1 FROM users o WHERE o.user_id={old});
                    {self._forget(old, sid)}
                """
            if moved:
                await self._script(script)
            return moved

    @staticmethod
    def _forget(user_id: int, salon_id: int) -> str:
        """Прежнему хозяину кабинет больше не показываем и карточки заявок в его чате не обновляем."""
        return f"""
            UPDATE users SET salon_id=0, role=NULL WHERE user_id={user_id} AND salon_id={salon_id};
            DELETE FROM visits WHERE user_id={user_id} AND salon_id={salon_id};
            UPDATE chats SET master_note=NULL WHERE salon_id={salon_id};
            DELETE FROM master_cards WHERE chat_id={user_id}
                AND booking_id IN (SELECT id FROM bookings WHERE salon_id={salon_id});
        """

    async def close_account(self, salon_id: int, key: str) -> None:
        """Мастер убрал один из своих кабинетов. Данные целы, вернуться можно по новому ключу (его знает владелец бота)."""
        async with self._booking_lock:
            account = await self.account(salon_id)
            if account is None or account.is_away:
                return
            await self._script(f"""
                INSERT INTO key_moves(salon_id, from_user, to_user, at)
                    VALUES ({account.id}, {account.user_id}, {-account.id}, '{utc_now_iso()}');
                UPDATE masters SET user_id={-account.id} WHERE id={account.id};
                {self._forget(account.user_id, account.id)}
            """)
            await self.conn.execute("UPDATE masters SET key=? WHERE id=?", (key, account.id))

    async def accounts(self) -> list[Account]:
        return await self._accounts("ORDER BY m.id DESC")

    async def create_account(self, *, user_id: int, code: str, paid_until: str, services: list[dict],
                             paid: int = 0, key: str | None = None, limit: int = 1, **profile: object) -> int:
        """Аккаунт вместе с услугами. TooManyCabinets — у человека уже есть столько, сколько можно.

        Если ответ потерялся и человек нажал «Создать» ещё раз, второй такой же кабинет не появится.
        """
        fields = [f for f in self.PROFILE_FIELDS if f in profile]
        marks = ",".join("?" * (len(fields) + 6))
        async with self._booking_lock:
            own = await self.accounts_of(user_id)
            just_now = utc_ago_iso(timedelta(minutes=2))
            for a in own:
                if a.created_at >= just_now and all(getattr(a, f) == profile[f] for f in fields):
                    return a.id
            if len(own) >= limit:
                raise TooManyCabinets
            cur = await self.conn.execute(
                f"INSERT INTO masters(user_id, code, created_at, paid_until, paid, key, {', '.join(fields)}) VALUES ({marks})",
                (user_id, code, utc_now_iso(), paid_until, paid, key, *(profile[f] for f in fields)),
            )
            salon_id = int(cur.lastrowid)
            for service in services:
                await self.add_service(salon_id, **service)
        return salon_id

    async def update_account(self, salon_id: int, **profile: object) -> None:
        if not profile or any(f not in self.PROFILE_FIELDS for f in profile):
            raise ValueError(f"Неизвестные поля: {list(profile)}")
        sets = ", ".join(f"{f}=?" for f in profile)
        await self.conn.execute(f"UPDATE masters SET {sets} WHERE id=?", (*profile.values(), salon_id))

    async def set_auto(self, salon_id: int, on: bool) -> None:
        """Подтверждать новые записи сразу или ждать ответа мастера."""
        await self.conn.execute("UPDATE masters SET auto=? WHERE id=?", (int(on), salon_id))

    async def set_paid_until(self, salon_id: int, until: str) -> None:
        """Продлевает подписку на все кабинеты с этим ключом; напоминания о её конце снова понадобятся."""
        await self.conn.execute(f"UPDATE masters SET paid_until=?, paid=1 WHERE {self._SAME_KEY}", (until, salon_id, salon_id))
        await self.set_warned(salon_id, None)

    async def set_warned(self, salon_id: int, kind: str | None) -> None:
        """Напоминание о подписке одно на человека, сколько бы кабинетов у него ни было."""
        await self.conn.execute("UPDATE masters SET warned=? WHERE user_id=(SELECT user_id FROM masters WHERE id=?)",
                                (kind, salon_id))

    async def touch_ask(self, salon_id: int, now: str, before: str) -> bool:
        """Отмечает просьбу о продлении. False — мастер уже просил позже, чем before."""
        cur = await self.conn.execute(
            "UPDATE masters SET asked_at=? WHERE id=? AND (asked_at IS NULL OR asked_at<?)", (now, salon_id, before)
        )
        return cur.rowcount > 0

    async def has_payments(self, salon_id: int) -> bool:
        """Подписка в Stars оформлена — из любого кабинета этого человека."""
        async with self.conn.execute(
            """SELECT 1 FROM payments WHERE salon_id IN
                   (SELECT id FROM masters WHERE user_id=(SELECT user_id FROM masters WHERE id=?)) LIMIT 1""", (salon_id,)
        ) as cur:
            return await cur.fetchone() is not None

    async def add_payment(self, charge_id: str, salon_id: int, user_id: int, stars: int, until: str) -> bool:
        """False — этот платёж уже засчитан."""
        cur = await self.conn.execute(
            """INSERT OR IGNORE INTO payments(charge_id, salon_id, user_id, stars, paid_until, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (charge_id, salon_id, user_id, stars, until, utc_now_iso()),
        )
        return cur.rowcount > 0

    # услуги аккаунта; salon_id в каждом условии — чужую услугу не изменить, даже зная её номер

    async def services(self, salon_id: int) -> list[dict]:
        async with self.conn.execute(
            """SELECT id, title, price, duration, description, repeat_days FROM master_services
               WHERE salon_id=? ORDER BY id""", (salon_id,)
        ) as cur:
            return [dict(row) for row in await cur.fetchall()]

    async def add_service(self, salon_id: int, *, title: str, price: int, duration: int,
                          description: str = "", repeat_days: int = 0) -> int:
        cur = await self.conn.execute(
            """INSERT INTO master_services(salon_id, title, price, duration, description, repeat_days)
               VALUES (?, ?, ?, ?, ?, ?)""", (salon_id, title, price, duration, description, repeat_days),
        )
        return int(cur.lastrowid)

    async def update_service(self, salon_id: int, service_id: int, *, title: str, price: int, duration: int,
                             description: str, repeat_days: int) -> bool:
        cur = await self.conn.execute(
            """UPDATE master_services SET title=?, price=?, duration=?, description=?, repeat_days=?
               WHERE id=? AND salon_id=?""",
            (title, price, duration, description, repeat_days, service_id, salon_id),
        )
        return cur.rowcount > 0

    async def delete_service(self, salon_id: int, service_id: int) -> bool:
        cur = await self.conn.execute(
            "DELETE FROM master_services WHERE id=? AND salon_id=?", (service_id, salon_id)
        )
        return cur.rowcount > 0

    async def longest_repeat(self) -> int:
        async with self.conn.execute("SELECT MAX(repeat_days) FROM master_services") as cur:
            row = await cur.fetchone()
        return int(row[0] or 0)

    # ── чья запись открыта у человека ────────────────────────────────────

    async def get_place(self, user_id: int) -> int:
        async with self.conn.execute("SELECT salon_id FROM users WHERE user_id=?", (user_id,)) as cur:
            row = await cur.fetchone()
        return int(row[0]) if row else 0

    async def set_place(self, user_id: int, salon_id: int) -> None:
        now = utc_now_iso()
        await self.conn.execute(
            """INSERT INTO users(user_id, salon_id, created_at) VALUES (?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET salon_id=excluded.salon_id""",
            (user_id, salon_id, now),
        )
        if salon_id:
            await self.conn.execute(
                """INSERT INTO visits(user_id, salon_id, last_at) VALUES (?, ?, ?)
                   ON CONFLICT(user_id, salon_id) DO UPDATE SET last_at=excluded.last_at""",
                (user_id, salon_id, datetime.now(timezone.utc).isoformat()),   # с долями секунды: важно, что было последним
            )

    async def visited(self, user_id: int) -> list[Account]:
        """Мастера, к которым человек заходил по ссылке, последние сверху (своего аккаунта здесь нет)."""
        return await self._accounts("JOIN visits v ON v.salon_id=m.id WHERE v.user_id=? AND m.user_id<>?"
                                    " ORDER BY v.last_at DESC LIMIT 20", (user_id, user_id))

    # ── записи ───────────────────────────────────────────────────────────
    # salon_id — чьи записи: аккаунт мастера или 0 (салон из bot/salon.py). Если его забыть, запрос
    # попадёт в демо-салон, а не покажет чужое: «все записи сразу» не отдаёт ни один метод для экранов.

    async def elsewhere(self, day_from: str, day_to: str, salon_id: int) -> list[Elsewhere]:
        """Когда мастер занят в других своих кабинетах. Другое имя мастера — другой человек, он не мешает."""
        account = await self.account(salon_id) if salon_id else None
        if account is None or account.is_away:
            return []
        others = [a for a in await self.accounts_of(account.user_id)
                  if a.id != salon_id and _person(a.master) == _person(account.master)]
        if not others:
            return []
        here, near = await self.get_tz(-salon_id), timedelta(days=1)
        first, last = date.fromisoformat(day_from) - near, date.fromisoformat(day_to) + near   # пояса могут отличаться
        found = []
        for a in others:
            there = await self.get_tz(-a.id)
            for b in await self.bookings_between(first.isoformat(), last.isoformat(), salon_id=a.id):
                found += [Elsewhere(*piece, a.name) for piece in _in_zone(b, there, here) if day_from <= piece[0] <= day_to]
        return sorted(found, key=lambda x: (x.day, x.start_min))

    async def busy_intervals(self, day: str, salon_id: int = 0) -> list[tuple[int, int]]:
        """Занятое время: свои записи и записи того же мастера в других его кабинетах."""
        async with self.conn.execute(
            """SELECT start_min, end_min FROM bookings
               WHERE salon_id=? AND day=? AND status IN ('pending','confirmed')""",
            (salon_id, day),
        ) as cur:
            busy = [(r[0], r[1]) async for r in cur]
        return busy + [(x.start_min, x.end_min) for x in await self.elsewhere(day, day, salon_id)]

    async def create_booking(
        self,
        *,
        user_id: int,
        username: str | None,
        client_name: str,
        phone: str,
        service_id: str,
        service_title: str,
        price: int,
        duration: int,
        day: str,
        start_min: int,
        status: str = "pending",
        created_by: int | None = None,
        salon_id: int = 0,
        currency: str = "RUB",
        discount: int = 0,
        source: str | None = None,
        prepay: int = 0,
        pay_until: str | None = None,
        past: bool = False,
    ) -> int:
        """Создаёт запись. Если время пересекается с другой активной записью — SlotTaken.

        past — прошедший визит из заметок мастера: он уже был, поэтому пересечения не проверяем.
        """
        end_min = start_min + duration
        now = utc_now_iso()
        # Бот работает одним процессом, поэтому asyncio-блокировки достаточно:
        # проверка пересечения и вставка выполняются без вклинивания других записей.
        async with self._booking_lock:
            for s, e in [] if past else await self.busy_intervals(day, salon_id):
                if overlaps(start_min, end_min, s, e):
                    raise SlotTaken
            cur = await self.conn.execute(
                """INSERT INTO bookings(user_id, username, client_name, phone, service_id, service_title,
                                        price, duration, day, start_min, end_min, status, created_at,
                                        confirmed_at, updated_at, created_by, salon_id, currency,
                                        discount, source, prepay, prepay_state, pay_until)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (user_id, username, client_name, phone, service_id, service_title, price, duration,
                 day, start_min, end_min, status, now, now if status == "confirmed" else None, now, created_by,
                 salon_id, currency, discount, source, prepay, "asked" if prepay else None, pay_until),
            )
            booking_id = cur.lastrowid
        return int(booking_id)

    async def get_booking(self, booking_id: int) -> Booking | None:
        async with self.conn.execute("SELECT * FROM bookings WHERE id=?", (booking_id,)) as cur:
            row = await cur.fetchone()
        return Booking(**dict(row)) if row else None

    async def set_status(
        self, booking_id: int, status: str, *, from_statuses: tuple[str, ...], cancelled_by: str | None = None
    ) -> bool:
        """Меняет статус, только если текущий — из from_statuses. Возвращает True, если изменили."""
        now = utc_now_iso()
        placeholders = ",".join("?" * len(from_statuses))
        cur = await self.conn.execute(
            f"""UPDATE bookings SET status=?, updated_at=?,
                    confirmed_at = CASE WHEN ?='confirmed' THEN ? ELSE confirmed_at END,
                    cancelled_by = COALESCE(?, cancelled_by)
                WHERE id=? AND status IN ({placeholders})""",
            (status, now, status, now, cancelled_by, booking_id, *from_statuses),
        )
        return cur.rowcount > 0

    async def set_prepay_state(self, booking_id: int, state: str, *, from_states: tuple[str, ...]) -> bool:
        """Отметка о предоплате. True — изменили."""
        marks = ",".join("?" * len(from_states))
        cur = await self.conn.execute(
            f"UPDATE bookings SET prepay_state=?, updated_at=? WHERE id=? AND prepay_state IN ({marks})",
            (state, utc_now_iso(), booking_id, *from_states),
        )
        return cur.rowcount > 0

    async def set_pay_until(self, booking_id: int, until: str | None) -> None:
        await self.conn.execute("UPDATE bookings SET pay_until=? WHERE id=?", (until, booking_id))

    async def cancel_unpaid(self, booking_id: int) -> bool:
        """Отменяет заявку, если перевод так и не отметили. Одним запросом: клиент мог успеть в последний момент."""
        cur = await self.conn.execute(
            "UPDATE bookings SET status='cancelled', cancelled_by='unpaid', updated_at=?"
            " WHERE id=? AND status='pending' AND prepay_state='asked'", (utc_now_iso(), booking_id))
        return cur.rowcount > 0

    async def set_no_show(self, booking_id: int, value: bool) -> bool:
        cur = await self.conn.execute(
            "UPDATE bookings SET no_show=?, updated_at=? WHERE id=? AND status='confirmed' AND no_show<>?",
            (int(value), utc_now_iso(), booking_id, int(value)),
        )
        return cur.rowcount > 0

    async def set_client_answer(self, booking_id: int, answer: str) -> None:
        await self.conn.execute(
            "UPDATE bookings SET client_answer=?, updated_at=? WHERE id=?", (answer, utc_now_iso(), booking_id)
        )

    async def mark_reminded(self, booking_id: int) -> None:
        await self.conn.execute("UPDATE bookings SET reminded=1 WHERE id=?", (booking_id,))

    FLAGS = ("reminded", "reminded_soon", "review_asked", "return_asked", "cancel_seen", "prepay_asked")

    async def mark(self, booking_id: int, *flags: str) -> None:
        """Ставит отметки «уже отправлено» (из FLAGS)."""
        if not flags or any(f not in self.FLAGS for f in flags):
            raise ValueError(f"Неизвестная отметка: {flags}")
        sets = ", ".join(f"{f}=1" for f in flags)
        await self.conn.execute(f"UPDATE bookings SET {sets} WHERE id=?", (booking_id,))

    async def _select(self, where: str, params: tuple, order: str = "day, start_min") -> list[Booking]:
        async with self.conn.execute(f"SELECT * FROM bookings WHERE {where} ORDER BY {order}", params) as cur:
            return [Booking(**dict(r)) for r in await cur.fetchall()]

    @staticmethod
    def _scope(scope_user: int | None, salon_id: int) -> tuple[str, tuple]:
        """Записи одного салона. scope_user=None — все; иначе (демо): свои, примеры и добавленные им вручную."""
        if scope_user is None:
            return "salon_id = ?", (salon_id,)
        return ("salon_id = ? AND (user_id = ? OR (user_id = 0 AND (created_by IS NULL OR created_by = ?)))",
                (salon_id, scope_user, scope_user))

    async def user_upcoming(self, user_id: int, today: str, now_min: int, salon_id: int = 0) -> list[Booking]:
        return await self._select(
            "user_id=? AND salon_id=? AND status IN ('pending','confirmed') AND (day>? OR (day=? AND end_min>?))",
            (user_id, salon_id, today, today, now_min),
        )

    async def user_bookings(self, user_id: int, salon_id: int = 0, limit: int = 40) -> list[Booking]:
        """Все записи клиента к этому мастеру (любой статус), новые сверху."""
        return await self._select("user_id=? AND salon_id=?", (user_id, salon_id),
                                  order=f"day DESC, start_min DESC LIMIT {int(limit)}")

    async def bookings_between(
        self, day_from: str, day_to: str, scope_user: int | None = None, statuses: tuple[str, ...] = ACTIVE,
        salon_id: int = 0,
    ) -> list[Booking]:
        scope_sql, scope_params = self._scope(scope_user, salon_id)
        placeholders = ",".join("?" * len(statuses))
        return await self._select(
            f"day BETWEEN ? AND ? AND status IN ({placeholders}) AND {scope_sql}",
            (day_from, day_to, *statuses, *scope_params),
        )

    async def pending(self, today: str, now_min: int, scope_user: int | None = None,
                      salon_id: int = 0) -> list[Booking]:
        """Заявки, на которые ещё можно ответить: визит не начался."""
        scope_sql, scope_params = self._scope(scope_user, salon_id)
        return await self._select(
            f"status='pending' AND (day>? OR (day=? AND start_min>?)) AND {scope_sql}",
            (today, today, now_min, *scope_params),
        )

    async def fresh_cancels(self, today: str, now_min: int, scope_user: int | None = None,
                            salon_id: int = 0) -> list[Booking]:
        """Визиты, которые клиент отменил, а мастер ещё не посмотрел: последние отмены сверху."""
        scope_sql, scope_params = self._scope(scope_user, salon_id)
        return await self._select(
            f"status='cancelled' AND cancelled_by='client' AND cancel_seen=0"
            f" AND (day>? OR (day=? AND end_min>?)) AND {scope_sql}",
            (today, today, now_min, *scope_params), order="updated_at DESC, id DESC",
        )

    async def bookings_in_scope(self, scope_user: int | None, statuses: tuple[str, ...],
                                salon_id: int = 0) -> list[Booking]:
        """Все записи салона (для списка клиентов), новые сверху."""
        scope_sql, scope_params = self._scope(scope_user, salon_id)
        placeholders = ",".join("?" * len(statuses))
        return await self._select(f"status IN ({placeholders}) AND {scope_sql}", (*statuses, *scope_params),
                                  order="day DESC, start_min DESC")

    async def reminder_candidates(self, today: str) -> list[Booking]:
        """Подтверждённые записи клиентов (ко всем мастерам), где ещё не отправлено хотя бы одно напоминание."""
        return await self._select(
            "status='confirmed' AND (reminded=0 OR reminded_soon=0) AND user_id>0 AND day>=?", (today,)
        )

    async def after_visit_candidates(self, flag: str, day_from: str, day_to: str) -> list[Booking]:
        """Подтверждённые визиты клиентов за эти дни, где ещё не было сообщения flag (review_asked / return_asked)."""
        if flag not in ("review_asked", "return_asked"):
            raise ValueError(flag)
        return await self._select(
            f"status='confirmed' AND no_show=0 AND {flag}=0 AND user_id>0 AND day BETWEEN ? AND ?", (day_from, day_to)
        )

    async def has_booking_after(self, b: Booking) -> bool:
        """Есть ли у клиента запись к этому же мастеру позже этой — тогда звать снова не нужно."""
        async with self.conn.execute(
            """SELECT 1 FROM bookings WHERE user_id=? AND salon_id=? AND status IN ('pending','confirmed')
                   AND (day>? OR (day=? AND start_min>?)) LIMIT 1""",
            (b.user_id, b.salon_id, b.day, b.day, b.start_min),
        ) as cur:
            return await cur.fetchone() is not None

    async def add_return_call(self, salon_id: int, user_id: int, kind: str = "return") -> None:
        await self.conn.execute(
            """INSERT INTO return_calls(salon_id, user_id, last_booking, sent_at, kind)
               VALUES (?, ?, (SELECT COALESCE(MAX(id), 0) FROM bookings), ?, ?)""",
            (salon_id, user_id, utc_now_iso(), kind),
        )

    async def called_back(self, salon_id: int, user_id: int, since: str) -> str | None:
        """Бот недавно звал человека к этому мастеру, и он с тех пор ещё не записался: как звали (return / fill)."""
        async with self.conn.execute(
            """SELECT c.kind FROM return_calls c WHERE c.salon_id=? AND c.user_id=? AND c.sent_at>=?
                   AND NOT EXISTS (SELECT 1 FROM bookings b WHERE b.salon_id=c.salon_id AND b.user_id=c.user_id
                                   AND b.id>c.last_booking AND b.status IN ('pending','confirmed'))
               ORDER BY c.id DESC LIMIT 1""",
            (salon_id, user_id, since),
        ) as cur:
            row = await cur.fetchone()
        return row[0] if row else None

    async def last_calls(self, salon_id: int) -> dict[int, str]:
        """Когда бот последний раз звал каждого клиента этого мастера: {user_id: время}."""
        async with self.conn.execute(
            "SELECT user_id, MAX(sent_at) FROM return_calls WHERE salon_id=? GROUP BY user_id", (salon_id,)
        ) as cur:
            return {row[0]: row[1] async for row in cur}

    async def brought(self, salon_id: int, currency: str) -> list[Booking]:
        """Подтверждённые записи, которые привёл бот: и прошедшие, и будущие."""
        return await self._select("salon_id=? AND currency=? AND status='confirmed' AND no_show=0"
                                  " AND source IN ('wait','return','fill')",
                                  (salon_id, currency))

    async def muted(self) -> set[int]:
        """Кто попросил больше не звать."""
        async with self.conn.execute("SELECT user_id FROM users WHERE no_return=1") as cur:
            return {row[0] async for row in cur}

    async def no_return(self, user_id: int) -> bool:
        async with self.conn.execute("SELECT no_return FROM users WHERE user_id=?", (user_id,)) as cur:
            row = await cur.fetchone()
        return bool(row and row[0])

    async def set_no_return(self, user_id: int, value: bool = True) -> None:
        await self.conn.execute(
            """INSERT INTO users(user_id, no_return, created_at) VALUES (?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET no_return=excluded.no_return""",
            (user_id, int(value), utc_now_iso()),
        )

    async def made_since(self, salon_id: int, currency: str, since: str) -> list[Booking]:
        """Записи, сделанные с этого времени и не отменённые: всё, кроме перенесённого из заметок."""
        return await self._select("salon_id=? AND currency=? AND created_at>=? AND status='confirmed' AND no_show=0"
                                  " AND COALESCE(source, '')<>'import'", (salon_id, currency, since))

    # ── предоплата и «Не пришёл» ─────────────────────────────────────────

    async def prepay(self, salon_id: int) -> Prepay | None:
        async with self.conn.execute("SELECT * FROM prepay WHERE salon_id=?", (salon_id,)) as cur:
            row = await cur.fetchone()
        return Prepay(**dict(row)) if row else None

    async def set_prepay(self, salon_id: int, *, who: str, amount: int, details: str, active: bool, hours: int) -> None:
        await self.conn.execute(
            """INSERT INTO prepay(salon_id, who, amount, details, active, hours) VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(salon_id) DO UPDATE SET who=excluded.who, amount=excluded.amount, details=excluded.details,
                   active=excluded.active, hours=excluded.hours""", (salon_id, who, amount, details, int(active), hours),
        )

    async def telegram_visits(self, salon_id: int, since: str) -> list[Booking]:
        """Записи тех, кому бот может написать: последние сверху."""
        return await self._select("salon_id=? AND user_id>0 AND day>=? AND status IN ('pending','confirmed')",
                                  (salon_id, since), order="day DESC, start_min DESC")

    async def visits_of(self, salon_id: int, user_id: int, phone: str) -> list[Booking]:
        """Подтверждённые записи одного человека, по Telegram или по телефону, последние сверху."""
        return await self._select(
            "salon_id=? AND status='confirmed' AND ((user_id>0 AND user_id=?) OR (phone<>'' AND phone=?))",
            (salon_id, user_id, phone), order="day DESC, start_min DESC",
        )

    async def no_shows(self, salon_id: int) -> list[tuple[str, str]]:
        """Кто не пришёл: (имя, телефон) на каждый такой визит."""
        async with self.conn.execute("SELECT client_name, phone FROM bookings WHERE salon_id=? AND no_show=1",
                                     (salon_id,)) as cur:
            return [(row[0], row[1]) async for row in cur]

    async def prepay_waiting(self, day: str) -> list[Booking]:
        """Заявки без ответа мастера, где клиент ещё не отметил перевод: о нём не напоминали или идёт срок."""
        return await self._select("status='pending' AND prepay_state='asked' AND user_id>0 AND day>=?"
                                  " AND (prepay_asked=0 OR pay_until IS NOT NULL)",
                                  (day,))

    # ── клиенты из заметок мастера ───────────────────────────────────────

    async def add_known_client(self, salon_id: int, client: str, name: str, phone: str) -> bool:
        cur = await self.conn.execute(
            "INSERT OR IGNORE INTO known_clients(salon_id, client, name, phone, created_at) VALUES (?, ?, ?, ?, ?)",
            (salon_id, client, name, phone, utc_now_iso()),
        )
        return cur.rowcount > 0

    async def known_clients(self, salon_id: int) -> dict[str, tuple[str, str]]:
        """{ключ: (имя, телефон)}."""
        async with self.conn.execute("SELECT client, name, phone FROM known_clients WHERE salon_id=? ORDER BY rowid",
                                     (salon_id,)) as cur:
            return {row[0]: (row[1], row[2]) async for row in cur}

    # ── заметки о клиентах ───────────────────────────────────────────────

    async def notes(self, owner_id: int) -> dict[str, str]:
        async with self.conn.execute("SELECT client, note FROM client_notes WHERE owner_id=?", (owner_id,)) as cur:
            return {row[0]: row[1] async for row in cur}

    async def set_note(self, owner_id: int, client: str, note: str) -> None:
        """Пустая заметка удаляется."""
        if not note:
            await self.conn.execute("DELETE FROM client_notes WHERE owner_id=? AND client=?", (owner_id, client))
            return
        await self.conn.execute(
            """INSERT INTO client_notes(owner_id, client, note, updated_at) VALUES (?, ?, ?, ?)
               ON CONFLICT(owner_id, client) DO UPDATE SET note=excluded.note, updated_at=excluded.updated_at""",
            (owner_id, client, note, utc_now_iso()),
        )

    # ── переписка клиента и мастера ──────────────────────────────────────

    # имя — из последней записи клиента: мастер узнаёт его так же, как в списке клиентов
    _CHATS = """SELECT c.id, c.salon_id, c.user_id, c.created_at,
                       COALESCE((SELECT b.client_name FROM bookings b WHERE b.salon_id=c.salon_id AND b.user_id=c.user_id
                                 ORDER BY b.id DESC LIMIT 1), c.name) AS name,
                       c.client_read, c.client_gone, c.client_block, c.client_mute, c.client_note,
                       c.master_read, c.master_gone, c.master_block, c.master_mute, c.master_note
                FROM chats c """

    async def _chat(self, where: str, params: tuple) -> Chat | None:
        async with self.conn.execute(self._CHATS + where, params) as cur:
            row = await cur.fetchone()
        return Chat(**dict(row)) if row else None

    async def chat(self, chat_id: int) -> Chat | None:
        return await self._chat("WHERE c.id=?", (chat_id,))

    async def chat_with(self, salon_id: int, user_id: int) -> Chat | None:
        return await self._chat("WHERE c.salon_id=? AND c.user_id=?", (salon_id, user_id))

    async def open_chat(self, salon_id: int, user_id: int, name: str) -> Chat:
        await self.conn.execute(
            """INSERT INTO chats(salon_id, user_id, name, created_at) VALUES (?, ?, ?, ?)
               ON CONFLICT(salon_id, user_id) DO UPDATE SET name=excluded.name""",
            (salon_id, user_id, name, utc_now_iso()),
        )
        return await self.chat_with(salon_id, user_id)

    async def is_blocked(self, salon_id: int, user_id: int) -> bool:
        """Мастер заблокировал этого клиента: он не может ни писать, ни записываться."""
        async with self.conn.execute(
                "SELECT 1 FROM chats WHERE salon_id=? AND user_id=? AND master_block=1", (salon_id, user_id)) as cur:
            return await cur.fetchone() is not None

    async def blocked_clients(self, salon_id: int) -> set[int]:
        async with self.conn.execute("SELECT user_id FROM chats WHERE salon_id=? AND master_block=1", (salon_id,)) as cur:
            return {row[0] async for row in cur}

    async def set_chat(self, chat_id: int, **fields: int | None) -> None:
        if not fields or any(f.partition("_")[0] not in ("client", "master")
                             or f.partition("_")[2] not in ("read", "gone", "block", "mute", "note") for f in fields):
            raise ValueError(f"Неизвестные поля: {list(fields)}")
        sets = ", ".join(f"{f}=?" for f in fields)
        await self.conn.execute(f"UPDATE chats SET {sets} WHERE id=?", (*fields.values(), chat_id))

    async def chats_of(self, salon_id: int) -> list[dict]:
        """Переписки кабинета, последние сверху: чат, его последнее сообщение и сколько не прочитано мастером."""
        async with self.conn.execute(
            self._CHATS + """WHERE c.salon_id=? AND EXISTS (SELECT 1 FROM chat_messages m WHERE m.chat_id=c.id AND m.id>c.master_gone)
                              ORDER BY (SELECT MAX(m.id) FROM chat_messages m WHERE m.chat_id=c.id) DESC""", (salon_id,)) as cur:
            chats = [Chat(**dict(row)) async for row in cur]
        return [{"chat": c, "last": (await self.chat_messages(c.id, 0, limit=1))[0], "unread": await self.chat_unread(c, "master")}
                for c in chats]

    async def chat_messages(self, chat_id: int, after: int, before: int = 0, limit: int = 60) -> list[ChatMessage]:
        """Сообщения после after (и раньше before), не больше limit последних, по порядку."""
        async with self.conn.execute(
            f"SELECT id, side, text, created_at FROM chat_messages WHERE chat_id=? AND id>? {'AND id<?' if before else ''}"
            " ORDER BY id DESC LIMIT ?", (chat_id, after, *([before] if before else []), limit)) as cur:
            rows = await cur.fetchall()
        return [ChatMessage(*row) for row in reversed(rows)]

    async def chat_last(self, chat_id: int) -> int:
        async with self.conn.execute("SELECT MAX(id) FROM chat_messages WHERE chat_id=?", (chat_id,)) as cur:
            return (await cur.fetchone())[0] or 0

    async def chat_unread_texts(self, chat: Chat, side: str) -> list[str]:
        """Что второй человек написал, а эта сторона ещё не прочитала."""
        async with self.conn.execute(
            "SELECT text FROM chat_messages WHERE chat_id=? AND side<>? AND id>? ORDER BY id",
            (chat.id, side, max(chat.of(side, "read"), chat.of(side, "gone")))) as cur:
            return [row[0] async for row in cur]

    async def chat_unread(self, chat: Chat, side: str) -> int:
        return len(await self.chat_unread_texts(chat, side))

    async def chats_unread(self, salon_id: int) -> int:
        """В скольких переписках мастера ждёт непрочитанное."""
        async with self.conn.execute(
            """SELECT COUNT(*) FROM chats c WHERE c.salon_id=? AND EXISTS (SELECT 1 FROM chat_messages m
                 WHERE m.chat_id=c.id AND m.side='client' AND m.id>MAX(c.master_read, c.master_gone))""", (salon_id,)) as cur:
            return (await cur.fetchone())[0]

    async def chat_sent_since(self, chat_id: int, side: str, since: str) -> int:
        async with self.conn.execute("SELECT COUNT(*) FROM chat_messages WHERE chat_id=? AND side=? AND created_at>=?",
                                     (chat_id, side, since)) as cur:
            return (await cur.fetchone())[0]

    async def add_chat_message(self, chat_id: int, side: str, text: str) -> int:
        cur = await self.conn.execute("INSERT INTO chat_messages(chat_id, side, text, created_at) VALUES (?, ?, ?, ?)",
                                      (chat_id, side, text, utc_now_iso()))
        return int(cur.lastrowid)

    async def forget_chat(self, chat_id: int, side: str) -> None:
        """Удаляет переписку только у этой стороны. Что удалили обе, стираем совсем."""
        last = await self.chat_last(chat_id)
        await self.set_chat(chat_id, **{f"{side}_gone": last, f"{side}_read": last})
        await self.conn.execute(
            "DELETE FROM chat_messages WHERE chat_id=? AND id<=(SELECT MIN(client_gone, master_gone) FROM chats WHERE id=?)",
            (chat_id, chat_id))

    # ── поддержка ────────────────────────────────────────────────────────

    async def ticket(self, ticket_id: int) -> Ticket | None:
        async with self.conn.execute("SELECT * FROM support_tickets WHERE id=?", (ticket_id,)) as cur:
            row = await cur.fetchone()
        return Ticket(**dict(row)) if row else None

    async def open_ticket(self, user_id: int) -> tuple[Ticket, bool]:
        """Вопрос, на который ещё не ответили, или новый. Второе значение — новый ли."""
        cur = await self.conn.execute(
            "INSERT INTO support_tickets(user_id, created_at) SELECT ?, ?"
            " WHERE NOT EXISTS (SELECT 1 FROM support_tickets WHERE user_id=? AND answered=0)", (user_id, utc_now_iso(), user_id))
        if cur.rowcount > 0:
            return await self.ticket(int(cur.lastrowid)), True
        async with self.conn.execute("SELECT id FROM support_tickets WHERE user_id=? AND answered=0 ORDER BY id DESC", (user_id,)) as cur:
            return await self.ticket((await cur.fetchone())[0]), False

    async def set_answered(self, ticket_id: int) -> None:
        await self.conn.execute("UPDATE support_tickets SET answered=1 WHERE id=?", (ticket_id,))

    async def add_support_message(self, ticket_id: int, user_id: int, side: str, text: str) -> int:
        cur = await self.conn.execute("INSERT INTO support_messages(ticket_id, user_id, side, text, created_at) VALUES (?, ?, ?, ?, ?)",
                                      (ticket_id, user_id, side, text, utc_now_iso()))
        return int(cur.lastrowid)

    async def drop_support_message(self, message_id: int) -> None:
        """Вопрос никому не дошёл: как будто его не было."""
        await self.conn.execute("DELETE FROM support_messages WHERE id=?", (message_id,))
        await self.conn.execute("DELETE FROM support_tickets WHERE id NOT IN (SELECT ticket_id FROM support_messages)")

    async def support_messages(self, user_id: int, after: int = 0, before: int = 0, limit: int = 60) -> list[ChatMessage]:
        async with self.conn.execute(
            f"SELECT id, side, text, created_at FROM support_messages WHERE user_id=? AND id>? {'AND id<?' if before else ''}"
            " ORDER BY id DESC LIMIT ?", (user_id, after, *([before] if before else []), limit)) as cur:
            rows = await cur.fetchall()
        return [ChatMessage(*row) for row in reversed(rows)]

    async def support_read(self, user_id: int) -> int:
        """До какого своего сообщения человеку уже ответили."""
        async with self.conn.execute(
            "SELECT MAX(m.id) FROM support_messages m JOIN support_tickets q ON q.id=m.ticket_id"
            " WHERE m.user_id=? AND m.side='user' AND q.answered=1", (user_id,)) as cur:
            return (await cur.fetchone())[0] or 0

    async def support_unseen(self, user_id: int) -> int:
        async with self.conn.execute("SELECT COUNT(*) FROM support_messages WHERE user_id=? AND side='team' AND seen=0", (user_id,)) as cur:
            return (await cur.fetchone())[0]

    async def support_seen(self, user_id: int) -> None:
        await self.conn.execute("UPDATE support_messages SET seen=1 WHERE user_id=? AND side='team' AND seen=0", (user_id,))

    async def support_sent_since(self, user_id: int, since: str) -> int:
        async with self.conn.execute("SELECT COUNT(*) FROM support_messages WHERE user_id=? AND side='user' AND created_at>=?",
                                     (user_id, since)) as cur:
            return (await cur.fetchone())[0]

    async def add_support_card(self, chat_id: int, message_id: int, ticket_id: int, kind: str) -> None:
        await self.conn.execute("INSERT OR REPLACE INTO support_cards(chat_id, message_id, ticket_id, kind) VALUES (?, ?, ?, ?)",
                                (chat_id, message_id, ticket_id, kind))

    async def support_card(self, chat_id: int, message_id: int) -> tuple[int, str] | None:
        async with self.conn.execute("SELECT ticket_id, kind FROM support_cards WHERE chat_id=? AND message_id=?", (chat_id, message_id)) as cur:
            row = await cur.fetchone()
        return (row[0], row[1]) if row else None

    async def support_cards(self, ticket_id: int, kind: str) -> list[tuple[int, int]]:
        async with self.conn.execute("SELECT chat_id, message_id FROM support_cards WHERE ticket_id=? AND kind=?", (ticket_id, kind)) as cur:
            return [(row[0], row[1]) for row in await cur.fetchall()]

    # ── удаление данных по просьбе человека ──────────────────────────────

    async def _cabinets_ever(self, user_id: int) -> list[Account]:
        """Кабинеты человека вместе с теми, что он убрал: данные убранных тоже лежат в базе."""
        closed = ("m.user_id=-m.id AND (SELECT k.from_user FROM key_moves k WHERE k.salon_id=m.id ORDER BY k.id DESC LIMIT 1)=?")
        return await self._accounts(f"WHERE m.user_id=? OR ({closed}) ORDER BY m.id", (user_id, user_id))

    async def person_summary(self, user_id: int) -> dict:
        """Что есть у человека: visits — его записи как клиента, ahead — из них впереди, cabinets — его кабинеты,
        clients_ahead — будущие записи клиентов в этих кабинетах."""
        own, today = await self._cabinets_ever(user_id), utc_now_iso()[:10]
        marks = ",".join(str(int(a.id)) for a in own) or "-1"
        live = "status IN ('pending','confirmed') AND day>=?"
        async with self.conn.execute(
            f"""SELECT (SELECT COUNT(*) FROM bookings WHERE user_id=?), (SELECT COUNT(*) FROM bookings WHERE user_id=? AND {live}),
                       (SELECT COUNT(*) FROM bookings WHERE salon_id IN ({marks}) AND {live}),
                       (SELECT COUNT(*) FROM users WHERE user_id=?) + (SELECT COUNT(*) FROM support_tickets WHERE user_id=?)""",
            (user_id, user_id, today, today, user_id, user_id)) as cur:
            visits, ahead, clients_ahead, known = await cur.fetchone()
        return {"visits": visits, "ahead": ahead, "clients_ahead": clients_ahead, "cabinets": own, "known": bool(known or visits or own)}

    async def forget_person(self, user_id: int) -> None:
        """Стирает всё о человеке: его кабинеты целиком, а его записи у других мастеров остаются без имени и телефона."""
        async with self._booking_lock:
            uid = int(user_id)
            salons = [a.id for a in await self._cabinets_ever(uid)]
            async with self.conn.execute("SELECT id, user_id, salon_id, client_name, phone FROM bookings") as cur:
                rows = await cur.fetchall()
            own = {(r["salon_id"], client_key(r["client_name"], r["phone"])) for r in rows if r["user_id"] == uid}
            # те же мастера могли записать его и вручную, на тот же телефон
            visits = [r["id"] for r in rows if r["user_id"] == uid
                      or (r["user_id"] == 0 and (r["salon_id"], client_key(r["client_name"], r["phone"])) in own)]
            async with self.conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'") as cur:
                tables = [row[0] for row in await cur.fetchall()]
            columns = {}
            for table in tables:
                async with self.conn.execute(f"PRAGMA table_info({table})") as cur:
                    columns[table] = {row[1] for row in await cur.fetchall()}

            def wipe(column: str, values: str, keep: tuple[str, ...] = ()) -> str:
                return "".join(f"DELETE FROM {name} WHERE {column} IN ({values});" for name in tables
                               if column in columns[name] and name not in keep)

            script = ""
            if salons:   # payments не трогаем: сведения об оплате нужны для учёта, имени и телефона там нет
                ids = ",".join(map(str, salons))
                script += wipe("booking_id", f"SELECT id FROM bookings WHERE salon_id IN ({ids})")
                script += f"DELETE FROM chat_messages WHERE chat_id IN (SELECT id FROM chats WHERE salon_id IN ({ids}));"
                script += f"UPDATE users SET salon_id=0 WHERE salon_id IN ({ids}); DELETE FROM masters WHERE id IN ({ids});"
                script += wipe("owner_id", ",".join(str(-i) for i in salons)) + wipe("salon_id", ids, keep=("users", "payments"))
            for salon_id, client in own:
                key = client.replace("'", "''")
                script += (f"DELETE FROM client_notes WHERE owner_id={-salon_id} AND client='{key}';"
                           f"DELETE FROM known_clients WHERE salon_id={salon_id} AND client='{key}';")
            if visits:   # номер в имени — чтобы у мастера разные люди не слились в одного клиента
                ids = ",".join(map(str, visits))
                script += f"""
                    UPDATE reviews SET user_id=0, client_name='Клиент', text=NULL WHERE booking_id IN ({ids});
                    UPDATE bookings SET user_id=0, username=NULL, phone='', client_name='Клиент {min(visits)}' WHERE id IN ({ids});
                """
            script += f"""
                DELETE FROM chat_messages WHERE chat_id IN (SELECT id FROM chats WHERE user_id={uid});
                DELETE FROM support_cards WHERE ticket_id IN (SELECT id FROM support_tickets WHERE user_id={uid});
                UPDATE key_moves SET from_user=0 WHERE from_user={uid};
                UPDATE key_moves SET to_user=0 WHERE to_user={uid};
            """
            script += wipe("user_id", str(uid), keep=("bookings", "payments", "masters")) + wipe("owner_id", str(uid))
            await self._script(script)

    # ── лист ожидания ────────────────────────────────────────────────────

    async def _waits(self, where: str, params: tuple) -> list[Wait]:
        async with self.conn.execute(f"SELECT * FROM waitlist WHERE {where} ORDER BY id", params) as cur:
            return [Wait(**dict(row)) for row in await cur.fetchall()]

    async def wait(self, wait_id: int) -> Wait | None:
        return next(iter(await self._waits("id=?", (wait_id,))), None)

    # заблокированных не зовём и мастеру не показываем; разблокирует — снова ждут
    _WELCOME = ("NOT EXISTS (SELECT 1 FROM chats c WHERE c.salon_id=waitlist.salon_id AND c.user_id=waitlist.user_id"
                " AND c.master_block=1)")

    async def waits_of_salon(self, salon_id: int, day_from: str, day_to: str) -> list[Wait]:
        return await self._waits(f"salon_id=? AND day BETWEEN ? AND ? AND {self._WELCOME}", (salon_id, day_from, day_to))

    async def waits_of_user(self, user_id: int, salon_id: int, day_from: str) -> list[Wait]:
        return await self._waits("user_id=? AND salon_id=? AND day>=?", (user_id, salon_id, day_from))

    async def all_waits(self) -> list[Wait]:
        """Все, кто ждёт, у всех мастеров — только для фоновой проверки."""
        return await self._waits(self._WELCOME, ())

    async def add_wait(self, *, salon_id: int, user_id: int, username: str | None, name: str, phone: str,
                       day: str, services: str) -> None:
        await self.conn.execute(
            """INSERT INTO waitlist(salon_id, user_id, username, name, phone, day, services, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(salon_id, user_id, day) DO UPDATE SET username=excluded.username, name=excluded.name,
                   phone=excluded.phone, services=excluded.services, offered=0""",
            (salon_id, user_id, username, name, phone, day, services, utc_now_iso()),
        )

    async def set_offered(self, wait_id: int, offered: bool) -> bool:
        """False — уже стояло так же: другая проверка успела раньше, писать второй раз не нужно."""
        cur = await self.conn.execute(
            "UPDATE waitlist SET offered=? WHERE id=? AND offered<>?", (int(offered), wait_id, int(offered)))
        return cur.rowcount > 0

    async def drop_wait(self, wait_id: int, user_id: int) -> bool:
        cur = await self.conn.execute("DELETE FROM waitlist WHERE id=? AND user_id=?", (wait_id, user_id))
        return cur.rowcount > 0

    async def drop_wait_for_day(self, salon_id: int, user_id: int, day: str) -> None:
        await self.conn.execute("DELETE FROM waitlist WHERE salon_id=? AND user_id=? AND day=?", (salon_id, user_id, day))

    async def drop_old_waits(self, before: str) -> None:
        await self.conn.execute("DELETE FROM waitlist WHERE day<?", (before,))

    # ── карта с лапками ──────────────────────────────────────────────────

    async def paw_card(self, salon_id: int) -> PawCard | None:
        async with self.conn.execute("SELECT * FROM paw_cards WHERE salon_id=?", (salon_id,)) as cur:
            row = await cur.fetchone()
        return PawCard(**dict(row)) if row else None

    async def set_paw_card(self, salon_id: int, goal: int, percent: int, active: bool, today: str) -> None:
        """Счёт идёт с первого включения: выключили и включили снова — лапки на месте."""
        await self.conn.execute(
            """INSERT INTO paw_cards(salon_id, goal, percent, since, active) VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(salon_id) DO UPDATE SET goal=excluded.goal, percent=excluded.percent, active=excluded.active""",
            (salon_id, goal, percent, today, int(active)),
        )

    async def visits_for_paws(self, salon_id: int, user_id: int, phone: str, since: str) -> list[Booking]:
        """Визиты одного человека к мастеру. У клиента из Telegram — его записи и те, что мастер добавил сам
        на его телефон (телефон подтверждён записью у этого мастера). Без Telegram — всё по телефону."""
        if user_id > 0:
            whose = """(user_id=? OR (user_id=0 AND phone<>'' AND phone IN
                       (SELECT phone FROM bookings WHERE salon_id=? AND user_id=? AND status='confirmed')))"""
            params: tuple = (user_id, salon_id, user_id)
        elif phone:
            whose, params = "phone=?", (phone,)
        else:
            return []
        return await self._select(f"salon_id=? AND status IN ('pending','confirmed') AND day>=? AND {whose}",
                                  (salon_id, since, *params))

    # ── отзывы ───────────────────────────────────────────────────────────

    async def save_rating(self, booking: Booking, rating: int) -> bool:
        """Сохраняет оценку. True — оценка новая (а не исправленная)."""
        now = utc_now_iso()
        cur = await self.conn.execute(
            "UPDATE reviews SET rating=?, updated_at=? WHERE booking_id=?", (rating, now, booking.id)
        )
        if cur.rowcount:
            return False
        await self.conn.execute(
            """INSERT INTO reviews(booking_id, user_id, client_name, rating, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (booking.id, booking.user_id, booking.client_name, rating, now, now),
        )
        return True

    async def save_review_text(self, booking_id: int, text: str) -> None:
        await self.conn.execute(
            "UPDATE reviews SET text=?, updated_at=? WHERE booking_id=?", (text, utc_now_iso(), booking_id)
        )

    async def get_review(self, booking_id: int) -> Review | None:
        found = await self._reviews("r.booking_id=?", (booking_id,), limit=1)
        return found[0] if found else None

    async def reviews(self, *, where: str = "1=1", params: tuple = (), limit: int = 20,
                      salon_id: int = 0) -> list[Review]:
        """Отзывы об этом мастере с датой и услугами визита, новые сверху."""
        return await self._reviews(f"COALESCE(b.salon_id, 0)=? AND {where}", (salon_id, *params), limit)

    async def _reviews(self, where: str, params: tuple, limit: int) -> list[Review]:
        async with self.conn.execute(
            f"""SELECT r.booking_id, r.user_id, r.client_name, r.rating, r.text, r.created_at,
                       COALESCE(b.day, '') AS day, COALESCE(b.service_title, '') AS service_title
                FROM reviews r LEFT JOIN bookings b ON b.id = r.booking_id
                WHERE {where} ORDER BY r.created_at DESC, r.booking_id DESC LIMIT {int(limit)}""",
            params,
        ) as cur:
            return [Review(**dict(row)) for row in await cur.fetchall()]

    async def review_stats(self, user_id: int | None = None, salon_id: int = 0) -> tuple[int, float]:
        """(сколько оценок, средняя). user_id — только оценки этого человека (для демо)."""
        where, params = ("AND r.user_id=?", (user_id,)) if user_id is not None else ("", ())
        async with self.conn.execute(
            f"""SELECT COUNT(*), AVG(r.rating) FROM reviews r LEFT JOIN bookings b ON b.id = r.booking_id
                WHERE COALESCE(b.salon_id, 0)=? {where}""", (salon_id, *params)
        ) as cur:
            count, avg = await cur.fetchone()
        return int(count or 0), float(avg or 0)

    # ── карточки для мастера ─────────────────────────────────────────────

    async def add_master_card(self, booking_id: int, chat_id: int, message_id: int, is_demo: bool) -> None:
        await self.conn.execute(
            "INSERT OR IGNORE INTO master_cards(booking_id, chat_id, message_id, is_demo) VALUES (?, ?, ?, ?)",
            (booking_id, chat_id, message_id, int(is_demo)),
        )

    async def master_cards(self, booking_id: int) -> list[tuple[int, int, bool]]:
        async with self.conn.execute(
            "SELECT chat_id, message_id, is_demo FROM master_cards WHERE booking_id=?", (booking_id,)
        ) as cur:
            return [(r[0], r[1], bool(r[2])) for r in await cur.fetchall()]

    # ── демо-данные ──────────────────────────────────────────────────────

    async def is_seeded(self, day: str) -> bool:
        async with self.conn.execute("SELECT 1 FROM seeded_days WHERE day=?", (day,)) as cur:
            return await cur.fetchone() is not None

    async def mark_seeded(self, day: str) -> None:
        await self.conn.execute("INSERT OR IGNORE INTO seeded_days(day) VALUES (?)", (day,))

    # ── график ───────────────────────────────────────────────────────────

    async def work_hours(self, owner_id: int) -> dict[int, tuple[int, int] | None]:
        async with self.conn.execute(
            "SELECT weekday, open_min, close_min FROM work_hours WHERE owner_id=?", (owner_id,)
        ) as cur:
            return {r[0]: (r[1], r[2]) if r[1] is not None else None for r in await cur.fetchall()}

    async def set_work_hours(self, owner_id: int, weekday: int, hours: tuple[int, int] | None) -> None:
        open_min, close_min = hours if hours else (None, None)
        await self.conn.execute(
            """INSERT INTO work_hours(owner_id, weekday, open_min, close_min) VALUES (?, ?, ?, ?)
               ON CONFLICT(owner_id, weekday) DO UPDATE SET open_min=excluded.open_min, close_min=excluded.close_min""",
            (owner_id, weekday, open_min, close_min),
        )

    async def days_off(self, owner_id: int) -> set[str]:
        async with self.conn.execute("SELECT day FROM days_off WHERE owner_id=?", (owner_id,)) as cur:
            return {r[0] for r in await cur.fetchall()}

    async def set_day_off(self, owner_id: int, day: str, off: bool) -> None:
        if off:
            await self.conn.execute("INSERT OR IGNORE INTO days_off(owner_id, day) VALUES (?, ?)", (owner_id, day))
        else:
            await self.conn.execute("DELETE FROM days_off WHERE owner_id=? AND day=?", (owner_id, day))

    async def day_shifts(self, owner_id: int) -> dict[str, tuple]:
        """Даты со своим временем: день -> ((с, до), перерывы)."""
        async with self.conn.execute(
            "SELECT day, start_min, end_min, breaks FROM day_shifts WHERE owner_id=?", (owner_id,)
        ) as cur:
            return {day: ((start, end), tuple(_read_ranges(text))) for day, start, end, text in await cur.fetchall()}

    async def set_day_shift(self, owner_id: int, day: str, shift: tuple | None) -> None:
        await self.conn.execute("DELETE FROM day_shifts WHERE owner_id=? AND day=?", (owner_id, day))
        if shift:
            (start, end), breaks = shift
            await self.conn.execute(
                "INSERT INTO day_shifts(owner_id, day, start_min, end_min, breaks) VALUES (?, ?, ?, ?, ?)",
                (owner_id, day, start, end, _write_ranges(breaks)),
            )

    async def blocked_hours(self, owner_id: int) -> dict[str, set[int]]:
        result: dict[str, set[int]] = {}
        async with self.conn.execute(
            "SELECT day, start_min FROM blocked_hours WHERE owner_id=?", (owner_id,)
        ) as cur:
            for day, start in await cur.fetchall():
                result.setdefault(day, set()).add(start)
        return result

    async def toggle_blocked_hour(self, owner_id: int, day: str, start_min: int) -> bool:
        """Закрывает час или открывает обратно. Возвращает True, если час теперь закрыт."""
        cur = await self.conn.execute(
            "DELETE FROM blocked_hours WHERE owner_id=? AND day=? AND start_min=?", (owner_id, day, start_min)
        )
        if cur.rowcount:
            return False
        await self.conn.execute(
            "INSERT INTO blocked_hours(owner_id, day, start_min) VALUES (?, ?, ?)", (owner_id, day, start_min)
        )
        return True

    async def open_hours(self, owner_id: int, day: str) -> None:
        await self.conn.execute("DELETE FROM blocked_hours WHERE owner_id=? AND day=?", (owner_id, day))

    async def weekly_breaks(self, owner_id: int) -> dict[int, list[tuple[int, int]]]:
        """Перерывы по дням недели. Есть ключ — этот слой задаёт перерывы дня (возможно, пустые)."""
        async with self.conn.execute(
            "SELECT weekday, breaks FROM weekly_breaks WHERE owner_id=?", (owner_id,)
        ) as cur:
            return {wd: _read_ranges(text) for wd, text in await cur.fetchall()}

    async def set_weekly_breaks(self, owner_id: int, weekday: int, breaks: list[tuple[int, int]]) -> None:
        await self.conn.execute(
            """INSERT INTO weekly_breaks(owner_id, weekday, breaks) VALUES (?, ?, ?)
               ON CONFLICT(owner_id, weekday) DO UPDATE SET breaks=excluded.breaks""",
            (owner_id, weekday, _write_ranges(breaks)),
        )

    async def reset_schedule(self, owner_id: int) -> None:
        for table in ("work_hours", "days_off", "day_shifts", "blocked_hours", "weekly_breaks"):
            await self.conn.execute(f"DELETE FROM {table} WHERE owner_id=?", (owner_id,))
