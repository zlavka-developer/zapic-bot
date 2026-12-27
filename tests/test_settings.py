"""Настройки: язык бота и мини-приложения, часовой пояс графика, уведомления на языке получателя."""

from dataclasses import replace
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from aiogram.methods import SetMyCommands
from aiogram.types import BotCommandScopeChat

from bot.places import place_for
from bot.scheduler import send_due_reminders
from bot.salon import SALON
from bot.schedule import MASTER
from bot.utils import start_dt
from tests.conftest import MASTER_ID
from tests.fake import Client
from tests.test_flow import book
from tests.test_web import Api


async def test_language_switch_in_bot(env, client):
    s = env["session"]
    await client.send("/start")
    await client.press("Язык · Мова · Language")
    assert "Настройки" in s.texts_to(42)[-1]
    assert [b.text for b in client.buttons()][:3] == ["✓ Русский", "Українська", "English"]

    s.reset()
    await client.press("English")
    assert "Done: language — English." in s.texts_to(42)[-1]
    assert await env["db"].get_lang(42) == "en"
    # команды и кнопка приложения в этом чате — тоже на английском
    chat_cmds = [m for m in s.calls if isinstance(m, SetMyCommands) and isinstance(m.scope, BotCommandScopeChat)]
    assert chat_cmds and chat_cmds[-1].scope.chat_id == 42
    assert chat_cmds[-1].commands[0].description == "Main menu"

    await client.send("/start")
    assert "Who are you?" in s.texts_to(42)[-1]
    await client.press("I'm a client")
    assert "Hello, Анна!" in s.texts_to(42)[-1]
    await client.press("Book")
    assert "Step 1 of 4 · Services" in s.texts_to(42)[-1]
    await client.press("Manicure + gel polish")
    await client.press("Next")
    assert "Step 2 of 4 · Day" in s.texts_to(42)[-1]


async def test_language_follows_telegram_until_chosen(env):
    s = env["session"]
    ua = Client(env["dp"], env["bot"], s, user_id=77, name="Олена", language_code="uk")
    await ua.send("/start")
    assert "Хто ви?" in s.texts_to(77)[-1]
    assert [b.text for b in ua.buttons()][:2] == ["Я клієнт", "Я майстер"]

    en = Client(env["dp"], env["bot"], s, user_id=78, name="Kate", language_code="en-GB")
    await en.send("/start")
    assert "Who are you?" in s.texts_to(78)[-1]

    other = Client(env["dp"], env["bot"], s, user_id=79, name="Hans", language_code="de")
    await other.send("/start")
    assert "Кто вы?" in s.texts_to(79)[-1]

    # выбор в настройках важнее языка Telegram
    await ua.press("Язык · Мова · Language")
    await ua.press("English")
    await ua.send("/start")
    assert "Who are you?" in s.texts_to(77)[-1]


async def test_notifications_use_recipient_language(env, client, master):
    s = env["session"]
    await master.send("/settings")
    await master.press("English")
    s.reset()

    await book(client)                      # клиент пишет по-русски
    card = s.texts_to(MASTER_ID)[-1]
    assert "New booking #1" in card and "Manicure + gel polish" in card
    assert "Заявка отправлена!" in s.texts_to(42)[-1]

    s.reset()
    await master.press("Confirm", s.last_with_buttons(MASTER_ID))
    assert "Запись подтверждена!" in s.texts_to(42)[-1]          # клиенту — по-русски
    assert "Confirmed" in s.texts_to(MASTER_ID)[-1]               # карточка мастера — по-английски


async def test_reminder_in_client_language_and_schedule_time_zone(env, client):
    db, settings, s = env["db"], env["settings"], env["session"]
    day, start = await book(client)
    await client.send("/settings")
    await client.press("Українська")
    booking = (await db.user_upcoming(42, "2000-01-01", 0))[0]
    await db.set_status(booking.id, "confirmed", from_statuses=("pending",))
    long_ago = "2000-01-01T00:00:00+00:00"
    await db.conn.execute("UPDATE bookings SET created_at=?, confirmed_at=? WHERE id=?", (long_ago, long_ago, booking.id))

    # пояс графика тестера — Владивосток: напоминание считается по нему, а не по TIMEZONE (Москва)
    await db.set_tz(42, "Asia/Vladivostok")
    tz = (await place_for(db, settings, SALON, 42))[0].tz
    assert tz.key == "Asia/Vladivostok"
    visit = start_dt(day, start, tz)
    s.reset()
    assert await send_due_reminders(env["bot"], db, settings, env["dp"]["salon"], now=visit - timedelta(hours=23)) == 1
    assert "Нагадування про запис" in s.texts_to(42)[-1]


