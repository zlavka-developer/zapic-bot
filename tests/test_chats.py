"""Переписка клиента и мастера и автоматическое подтверждение записей."""

import sqlite3
from dataclasses import replace
from datetime import timedelta

import pytest
from aiogram.exceptions import TelegramForbiddenError
from aiogram.methods import DeleteMessage, EditMessageText, SendMessage

from bot import chats, fill
from bot.db import Database
from bot.salon import SALON
from bot.scheduler import check_waitlist, send_after_visit
from bot.ui import today
from bot.utils import start_dt, utc_ago_iso
from bot.web import CHATS
from tests.test_accounts import ANNA, CLIENT, VERA, api, book_api, code_of, person, signup  # noqa: F401
from tests.test_extras import enter, offers, tiny_day, wait_for
from tests.test_web import working_day


@pytest.fixture
def settings(settings):
    """С адресом мини-приложения: под уведомлением есть кнопка «Ответить»."""
    return replace(settings, webapp_url="https://app.test/")


async def pair(env, api, near=0.0):
    """Мастер, его клиент с одной записью и переписка между ними."""
    master, boot = await signup(api, ANNA, "Анна")
    booking = await book_api(api, CLIENT, boot, working_day(env["settings"]).isoformat())
    client = await api(CLIENT)
    live = master.http.app[CHATS]
    live.near = near
    return master, client, boot, booking, live


def notes(env, user_id: int) -> list[SendMessage]:
    """Уведомления о сообщениях в чате с ботом."""
    return [c for c in env["session"].sent_to(user_id) if isinstance(c, SendMessage) and "chat=" in str(c.reply_markup)]


async def test_both_sides_write_and_read(env, api):
    master, client, boot, booking, live = await pair(env, api)
    assert (await client.get("/client/chat"))["messages"] == [] and (await master.get("/chats"))["chats"] == []

    sent = await client.post("/client/chat", {"text": "  Здравствуйте!\n\n\n\nМожно на 15 минут позже?  "})
    chat = sent["id"]
    assert sent["message"]["text"] == "Здравствуйте!\n\nМожно на 15 минут позже?"
    rows = await master.get("/chats")
    assert [(c["id"], c["name"], c["unread"], c["mine"]) for c in rows["chats"]] == [(chat, "Лена", 1, False)] and rows["unread"] == 1
    assert (await master.get("/bootstrap"))["unread"] == (await master.get("/unread"))["unread"] == 1
    assert (await client.get("/client/chat"))["read"] == 0

    seen = await master.get(f"/chats/{chat}")
    assert [(m["mine"], m["text"][:12]) for m in seen["messages"]] == [(False, "Здравствуйте")] and seen["name"] == "Лена"
    assert (await master.get("/unread"))["unread"] == 0
    assert (await client.get("/client/chat"))["read"] == seen["messages"][-1]["id"], "клиент видит, что мастер прочитал"

    await master.post(f"/chats/{chat}", {"text": "Да, жду вас"})
    assert (await client.get("/client/unread"))["unread"] == (await client.get("/bootstrap"))["unread_mine"] == 1
    new = await client.get(f"/client/chat?after={seen['messages'][-1]['id']}")
    assert [(m["mine"], m["text"]) for m in new["messages"]] == [(False, "Да, жду вас")] and new["name"] == "Студия Анна"
    assert (await client.get("/client/unread"))["unread"] == 0


async def test_master_starts_from_a_booking(env, api):
    master, client, boot, booking, live = await pair(env, api)
    chat = (await master.post("/chats", {"booking": booking["id"]}))["id"]
    assert (await master.post("/chats", {"booking": booking["id"]}))["id"] == chat
    assert (await master.get("/chats"))["chats"] == [], "пустую переписку в списке не показываем"
    row = (await master.get("/clients"))["clients"][0]
    assert row["chat"] == booking["id"]

    day = working_day(env["settings"], 3).isoformat()
    by_phone = (await master.post("/bookings", {"services": [boot["services"][0]["id"]], "day": day, "start": 720,
                                                "name": "Оля", "phone": "+357 99 111111"}))["booking"]
    assert by_phone["chat"] == 0
    await master.post("/chats", {"booking": by_phone["id"]}, status=400)


