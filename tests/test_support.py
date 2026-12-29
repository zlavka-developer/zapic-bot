"""Поддержка: вопрос → тема в группе → «Ответить» → человек; условия и удаление данных по просьбе."""

import re
from dataclasses import replace
from datetime import timedelta

import pytest
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.methods import CopyMessage, DeleteMessage, EditMessageReplyMarkup, GetChatMember, SendMessage
from aiogram.types import ForceReply

from bot import legal, support
from bot.i18n import LANGS, use_lang
from bot.ui import today
from tests.conftest import MASTER_ID
from tests.test_accounts import ANNA, CLIENT, VERA, api, book_api, code_of, person, signup  # noqa: F401
from tests.test_web import working_day

GROUP, TOPIC = -100500, 77
ADMIN, STRANGER = 701, 702


@pytest.fixture
def settings(settings):
    return replace(settings, webapp_url="https://app.test/", support_chat=GROUP, support_topic=TOPIC)


@pytest.fixture
def admin(env):
    env["session"].group_owners.add(ADMIN)
    return person(env, ADMIN, "Зоя")


def cards(env, chat=GROUP):
    return [c for c in env["session"].sent_to(chat) if isinstance(c, SendMessage)]


def last(env, chat=GROUP):
    return list(env["session"].chats[chat].values())[-1]


def forbid(chat_id):
    return lambda m: TelegramForbiddenError(method=m, message="Forbidden") if getattr(m, "chat_id", None) == chat_id else None


async def test_question_and_answer(env, admin, client):
    s = env["session"]
    await client.send("/support")
    assert "следующим сообщением" in s.texts_to(42)[-1]
    await client.send("Не могу <записаться>")
    card = cards(env)[-1]
    assert card.message_thread_id == TOPIC and "Вопрос №1</b>" in card.text and "@anna" in card.text and "<code>42</code>" in card.text
    assert "<blockquote>Не могу &lt;записаться&gt;</blockquote>" in card.text and "Вопрос №1 отправлен" in s.texts_to(42)[-1]
    question = last(env)

    await admin.press("Ответить", question)
    ask = cards(env)[-1]
    assert "Зоя" in ask.text and "№1" in ask.text and isinstance(ask.reply_markup, ForceReply) and ask.message_thread_id == TOPIC
    prompt = last(env)
    await admin.send("Обновите приложение <3", chat=GROUP, thread=TOPIC)
    answer = s.texts_to(42)[-1]
    assert "Ответ поддержки" in answer and "Обновите приложение &lt;3" in answer
    assert "Ответ на вопрос №1 отправлен" in cards(env)[-1].text
    assert any(isinstance(c, DeleteMessage) and c.message_id == prompt.message_id for c in s.calls)
    edit = next(c for c in s.calls if isinstance(c, EditMessageReplyMarkup))
    assert edit.message_id == question.message_id and "Отвечено" in edit.reply_markup.inline_keyboard[0][0].text

    s.reset()   # одно нажатие — один ответ: дальше в теме можно просто разговаривать
    await admin.send("а это уже не ответ", chat=GROUP, thread=TOPIC)
    assert s.calls == []


async def test_follow_up_goes_to_the_same_question(env, admin, client):
    s = env["session"]
    await client.send("/support Первый вопрос")
    await client.send("и ещё вот что", reply_to=last(env, 42))
    assert "Вопрос №1 — дополнение" in cards(env)[-1].text
    await admin.press("Ответить", last(env))
    await admin.send("Готово", chat=GROUP, thread=TOPIC)
    await client.send("Спасибо, а как поменять имя?", reply_to=last(env, 42))   # ответ на ответ поддержки
    assert "Вопрос №2</b>" in cards(env)[-1].text and "поменять имя" in cards(env)[-1].text
    s.reset()
    await client.send("просто текст")
    assert not cards(env), "обычные сообщения боту в поддержку не уходят"