async def test_master_changes_time_zone(env, client, master):
    db, settings, s = env["db"], env["settings"], env["session"]
    await master.send("/settings")
    assert "Часовой пояс: Москва · UTC+3" in s.texts_to(MASTER_ID)[-1]
    await master.press("Часовой пояс")
    labels = [b.text for b in master.buttons()]
    assert "✓ Москва · UTC+3" in labels and "Владивосток · UTC+10" in labels

    await master.press("Владивосток · UTC+10")
    assert await db.get_tz(MASTER) == "Asia/Vladivostok"
    assert "Часовой пояс: Владивосток · UTC+10" in s.texts_to(MASTER_ID)[-1]
    # клиенты видят график мастера в его поясе
    assert (await place_for(db, settings, SALON, 42))[0].tz.key == "Asia/Vladivostok"

    # тестер в демо меняет пояс только своей копии графика
    await client.send("/settings")
    await client.press("Часовой пояс")
    await client.press("Лондон")
    assert await db.get_tz(42) == "Europe/London"
    assert await db.get_tz(MASTER) == "Asia/Vladivostok"


async def test_time_zone_only_for_master_outside_demo(env, client, settings):
    prod = replace(settings, demo_mode=False)
    env["dp"]["settings"] = prod
    s = env["session"]
    await client.send("/settings")
    assert "Часовой пояс" not in s.texts_to(42)[-1]
    assert not any("Часовой пояс" in b.text for b in client.buttons())
    await client.press_data("cfg:tzset:Asia/Tokyo")
    assert await env["db"].get_tz(42) is None and await env["db"].get_tz(MASTER) is None


async def test_settings_api(env, web, settings):
    http = await web(replace(settings, demo_mode=False))
    token = settings.bot_token
    client = Api(http, token, 42, language_code="uk")
    boot = await client.get("/bootstrap")
    assert boot["lang"] == "uk"
    assert [x["code"] for x in boot["langs"]] == ["ru", "uk", "en"]
    assert boot["services"][1]["title"] == "Манікюр + гель-лак"
    assert boot["tz_options"] == []                            # клиент пояс не меняет
    assert boot["salon"]["schedule_rows"]

    res = await client.put("/settings", {"lang": "en"})
    assert res["lang"] == "en" and res["tz"]["id"] == "Europe/Moscow"
    boot = await client.get("/bootstrap")
    assert boot["lang"] == "en" and boot["salon"]["address"] == "1 Primernaya St, office 12, Moscow"
    err = await client.put("/settings", {"tz": "Asia/Tokyo"}, status=403)
    assert err["error"] == "Only the specialist can change the time zone"
    err = await client.put("/settings", {"lang": "de"}, status=400)
    assert err["error"] == "No such language"

    master = Api(http, token, MASTER_ID)
    boot = await master.get("/bootstrap")
    assert boot["lang"] == "ru" and any(o["id"] == "Asia/Yekaterinburg" for o in boot["tz_options"])
    res = await master.put("/settings", {"tz": "Asia/Yekaterinburg"})
    assert res["tz"] == {"id": "Asia/Yekaterinburg", "label": "Екатеринбург · UTC+5", "offset": 300}
    await master.put("/settings", {"tz": "Mars/Base"}, status=400)
    # «сегодня» и время теперь — по Екатеринбургу
    boot = await master.get("/bootstrap")
    assert boot["tz"]["id"] == "Asia/Yekaterinburg"
    assert boot["today"] == datetime.now(ZoneInfo("Asia/Yekaterinburg")).date().isoformat()