async def test_strangers_do_not_see_the_chat(env, api):
    master, client, boot, booking, live = await pair(env, api)
    chat = (await client.post("/client/chat", {"text": "Привет"}))["id"]
    vera, _ = await signup(api, VERA, "Вера")
    for method, path, body in (("GET", f"/chats/{chat}", None), ("POST", f"/chats/{chat}", {"text": "?"}),
                               ("PUT", f"/chats/{chat}", {"block": True}), ("DELETE", f"/chats/{chat}", None),
                               ("POST", "/chats", {"booking": booking["id"]}), ("POST", f"/chat-open/{chat}", {"side": "master"}),
                               ("POST", f"/chat-open/{chat}", {"side": "client"})):
        await vera.call(method, path, body, status=404)
    assert (await vera.get("/chats"))["chats"] == []
    resp = await client.http.get(f"/api/chats/{chat}", headers=client.headers)
    assert resp.status == 403, "кабинет мастера клиенту закрыт"


# ── удалить у себя, заблокировать, без звука ─────────────────────────────


async def test_delete_only_for_me(env, api):
    master, client, boot, booking, live = await pair(env, api)
    chat = (await client.post("/client/chat", {"text": "Первое"}))["id"]
    await master.post(f"/chats/{chat}", {"text": "Второе"})

    await client.delete("/client/chat")
    assert (await client.get("/client/chat"))["messages"] == [] and (await client.get("/client/unread"))["unread"] == 0
    assert [m["text"] for m in (await master.get(f"/chats/{chat}"))["messages"]] == ["Первое", "Второе"]

    await master.post(f"/chats/{chat}", {"text": "Третье"})
    assert [m["text"] for m in (await client.get("/client/chat"))["messages"]] == ["Третье"], "старое не возвращается"

    await master.delete(f"/chats/{chat}")
    assert (await master.get("/chats"))["chats"] == [] and (await master.get(f"/chats/{chat}"))["messages"] == []
    assert [m["text"] for m in (await client.get("/client/chat"))["messages"]] == ["Третье"]
    async with env["db"].conn.execute("SELECT text FROM chat_messages") as cur:
        assert [r[0] for r in await cur.fetchall()] == ["Третье"], "что удалили оба, стёрто совсем"
    await client.delete("/client/chat")
    async with env["db"].conn.execute("SELECT COUNT(*) FROM chat_messages") as cur:
        assert (await cur.fetchone())[0] == 0


@pytest.mark.parametrize("who", ["client", "master"])
async def test_block(env, api, who):
    master, client, boot, booking, live = await pair(env, api)
    chat = (await client.post("/client/chat", {"text": "Привет"}))["id"]
    paths = {"client": (client, "/client/chat"), "master": (master, f"/chats/{chat}")}
    me, my = paths[who]
    them, their = paths[chats.other(who)]
    await me.put(my, {"block": True})
    assert (await me.get(my))["block"] and not (await me.get(my))["refused"]
    assert (await them.get(their))["refused"] and not (await them.get(their))["block"]
    assert (await them.post(their, {"text": "Ау"}, status=409))["code"] == "refused"
    assert (await me.post(my, {"text": "Ау"}, status=409))["code"] == "blocked"
    await them.put(their, {"block": False})
    assert (await me.get(my))["block"], "снять чужую блокировку нельзя"
    await me.delete(my)
    assert (await me.get(my))["block"], "удалили переписку, а блокировка осталась"
    await me.put(my, {"block": False})
    await them.post(their, {"text": "Спасибо"})


async def test_client_blocks_before_the_first_message(env, api):
    master, client, boot, booking, live = await pair(env, api)
    await client.put("/client/chat", {"block": True})
    chat = (await master.post("/chats", {"booking": booking["id"]}))["id"]
    await master.post(f"/chats/{chat}", {"text": "Привет"}, status=409)
    await client.put("/client/chat", {}, status=400)


# ── уведомления ──────────────────────────────────────────────────────────


