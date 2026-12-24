"""Хранилище на SQLite (aiosqlite)."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path

import aiosqlite

from .utils import overlaps, utc_now_iso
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
    theme       TEXT,                        -- цветовая тема мини-приложения (NULL — обычная)
    theme_mode  TEXT                         -- auto / light / dark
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
    return_asked  INTEGER NOT NULL DEFAULT 0   -- позвали записаться снова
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

-- график мастера (owner_id = 0) и личные копии тестеров в демо (owner_id = их Telegram ID)
CREATE TABLE IF NOT EXISTS work_hours (
    owner_id   INTEGER NOT NULL,
    weekday    INTEGER NOT NULL,           -- 0 = понедельник
    open_min   INTEGER,                    -- NULL = выходной
    close_min  INTEGER,
    PRIMARY KEY (owner_id, weekday)
);
CREATE TABLE IF NOT EXISTS days_off (
    owner_id INTEGER NOT NULL,
    day      TEXT NOT NULL,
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
        return self.user_id == 0 and not self.is_manual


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
class User:
    user_id: int
    username: str | None
    full_name: str | None
    name: str | None
    phone: str | None


class SlotTaken(Exception):
    pass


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
        async with self.conn.execute("PRAGMA table_info(users)") as cur:
            columns = {row[1] for row in await cur.fetchall()}
        if "role" not in columns:
            await self.conn.execute("ALTER TABLE users ADD COLUMN role TEXT")
        if "lang" not in columns:
            await self.conn.execute("ALTER TABLE users ADD COLUMN lang TEXT")
        if "tg_lang" not in columns:
            await self.conn.execute("ALTER TABLE users ADD COLUMN tg_lang TEXT")
        if "no_return" not in columns:
            await self.conn.execute("ALTER TABLE users ADD COLUMN no_return INTEGER NOT NULL DEFAULT 0")
        for column in ("theme", "theme_mode"):
            if column not in columns:
                await self.conn.execute(f"ALTER TABLE users ADD COLUMN {column} TEXT")

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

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

    async def get_look(self, user_id: int) -> tuple[str | None, str | None]:
        """(тема, режим) мини-приложения; None — человек ещё не выбирал."""
        async with self.conn.execute("SELECT theme, theme_mode FROM users WHERE user_id=?", (user_id,)) as cur:
            row = await cur.fetchone()
        return (row[0], row[1]) if row else (None, None)

    async def set_look(self, user_id: int, theme: str | None = None, mode: str | None = None) -> None:
        """Меняет только то, что передали."""
        await self.conn.execute(
            """INSERT INTO users(user_id, theme, theme_mode, created_at) VALUES (?, ?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET theme=COALESCE(excluded.theme, theme),
                                                  theme_mode=COALESCE(excluded.theme_mode, theme_mode)""",
            (user_id, theme, mode, utc_now_iso()),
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

    # ── записи ───────────────────────────────────────────────────────────

    async def busy_intervals(self, day: str) -> list[tuple[int, int]]:
        async with self.conn.execute(
            "SELECT start_min, end_min FROM bookings WHERE day=? AND status IN ('pending','confirmed')",
            (day,),
        ) as cur:
            return [(r[0], r[1]) async for r in cur]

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
    ) -> int:
        """Создаёт запись. Если время пересекается с другой активной записью — SlotTaken."""
        end_min = start_min + duration
        now = utc_now_iso()
        # Бот работает одним процессом, поэтому asyncio-блокировки достаточно:
        # проверка пересечения и вставка выполняются без вклинивания других записей.
        async with self._booking_lock:
            for s, e in await self.busy_intervals(day):
                if overlaps(start_min, end_min, s, e):
                    raise SlotTaken
            cur = await self.conn.execute(
                """INSERT INTO bookings(user_id, username, client_name, phone, service_id, service_title,
                                        price, duration, day, start_min, end_min, status, created_at,
                                        confirmed_at, updated_at, created_by)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (user_id, username, client_name, phone, service_id, service_title, price, duration,
                 day, start_min, end_min, status, now, now if status == "confirmed" else None, now, created_by),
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

    async def set_client_answer(self, booking_id: int, answer: str) -> None:
        await self.conn.execute(
            "UPDATE bookings SET client_answer=?, updated_at=? WHERE id=?", (answer, utc_now_iso(), booking_id)
        )

    async def mark_reminded(self, booking_id: int) -> None:
        await self.conn.execute("UPDATE bookings SET reminded=1 WHERE id=?", (booking_id,))

    FLAGS = ("reminded", "reminded_soon", "review_asked", "return_asked")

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
    def _scope(scope_user: int | None) -> tuple[str, tuple]:
        """None — все записи. Иначе (демо): свои, примеры и добавленные этим тестером вручную."""
        if scope_user is None:
            return "1=1", ()
        return "(user_id = ? OR (user_id = 0 AND (created_by IS NULL OR created_by = ?)))", (scope_user, scope_user)

    async def user_upcoming(self, user_id: int, today: str, now_min: int) -> list[Booking]:
        return await self._select(
            "user_id=? AND status IN ('pending','confirmed') AND (day>? OR (day=? AND end_min>?))",
            (user_id, today, today, now_min),
        )

    async def user_bookings(self, user_id: int, limit: int = 40) -> list[Booking]:
        """Все записи клиента (любой статус), новые сверху."""
        return await self._select("user_id=?", (user_id,), order=f"day DESC, start_min DESC LIMIT {int(limit)}")

    async def bookings_between(
        self, day_from: str, day_to: str, scope_user: int | None = None, statuses: tuple[str, ...] = ACTIVE
    ) -> list[Booking]:
        scope_sql, scope_params = self._scope(scope_user)
        placeholders = ",".join("?" * len(statuses))
        return await self._select(
            f"day BETWEEN ? AND ? AND status IN ({placeholders}) AND {scope_sql}",
            (day_from, day_to, *statuses, *scope_params),
        )

    async def pending(self, today: str, now_min: int, scope_user: int | None = None) -> list[Booking]:
        """Заявки, на которые ещё можно ответить: визит не начался."""
        scope_sql, scope_params = self._scope(scope_user)
        return await self._select(
            f"status='pending' AND (day>? OR (day=? AND start_min>?)) AND {scope_sql}",
            (today, today, now_min, *scope_params),
        )

    async def bookings_in_scope(self, scope_user: int | None, statuses: tuple[str, ...]) -> list[Booking]:
        """Все записи (для списка клиентов), новые сверху."""
        scope_sql, scope_params = self._scope(scope_user)
        placeholders = ",".join("?" * len(statuses))
        return await self._select(f"status IN ({placeholders}) AND {scope_sql}", (*statuses, *scope_params),
                                  order="day DESC, start_min DESC")

    async def reminder_candidates(self, today: str) -> list[Booking]:
        """Подтверждённые записи клиентов, которым ещё не отправлено хотя бы одно напоминание."""
        return await self._select(
            "status='confirmed' AND (reminded=0 OR reminded_soon=0) AND user_id>0 AND day>=?", (today,)
        )

    async def after_visit_candidates(self, flag: str, day_from: str, day_to: str) -> list[Booking]:
        """Подтверждённые визиты клиентов за эти дни, где ещё не было сообщения flag (review_asked / return_asked)."""
        if flag not in ("review_asked", "return_asked"):
            raise ValueError(flag)
        return await self._select(
            f"status='confirmed' AND {flag}=0 AND user_id>0 AND day BETWEEN ? AND ?", (day_from, day_to)
        )

    async def has_booking_after(self, user_id: int, day: str, start_min: int) -> bool:
        """Есть ли у клиента запись позже этой (будущая или уже прошедшая) — тогда звать снова не нужно."""
        async with self.conn.execute(
            """SELECT 1 FROM bookings WHERE user_id=? AND status IN ('pending','confirmed')
                   AND (day>? OR (day=? AND start_min>?)) LIMIT 1""",
            (user_id, day, day, start_min),
        ) as cur:
            return await cur.fetchone() is not None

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
        found = await self.reviews(where="r.booking_id=?", params=(booking_id,), limit=1)
        return found[0] if found else None

    async def reviews(self, *, where: str = "1=1", params: tuple = (), limit: int = 20) -> list[Review]:
        """Отзывы с датой и услугами визита, новые сверху."""
        async with self.conn.execute(
            f"""SELECT r.booking_id, r.user_id, r.client_name, r.rating, r.text, r.created_at,
                       COALESCE(b.day, '') AS day, COALESCE(b.service_title, '') AS service_title
                FROM reviews r LEFT JOIN bookings b ON b.id = r.booking_id
                WHERE {where} ORDER BY r.created_at DESC, r.booking_id DESC LIMIT {int(limit)}""",
            params,
        ) as cur:
            return [Review(**dict(row)) for row in await cur.fetchall()]

    async def review_stats(self, user_id: int | None = None) -> tuple[int, float]:
        """(сколько оценок, средняя). user_id — только оценки этого человека (для демо)."""
        where, params = ("user_id=?", (user_id,)) if user_id is not None else ("1=1", ())
        async with self.conn.execute(f"SELECT COUNT(*), AVG(rating) FROM reviews WHERE {where}", params) as cur:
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

    async def set_blocked_hour(self, owner_id: int, day: str, start_min: int, blocked: bool) -> None:
        if blocked:
            await self.conn.execute(
                "INSERT OR IGNORE INTO blocked_hours(owner_id, day, start_min) VALUES (?, ?, ?)",
                (owner_id, day, start_min),
            )
        else:
            await self.conn.execute(
                "DELETE FROM blocked_hours WHERE owner_id=? AND day=? AND start_min=?", (owner_id, day, start_min)
            )

    async def weekly_breaks(self, owner_id: int) -> dict[int, list[tuple[int, int]]]:
        """Перерывы по дням недели. Есть ключ — этот слой задаёт перерывы дня (возможно, пустые)."""
        result: dict[int, list[tuple[int, int]]] = {}
        async with self.conn.execute(
            "SELECT weekday, breaks FROM weekly_breaks WHERE owner_id=?", (owner_id,)
        ) as cur:
            for wd, text in await cur.fetchall():
                ranges = []
                for part in filter(None, text.split(",")):
                    a, b = part.split("-")
                    ranges.append((int(a), int(b)))
                result[wd] = ranges
        return result

    async def set_weekly_breaks(self, owner_id: int, weekday: int, breaks: list[tuple[int, int]]) -> None:
        text = ",".join(f"{a}-{b}" for a, b in breaks)
        await self.conn.execute(
            """INSERT INTO weekly_breaks(owner_id, weekday, breaks) VALUES (?, ?, ?)
               ON CONFLICT(owner_id, weekday) DO UPDATE SET breaks=excluded.breaks""",
            (owner_id, weekday, text),
        )

    async def reset_schedule(self, owner_id: int) -> None:
        for table in ("work_hours", "days_off", "blocked_hours", "weekly_breaks"):
            await self.conn.execute(f"DELETE FROM {table} WHERE owner_id=?", (owner_id,))