async def test_answer_only_in_time_and_place(env, admin, client, monkeypatch):
    s = env["session"]
    await client.send("/support Вопрос")
    question = last(env)
    await admin.press("Ответить", question)
    prompt = last(env)
    s.reset()
    await admin.send("разговор в другой теме", chat=GROUP, thread=5)
    await admin.send("/start", chat=GROUP, thread=TOPIC)
    assert s.calls == []
    now = support.time.time()
    monkeypatch.setattr(support.time, "time", lambda: now + support.ANSWER_WITHIN + 1)
    await admin.send("прошло полчаса", chat=GROUP, thread=TOPIC)
    assert s.calls == []
    await admin.send("а ответ на просьбу бота годится всегда", chat=GROUP, thread=TOPIC, reply_to=prompt)
    assert "годится всегда" in s.texts_to(42)[-1]


async def test_cancel(env, admin, client):
    s = env["session"]
    await client.send("/support")
    await client.send("/cancel")
    await client.send("передумал")
    assert not cards(env) and any("ничего не отправляю" in t for t in s.texts_to(42))
    await client.send("/support Вопрос")
    await admin.press("Ответить", last(env))
    await admin.send("/cancel", chat=GROUP, thread=TOPIC)
    s.reset()
    await admin.send("это уже не ответ", chat=GROUP, thread=TOPIC)
    assert s.calls == []


async def test_photos_both_ways(env, admin, client):
    s = env["session"]
    await client.send("/support")
    await client.send("вот экран", photo=True)
    copy = next(c for c in s.calls if isinstance(c, CopyMessage))
    assert copy.chat_id == GROUP and copy.message_thread_id == TOPIC and "вот экран" in cards(env)[-1].text
    await admin.press("Ответить", last(env))
    s.reset()
    await admin.send("смотрите", chat=GROUP, thread=TOPIC, photo=True, album="a1")
    await admin.send(chat=GROUP, thread=TOPIC, photo=True, album="a1")
    assert len([c for c in s.calls if isinstance(c, CopyMessage) and c.chat_id == 42]) == 2
    assert len([t for t in s.texts_to(42) if "Ответ поддержки" in t]) == 1, "заголовок у альбома один"
    s.reset()
    await admin.send("дальше просто разговор", chat=GROUP, thread=TOPIC)
    assert s.calls == []


async def test_strangers_in_the_group_cannot_answer(env, admin, client):
    s = env["session"]
    await client.send("/support Вопрос")
    question = last(env)
    stranger = person(env, STRANGER, "Гость")
    await stranger.press("Ответить", question)
    assert len(cards(env)) == 1
    await admin.press("Ответить", question)
    prompt = last(env)
    s.reset()
    await stranger.send("отвечу за них", chat=GROUP, thread=TOPIC, reply_to=prompt)
    assert not s.sent_to(42) and all(isinstance(c, GetChatMember) for c in s.calls)


async def test_bot_is_silent_in_groups(env):
    """В группе бот не отвечает на команды и разговоры и ничего не запоминает об участниках."""
    s, guest = env["session"], person(env, STRANGER, "Гость")
    for text in ("/start", "/masters", "/support помогите", "привет"):
        await guest.send(text, chat=GROUP, thread=TOPIC)
        await guest.send(text, chat=-7)
    assert s.calls == [] and await env["db"].get_user(STRANGER) is None
    assert await env["db"].get_langs(STRANGER) == (None, None)


async def test_no_group_no_problem(env, client):
    """Бота нет в группе — вопрос получает владелец в личку и отвечает оттуда."""
    s = env["session"]
    s.fail = lambda m: TelegramBadRequest(method=m, message="chat not found") if getattr(m, "chat_id", None) == GROUP else None
    await client.send("/support Вопрос")
    owner = person(env, MASTER_ID, "Хозяйка")
    assert "Вопрос №1" in s.texts_to(MASTER_ID)[-1]
    await owner.press("Ответить")
    await owner.send("Ответ из лички")
    assert "Ответ из лички" in s.texts_to(42)[-1]

    s.fail = lambda m: TelegramForbiddenError(method=m, message="no") if getattr(m, "chat_id", None) in (GROUP, MASTER_ID) else None
    await client.send("/support Ещё вопрос")
    assert "не получилось" in s.texts_to(42)[-1]
    assert len(await env["db"].support_messages(42)) == 2, "недошедший вопрос не остаётся в переписке"