async def test_notice_is_one_and_disappears_when_read(env, api):
    master, client, boot, booking, live = await pair(env, api)
    env["session"].reset()
    chat = (await client.post("/client/chat", {"text": "Раз <b>"}))["id"]
    await live.settle()
    assert len(notes(env, ANNA)) == 1 and "Лена" in notes(env, ANNA)[0].text and "Раз &lt;b&gt;" in notes(env, ANNA)[0].text
    assert notes(env, CLIENT) == [], "самому себе не пишем"
    assert notes(env, ANNA)[0].reply_markup.inline_keyboard[0][0].web_app.url == f"https://app.test/?role=master&chat={chat}"

    await client.post("/client/chat", {"text": "Два"})
    await live.settle()
    edits = [c for c in env["session"].calls if isinstance(c, EditMessageText) and c.chat_id == ANNA]
    assert len(notes(env, ANNA)) == 1 and "Раз" in edits[-1].text and "Два" in edits[-1].text, "сразу следом — без нового звука"

    live._told.clear()   # прошло время: новое уведомление вместо прежнего
    await client.post("/client/chat", {"text": "Три"})
    await live.settle()
    gone = lambda: [c.message_id for c in env["session"].calls if isinstance(c, DeleteMessage) and c.chat_id == ANNA]  # noqa: E731
    assert len(notes(env, ANNA)) == 2 and len(gone()) == 1

    await master.get(f"/chats/{chat}")
    await live.settle()
    assert len(gone()) == 2 and (await env["db"].chat(chat)).master_note is None


async def test_no_notice_when_chat_is_open_muted_or_bot_is_blocked(env, api):
    master, client, boot, booking, live = await pair(env, api, near=0.05)
    env["session"].reset()
    chat = (await client.post("/client/chat", {"text": "Раз"}))["id"]
    await master.get(f"/chats/{chat}")
    await live.settle()
    env["session"].reset()

    await client.post("/client/chat", {"text": "Два"})      # переписка открыта и успели прочитать
    await master.get(f"/chats/{chat}")
    await live.settle()
    assert notes(env, ANNA) == []

    await client.post("/client/chat", {"text": "Три"})      # закрыли, не прочитав, — уведомление всё-таки придёт
    await live.settle()
    assert len(notes(env, ANNA)) == 1

    await master.put(f"/chats/{chat}", {"muted": True})
    env["session"].reset()
    await client.post("/client/chat", {"text": "Четыре"})
    await live.settle()
    assert notes(env, ANNA) == [] and (await master.get("/unread"))["unread"] == 1

    env["session"].fail = lambda m: TelegramForbiddenError(method=m, message="bot was blocked") if isinstance(m, SendMessage) else None
    await master.post(f"/chats/{chat}", {"text": "Ответ"})
    await live.settle()
    env["session"].fail = None
    assert (await client.get("/client/unread"))["unread"] == 1


async def test_notice_opens_the_right_master(env, api):
    master, client, boot, booking, live = await pair(env, api)
    vera, vera_boot = await signup(api, VERA, "Вера")
    chat = (await master.post("/chats", {"booking": booking["id"]}))["id"]
    await master.post(f"/chats/{chat}", {"text": "Жду вас"})
    await client.put("/place", {"to": code_of(vera_boot)})
    assert (await client.get("/client/chat"))["name"] == "Студия Вера"
    await client.post(f"/chat-open/{chat}", {"side": "client"})
    now = await client.get("/client/chat")
    assert now["name"] == "Студия Анна" and [m["text"] for m in now["messages"]] == ["Жду вас"]


