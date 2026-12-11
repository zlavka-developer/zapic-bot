"""Второе напоминание за 2 часа, отзыв после визита и «Пора снова к мастеру»."""

from datetime import datetime, timedelta, timezone

import aiosqlite

from bot.db import Database
from bot.scheduler import send_after_visit, send_due_reminders
from bot.utils import start_dt
from tests.conftest import MASTER_ID
from tests.test_flow import book


async def confirmed_booking(env, client, master, service="Маникюр + гель-лак", confirmed_before=timedelta(days=3)):
    """Клиент записался, мастер подтвердил. confirmed_before — за сколько до визита «подтвердили»."""
    db, s, settings = env["db"], env["session"], env["settings"]
    day, start = await book(client, service=service)
    booking = (await db.user_upcoming(42, "2000-01-01", 0))[-1]
    await master.press("Подтвердить", s.last_with_buttons(MASTER_ID))
    visit = start_dt(day, start, settings.tz)
    confirmed = (visit - confirmed_before).astimezone(timezone.utc).isoformat(timespec="seconds")
    await db.conn.execute("UPDATE bookings SET created_at=?, confirmed_at=? WHERE id=?",
                          (confirmed, confirmed, booking.id))
    return await db.get_booking(booking.id), visit


def awake(dt: datetime) -> datetime:
    """Ближайшее время, когда бот пишет «после визита» (10:00–21:00)."""
    if dt.hour >= 21:
        dt = (dt + timedelta(days=1)).replace(hour=10, minute=0)
    elif dt.hour < 10:
        dt = dt.replace(hour=10, minute=0)
    return dt


def said(s, uid: int, text: str, last: int = 3) -> bool:
    """Был ли такой текст среди последних сообщений (в демо следом приходит копия уведомления мастеру)."""
    return any(text in t for t in s.texts_to(uid)[-last:])


def run(env, fn, now):
    return fn(env["bot"], env["db"], env["settings"], env["dp"]["salon"], now=now)


# ── напоминание за 2 часа ────────────────────────────────────────────────


async def test_second_reminder_two_hours_before(env, client, master):
    s, db = env["session"], env["db"]
    b, visit = await confirmed_booking(env, client, master)
    assert await run(env, send_due_reminders, visit - timedelta(hours=23)) == 1
    assert "Напоминание о записи" in s.texts_to(42)[-1]
    assert await run(env, send_due_reminders, visit - timedelta(hours=3)) == 0

    s.reset()
    assert await run(env, send_due_reminders, visit - timedelta(minutes=119)) == 1
    text = s.texts_to(42)[-1]
    assert "Скоро ваш визит" in text and "ул. Примерная" in text
    assert [x.text for x in client.buttons()] == ["Как нас найти", "Отменить"]
    assert await run(env, send_due_reminders, visit - timedelta(minutes=60)) == 0
    assert (await db.get_booking(b.id)).reminded_soon == 1

    await client.press("Отменить")
    assert "Отменить запись?" in s.texts_to(42)[-1]


async def test_only_second_reminder_when_first_was_missed(env, client, master):
    s, db = env["session"], env["db"]
    b, visit = await confirmed_booking(env, client, master)
    s.reset()
    # бот был выключен сутки: первое напоминание уже не к месту, приходит только второе
    assert await run(env, send_due_reminders, visit - timedelta(minutes=90)) == 1
    assert "Скоро ваш визит" in s.texts_to(42)[-1]
    assert not any("Напоминание о записи" in t for t in s.texts_to(42))
    fresh = await db.get_booking(b.id)
    assert fresh.reminded == 1 and fresh.reminded_soon == 1


async def test_no_second_reminder_right_after_confirmation(env, client, master):
    db = env["db"]
    b, visit = await confirmed_booking(env, client, master, confirmed_before=timedelta(minutes=150))
    assert await run(env, send_due_reminders, visit - timedelta(minutes=110)) == 0
    assert (await db.get_booking(b.id)).reminded_soon == 1


async def test_second_reminder_can_be_turned_off(env, client, master, settings):
    from dataclasses import replace
    env["settings"] = replace(settings, remind_soon_minutes=0)
    b, visit = await confirmed_booking(env, client, master)
    assert await run(env, send_due_reminders, visit - timedelta(hours=23)) == 1
    assert await run(env, send_due_reminders, visit - timedelta(minutes=100)) == 0
    assert (await env["db"].get_booking(b.id)).reminded_soon == 1


# ── отзыв ────────────────────────────────────────────────────────────────