async def test_app_chat(env, api, admin):
    s, db = env["session"], env["db"]
    master, _boot = await signup(api, ANNA, "Анна")
    assert (await master.get("/support"))["messages"] == []
    sent = await master.post("/support", {"text": "  Как продлить?  "})
    assert sent["message"]["mine"] and sent["message"]["text"] == "Как продлить?"
    assert "Мастер: Студия Анна (№1)" in cards(env)[-1].text
    await master.post("/support", {"text": " "}, status=400)
    assert (await master.get("/support"))["read"] == 0

    s.fail = forbid(ANNA)   # мастер не запускал бота: ответ всё равно виден в приложении
    await admin.press("Ответить", last(env))
    await admin.send("Нажмите «Продлить»", chat=GROUP, thread=TOPIC)
    assert "увидит в приложении" in cards(env)[-1].text
    s.fail = None
    assert (await master.get("/bootstrap"))["support"] == 1
    seen = await master.get("/support")
    assert [(m["mine"], m["text"]) for m in seen["messages"]] == [(True, "Как продлить?"), (False, "Нажмите «Продлить»")]
    assert seen["read"] == sent["message"]["id"] and (await master.get("/bootstrap"))["support"] == 0
    assert (await master.get(f"/support?after={seen['messages'][0]['id']}"))["messages"] == seen["messages"][1:]

    other = await api(VERA)
    assert (await other.get("/support"))["messages"] == [], "чужую переписку не видно"
    for _n in range(support.PER_WINDOW):
        await other.post("/support", {"text": "ещё"})
    await other.post("/support", {"text": "ещё"}, status=429)
    assert await db.support_sent_since(VERA, "2000") == support.PER_WINDOW


async def test_terms(env, api, web, client):
    s, http = env["session"], await web()
    for lang in LANGS:
        page = await (await http.get(f"/terms?lang={lang}")).text()
        assert f'<html lang="{lang}">' in page and page.count("<h2>") == 2 and "{" not in page.split("<body>")[1]
        assert page.count('class="on"') == 1 and f'data-lang="{lang}" class="on"' in page and "<h3>1. " in page and "/static/icon.png" in page
        assert "railway" not in page.lower(), "хостинг в условиях не называем"
        assert "Telegram.WebApp" in page and 'href="https://t.me/ZabookBot?text=/support"' in page
    shapes = [[(len(points), [type(v) for _h, v in points]) for _t, points in legal.PAGES[lang]] for lang in LANGS]
    assert shapes[0] == shapes[1] == shapes[2], "на всех языках одни и те же разделы"
    assert (await http.get("/terms?lang=<script>")).status == 200
    assert "Что мы храним" in (await (await api(CLIENT)).get("/terms"))["html"]
    assert "What we store" in (await (await api(CLIENT)).get("/terms?lang=en"))["html"], "другой язык только у страницы"
    assert (await http.get("/static/legal.css")).status == (await http.get("/static/icon.png")).status == 200
    with use_lang("en"):
        assert "What we store" in legal.body(env["settings"]) and str(legal.UPDATED.year) in legal.body(env["settings"])
    await client.send("/privacy")
    button = last(env, 42).reply_markup.inline_keyboard[0][0]
    assert button.web_app.url == "https://app.test/terms?lang=ru" and "Условия" in s.texts_to(42)[-1]


async def _all_text(db) -> str:
    async with db.conn.execute("SELECT name FROM sqlite_master WHERE type='table'") as cur:
        tables = [r[0] for r in await cur.fetchall()]
    dump = ""
    for table in tables:
        async with db.conn.execute(f"SELECT * FROM {table}") as cur:
            dump += "".join(f"{table}: {tuple(r)}\n" for r in await cur.fetchall())
    return dump