async def test_limits(env, api, monkeypatch):
    master, client, boot, booking, live = await pair(env, api)
    for bad in ({}, {"text": "  \n "}, {"text": 5}, {"text": "а" * (chats.MAX_TEXT + 1)}):
        await client.post("/client/chat", bad, status=400)
    monkeypatch.setattr(chats, "PER_MINUTE", 3)
    for i in range(3):
        chat = (await client.post("/client/chat", {"text": str(i)}))["id"]
    assert (await client.post("/client/chat", {"text": "ещё"}, status=429))["code"] == "often"
    await env["db"].conn.execute("UPDATE chat_messages SET created_at=?", (utc_ago_iso(timedelta(minutes=2)),))
    await client.post("/client/chat", {"text": "ещё"})

    monkeypatch.setattr(chats, "PAGE", 3)
    last = await master.get(f"/chats/{chat}")
    assert [m["text"] for m in last["messages"]] == ["1", "2", "ещё"] and last["more"]
    older = await master.get(f"/chats/{chat}?before={last['messages'][0]['id']}")
    assert [m["text"] for m in older["messages"]] == ["0"] and not older["more"]


# ── автоматическое подтверждение ─────────────────────────────────────────


async def test_bookings_confirm_themselves(env, api):
    master, boot = await signup(api, ANNA, "Анна")
    assert boot["salon"]["auto"] is False
    await master.put("/settings", {"auto": "yes"}, status=400)
    await master.put("/settings", {"auto": True})
    day = working_day(env["settings"]).isoformat()
    env["session"].reset()
    booking = await book_api(api, CLIENT, boot, day)
    assert booking["status"] == "confirmed" and (await (await api(CLIENT)).get("/bootstrap"))["salon"]["auto"]
    assert "Запись подтверждена" in env["session"].texts_to(CLIENT)[-1]
    card = env["session"].sent_to(ANNA)[-1]
    assert "Новая запись" in card.text and "Подтверждена" in card.text and card.reply_markup is None
    assert (await master.get("/pending"))["bookings"] == []

    # предоплату может проверить только мастер — такая запись ждёт его
    await master.put("/account/prepay", {"active": True, "who": "all", "amount": 10, "details": "+357 99 123456"})
    asked = await book_api(api, CLIENT + 1, boot, day, start=840)
    assert asked["status"] == "pending"
    await master.put("/account/prepay", {"active": False, "who": "all", "amount": 10, "details": "+357 99 123456"})

    await master.put("/settings", {"auto": False})
    assert (await book_api(api, CLIENT + 2, boot, day, start=960))["status"] == "pending"
    await (await api(CLIENT)).put("/settings", {"auto": True}, status=403)


async def test_old_database_gets_the_new_columns(tmp_path):
    path = tmp_path / "old.db"
    db = Database(str(path))
    await db.connect()
    await db.conn.execute("DROP TABLE chat_messages")
    await db.conn.execute("DROP TABLE chats")
    await db.conn.execute("ALTER TABLE masters DROP COLUMN auto")
    await db.close()
    db = Database(str(path))
    await db.connect()
    chat = await db.open_chat(1, 2, "Лена")
    await db.add_chat_message(chat.id, "client", "Привет")
    await db.close()
    con = sqlite3.connect(path)
    assert "auto" in {r[1] for r in con.execute("PRAGMA table_info(masters)")}
    assert con.execute("SELECT COUNT(*) FROM chat_messages").fetchone()[0] == 1


# ── заблокированный клиент не может и записаться ─────────────────────────


async def block(master, booking, on=True) -> int:
    """Мастер открывает чат из карточки клиента и блокирует его (или снимает блокировку)."""
    chat = (await master.post("/chats", {"booking": booking["id"]}))["id"]
    await master.put(f"/chats/{chat}", {"block": on})
    return chat