async def test_review_after_visit(env, client, master):
    s, db = env["session"], env["db"]
    b, _visit = await confirmed_booking(env, client, master)
    end = start_dt(b.day, b.end_min, env["settings"].tz)
    assert await run(env, send_after_visit, end + timedelta(minutes=30)) == 0   # рано

    s.reset()
    now = awake(end + timedelta(hours=2))
    assert await run(env, send_after_visit, now) == 1
    assert "Как прошёл визит?" in s.texts_to(42)[-1]
    assert [x.text for x in client.buttons()] == ["1", "2", "3", "4", "5"]
    assert await run(env, send_after_visit, now + timedelta(minutes=5)) == 0    # второй раз не спрашиваем

    await client.press("5")
    assert said(s, 42, "Спасибо за оценку!")
    assert any("Новая оценка: ★★★★★" in t for t in s.texts_to(MASTER_ID))
    await client.send("Очень аккуратно и быстро, спасибо!")
    assert said(s, 42, "Спасибо за отзыв!")
    assert "Записаться снова" in [x.text for x in client.buttons()]
    assert any("Очень аккуратно и быстро" in t and "Новый отзыв · Анна" in t for t in s.texts_to(MASTER_ID))
    review = await db.get_review(b.id)
    assert review.rating == 5 and review.text == "Очень аккуратно и быстро, спасибо!" and review.is_public

    # клиенты видят отзыв в разделе «Отзывы»
    await client.press("Главное меню")
    await client.press("Отзывы")
    assert "Очень аккуратно и быстро" in s.texts_to(42)[-1]


async def test_low_rating_is_private(env, client, master):
    s, db = env["session"], env["db"]
    b, _visit = await confirmed_booking(env, client, master)
    await run(env, send_after_visit, awake(start_dt(b.day, b.end_min, env["settings"].tz) + timedelta(hours=2)))
    await client.press("2")
    assert said(s, 42, "увидит только мастер")
    assert any("Клиент недоволен" in t for t in s.texts_to(MASTER_ID))
    await client.send("Пришлось ждать 20 минут")
    assert not (await db.get_review(b.id)).is_public

    await client.press("Главное меню")
    await client.press("Отзывы")
    assert "Пришлось ждать" not in s.texts_to(42)[-1]
    await master.send("/master")
    await master.press("Отзывы")
    page = s.texts_to(MASTER_ID)[-1]
    assert "Пришлось ждать" in page and "видите только вы" in page


async def test_skip_review_text(env, client, master):
    s, db = env["session"], env["db"]
    b, _visit = await confirmed_booking(env, client, master)
    await run(env, send_after_visit, awake(start_dt(b.day, b.end_min, env["settings"].tz) + timedelta(hours=2)))
    await client.press("4")
    await client.press("Пропустить")
    assert "Спасибо за отзыв!" in s.texts_to(42)[-1]
    review = await db.get_review(b.id)
    assert review.rating == 4 and review.text is None
    await client.send("просто сообщение")                     # отзыв уже закрыт — это обычное сообщение
    assert "понимаю кнопки" in s.texts_to(42)[-1]


async def test_no_messages_at_night(env, client, master):
    s = env["session"]
    b, _visit = await confirmed_booking(env, client, master)
    end = start_dt(b.day, b.end_min, env["settings"].tz)
    next_day = (end + timedelta(days=1)).replace(minute=0, second=0)
    s.reset()
    assert await run(env, send_after_visit, next_day.replace(hour=22)) == 0
    assert await run(env, send_after_visit, next_day.replace(hour=7)) == 0
    assert await run(env, send_after_visit, next_day.replace(hour=10)) == 1
    assert "Как прошёл визит?" in s.texts_to(42)[-1]


# ── «Пора снова к мастеру» ───────────────────────────────────────────────


async def test_return_reminder(env, client, master):
    s, db = env["session"], env["db"]
    b, _visit = await confirmed_booking(env, client, master)     # маникюр + гель-лак: через 21 день
    end = start_dt(b.day, b.end_min, env["settings"].tz)
    await db.mark(b.id, "review_asked")
    assert await run(env, send_after_visit, end + timedelta(days=20)) == 0

    s.reset()
    now = awake(end + timedelta(days=21))
    assert await run(env, send_after_visit, now) == 1
    text = s.texts_to(42)[-1]
    assert "Пора снова к мастеру?" in text and "3 недели" in text
    assert await run(env, send_after_visit, now + timedelta(hours=1)) == 0

    await client.press("Записаться снова")                     # сразу к выбору дня с теми же услугами
    assert "Шаг 2 из 4" in s.texts_to(42)[-1] and "Маникюр + гель-лак" in s.texts_to(42)[-1]