async def test_forget_client(env, api, admin):
    s, db, day = env["session"], env["db"], working_day(env["settings"])
    master, boot = await signup(api, ANNA, "Анна")
    sid = (await db.accounts_of(ANNA))[0].id
    mine = await book_api(api, CLIENT, boot, day.isoformat())
    other = await book_api(api, VERA, boot, day.isoformat(), start=900)
    lena = await api(CLIENT)
    await lena.post("/client/chat", {"text": "секрет клиента"})
    await lena.post("/support", {"text": "удалите мои данные"})
    owner = person(env, MASTER_ID, "Хозяйка")

    await person(env, STRANGER).send(f"/forget {CLIENT}")
    assert "только владельцу" in s.texts_to(STRANGER)[-1]
    await owner.send("/forget абв")
    assert "/forget 123456789" in s.texts_to(MASTER_ID)[-1]
    await owner.send("/forget 5555")
    assert "ничего нет" in s.texts_to(MASTER_ID)[-1]
    await owner.send(f"/forget {CLIENT}")
    assert "отменит свои будущие записи: 1" in s.texts_to(MASTER_ID)[-1]

    past = (today(env["settings"]) - timedelta(days=3)).isoformat()
    await db.conn.execute("UPDATE bookings SET day=?, status='confirmed' WHERE id=?", (past, mine["id"]))
    await db.conn.execute("INSERT INTO reviews(booking_id, user_id, client_name, rating, text, created_at) VALUES (?, ?, 'Лена', 5, 'отлично', '2026')",
                          (mine["id"], CLIENT))
    await db.conn.execute("INSERT INTO client_notes(owner_id, client, note, updated_at) VALUES (?, 'p35799000000', 'любит красный', '2026')", (-sid,))
    await owner.send(f"/forget {CLIENT}")
    assert "Записей: 1" in s.texts_to(MASTER_ID)[-1]
    await owner.press("Удалить навсегда")
    assert "удалены" in s.texts_to(MASTER_ID)[-1]

    left = await _all_text(db)
    for gone in ("секрет клиента", "удалите мои данные", "отлично", "красный", f"user{CLIENT}"):
        assert gone not in left, gone
    assert not [line for line in left.splitlines() if re.search(rf"\b{CLIENT}\b", line)], "ID клиента нигде не остался"
    b = await db.get_booking(mine["id"])
    assert (b.client_name, b.phone, b.username, b.user_id) == (f"Клиент {b.id}", "", None, 0) and b.price == mine["price"]
    b = await db.get_booking(other["id"])
    assert (b.client_name, b.user_id) == ("Лена", VERA), "записи других клиентов целы"
    assert (await db.account(sid)).user_id == ANNA


async def test_forget_master(env, api):
    """Кабинеты мастера удаляются целиком, вместе с убранными; у соседнего мастера всё на месте."""
    s, db, day = env["session"], env["db"], working_day(env["settings"]).isoformat()
    _anna, one = await signup(api, ANNA, "Анна")
    _vera, two = await signup(api, VERA, "Вера")
    sid = (await db.accounts_of(ANNA))[0].id
    await book_api(api, CLIENT, one, day)
    kept = await book_api(api, CLIENT, two, day, start=900)
    await db.conn.execute("INSERT INTO payments VALUES ('ch1', ?, ?, 500, '2027', '2026')", (sid, ANNA))
    before = [line for line in (await _all_text(db)).splitlines() if "Вера" in line]
    await db.close_account(sid, "new-key")
    owner = person(env, MASTER_ID, "Хозяйка")
    await owner.send(f"/forget {ANNA}")
    text = s.texts_to(MASTER_ID)[-1]
    assert "Студия Анна (№1)" in text and "будущие записи: 1" in text
    await owner.press("Удалить навсегда")
    left = await _all_text(db)
    assert "Студия Анна" not in left and [line for line in left.splitlines() if "Вера" in line] == before
    assert await db.account(sid) is None and (await db.get_booking(kept["id"])).client_name == "Лена"
    assert [line for line in left.splitlines() if line.startswith("payments")], "сведения об оплате остаются"
    assert not [line for line in left.splitlines() if re.search(rf"\b{ANNA}\b", line) and not line.startswith("payments")]