async def test_blocked_client_cannot_book(env, api):
    master, client, boot, booking, live = await pair(env, api)
    service, day = boot["services"][0]["id"], working_day(env["settings"], 3).isoformat()
    order = {"services": [service], "day": day, "start": 720, "name": "Лена", "phone": "+357 99 000000"}
    await block(master, booking)

    salon = (await client.get("/bootstrap"))["salon"]
    assert not salon["open"] and salon["refused"]
    error = await client.post("/client/bookings", order, status=409)
    assert error["code"] == "closed" and "не принимает ваши записи" in error["error"]
    assert [b["id"] for b in (await client.get("/client/bookings"))["upcoming"]] == [booking["id"]], "прежняя запись осталась"

    # в чате с ботом — то же самое: ни по ссылке мастера, ни из меню
    chat = person(env, CLIENT)
    await chat.send(f"/start {code_of(boot)}")
    assert "не принимает ваши записи" in env["session"].texts_to(CLIENT)[-1]
    assert not [b for b in chat.buttons() if b.text == "Записаться"]

    # остальные клиенты и сам мастер блокировки не замечают
    other = await book_api(api, CLIENT + 1, boot, day)
    assert other["id"] and (await master.get("/bootstrap"))["salon"]["open"]
    by_hand = await master.post("/bookings", {**order, "start": 840})
    assert by_hand["booking"]["name"] == "Лена", "мастер может записать кого угодно сам"

    # у другого мастера этот человек записывается как обычно
    _, vera = await signup(api, VERA, "Вера")
    assert (await book_api(api, CLIENT, vera, day))["id"]

    await block(master, booking, on=False)
    await client.put("/place", {"to": code_of(boot)})
    assert (await client.get("/bootstrap"))["salon"] | {"open": True, "refused": False} == (await client.get("/bootstrap"))["salon"]
    assert (await client.post("/client/bookings", {**order, "start": 960}))["booking"]


async def test_blocked_client_is_not_invited(env, api, monkeypatch):
    """Лист ожидания, «Заполнить окошки» и «Пора снова» не зовут заблокированного; старая кнопка не записывает."""
    monkeypatch.setattr(fill, "AWAKE", range(24))
    master, boot, day, booking = await tiny_day(env, api)
    db = env["db"]
    for n in (1, 2, 3):
        await wait_for(api, CLIENT + n, boot, day)
    await db.conn.execute("UPDATE master_services SET repeat_days=30")
    for n in (1, 2, 3):   # были у мастера 32 дня назад: из этих записей он и открывает чат
        await db.conn.execute(
            """INSERT INTO bookings(user_id, client_name, phone, service_id, service_title, price, duration, day,
                 start_min, end_min, status, created_at, salon_id)
               SELECT ?, ?, phone, service_id, service_title, price, duration, ?, start_min, end_min, 'confirmed', created_at, salon_id
               FROM bookings WHERE id=?""",
            (CLIENT + n, f"Оля {n}", (today(env["settings"]) - timedelta(days=32)).isoformat(), booking["id"]))
    old = {b.user_id: b for b in await db.telegram_visits(boot["place"], "2000-01-01") if b.day < day}
    blocked = await block(master, {"id": old[CLIENT + 1].id})
    assert {d["day"]: d for d in (await master.get("/days"))["days"]}[day]["waiting"] == ["Оля", "Оля"]

    # отменил тот, кого заблокировали: место всё равно сразу предлагаем остальным
    await block(master, booking)
    await (await enter(api, CLIENT, boot)).post(f"/client/bookings/{booking['id']}/cancel")
    assert [len(offers(env, CLIENT + n)) for n in (1, 2, 3)] == [0, 1, 1]
    assert await check_waitlist(env["bot"], db, env["settings"], SALON) == 0

    # окошко предложили, а потом заблокировали: кнопка уже не записывает
    await block(master, {"id": old[CLIENT + 3].id})
    late = person(env, CLIENT + 3)
    await late.press("10:00")
    assert not [b for b in await db.telegram_visits(boot["place"], day) if b.user_id == CLIENT + 3]

    # зовём только того, кто не заблокирован
    found = await master.get(f"/account/fill?day={day}")
    assert [c["name"] for c in found["clients"]] == ["Оля 2"] and found["others"] == 0
    noon = start_dt(today(env["settings"]).isoformat(), 720, env["settings"].tz)
    await db.conn.execute("UPDATE bookings SET review_asked=1")
    await send_after_visit(env["bot"], db, env["settings"], SALON, noon)
    assert [sum("Пора снова" in t for t in env["session"].texts_to(CLIENT + n)) for n in (1, 2, 3)] == [0, 1, 0]

    # разблокировали — человек снова в очереди и получает сообщение
    await master.put(f"/chats/{blocked}", {"block": False})
    assert await check_waitlist(env["bot"], db, env["settings"], SALON) == 1 and len(offers(env, CLIENT + 1)) == 1