async def test_no_return_reminder_when_already_booked(env, client, master):
    db = env["db"]
    b, _visit = await confirmed_booking(env, client, master)
    await book(client)                                           # записалась ещё раз — звать не нужно
    end = start_dt(b.day, b.end_min, env["settings"].tz)
    await db.mark(b.id, "review_asked")
    assert await run(env, send_after_visit, awake(end + timedelta(days=21))) == 0
    assert (await db.get_booking(b.id)).return_asked == 1


async def test_return_reminder_opt_out(env, client, master):
    s, db = env["session"], env["db"]
    b, _visit = await confirmed_booking(env, client, master)
    end = start_dt(b.day, b.end_min, env["settings"].tz)
    await db.mark(b.id, "review_asked")
    await run(env, send_after_visit, awake(end + timedelta(days=21)))
    await client.press("Не напоминать")
    assert "больше не буду напоминать" in s.texts_to(42)[-1]
    assert await db.no_return(42)

    # следующий визит — уже без «пора снова»
    await db.conn.execute("UPDATE bookings SET return_asked=0 WHERE id=?", (b.id,))
    assert await run(env, send_after_visit, awake(end + timedelta(days=22))) == 0


async def test_demo_after_visit_button(env, client):
    s = env["session"]
    await book(client)
    await client.press("Подтвердить", s.last_with_buttons(42))  # в демо клиент сам подтверждает свою заявку
    await client.send("/master")
    await client.press("Тест: после визита")
    texts = s.texts_to(42)
    assert "Как прошёл визит?" in texts[-2] and "Демо:" in texts[-2]
    assert "Пора снова к мастеру?" in texts[-1]
    await client.press("5", s.chats[42][max(k for k, m in s.chats[42].items() if m.text and "Как прошёл" in m.text)])
    assert said(s, 42, "Спасибо за оценку!")


async def test_reviews_page_in_demo_has_samples(env, client):
    s = env["session"]
    from tests.test_flow import start_as_client
    await start_as_client(client)
    await client.press("Отзывы")
    page = s.texts_to(42)[-1]
    assert "Отзывы" in page and "3 оценки" in page and "Мария" in page


async def test_reviews_page_empty_in_production(env, client, settings):
    from dataclasses import replace
    env["dp"]["settings"] = replace(settings, demo_mode=False)
    s = env["session"]
    await client.send("/start")
    await client.press("Отзывы")
    assert "Отзывов пока нет" in s.texts_to(42)[-1]


# ── обновление базы ──────────────────────────────────────────────────────


async def test_migration_adds_columns(tmp_path):
    path = tmp_path / "old.db"
    async with aiosqlite.connect(path) as conn:
        await conn.executescript("""
            CREATE TABLE users (user_id INTEGER PRIMARY KEY, username TEXT, full_name TEXT, name TEXT, phone TEXT,
                                created_at TEXT NOT NULL);
            CREATE TABLE bookings (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, username TEXT,
                client_name TEXT NOT NULL, phone TEXT NOT NULL, service_id TEXT NOT NULL, service_title TEXT NOT NULL,
                price INTEGER NOT NULL, duration INTEGER NOT NULL, day TEXT NOT NULL, start_min INTEGER NOT NULL,
                end_min INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'pending', cancelled_by TEXT,
                client_answer TEXT, reminded INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL,
                confirmed_at TEXT, updated_at TEXT);
            INSERT INTO bookings(user_id, client_name, phone, service_id, service_title, price, duration, day,
                                 start_min, end_min, status, created_at)
            VALUES (5, 'Old', '+7', 'mani', 'Маникюр', 1, 60, '2020-01-01', 600, 660, 'confirmed', '2020-01-01'),
                   (5, 'New', '+7', 'mani', 'Маникюр', 1, 60, '2999-01-01', 600, 660, 'confirmed', '2020-01-01');
        """)
        await conn.commit()
    db = Database(str(path))
    await db.connect()
    try:
        old, new = await db.get_booking(1), await db.get_booking(2)
        assert (old.reminded_soon, old.review_asked, old.return_asked) == (1, 1, 1)   # старое не тревожим
        assert (new.reminded_soon, new.review_asked, new.return_asked) == (0, 0, 0)
        assert await db.no_return(5) is False
        assert await db.review_stats() == (0, 0.0)
    finally:
        await db.close()
