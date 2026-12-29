"""Аккаунты мастеров: регистрация, личная ссылка, полная изоляция мастеров друг от друга, подписка."""

import itertools
import sqlite3
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from aiogram.methods import AnswerPreCheckoutQuery, CreateInvoiceLink
from aiogram.types import Chat, Message, PreCheckoutQuery, SuccessfulPayment, Update

from bot import accounts as A
from bot import texts as T
from bot.db import Database
from bot.places import place_for
from bot.salon import SALON
from bot.scheduler import send_after_visit, send_due_reminders, send_subscription_notices
from bot.utils import start_dt
from tests.conftest import MASTER_ID
from tests.fake import Client
from tests.test_web import Api, working_day

ANNA, VERA, CLIENT = 501, 502, 601
_ids = itertools.count(900_000)


def form(name="Анна", **over) -> dict:
    return {
        "master": name, "name": f"Студия {name}", "tagline": "маникюр", "currency": "EUR", "tz": "Europe/Moscow",
        "address": f"улица {name}, 1", "directions": "", "phone": "+357 99 123456", "telegram": f"@{'a' * 5}",
        "instagram": "https://instagram.com/anna.nails/", "days": [0, 1, 2, 3, 4, 5], "hours": [600, 1200],
        "services": [{"title": f"Маникюр {name}", "price": 25, "duration": 60, "repeat_days": 21},
                     {"title": "Педикюр", "price": 35, "duration": 90}],
        **over,
    }


@pytest.fixture
def api(env, web):
    http = {}

    async def make(user_id: int, **settings) -> Api:
        key = tuple(settings.items())
        if key not in http:
            http[key] = await web(replace(env["settings"], **settings))
        return Api(http[key], env["settings"].bot_token, user_id)
    return make


async def signup(api, user_id: int, name: str, **over) -> tuple[Api, dict]:
    """(API мастера, его bootstrap)."""
    master = await api(user_id)
    await master.post("/signup", form(name, **over))
    return master, await master.get("/bootstrap")


def code_of(boot: dict) -> str:
    return boot["account"]["link"].split("start=")[1]


def person(env, user_id: int, name: str = "Клиент") -> Client:
    return Client(env["dp"], env["bot"], env["session"], user_id=user_id, name=name, username=f"user{user_id}")


async def book_api(api, client_id: int, boot: dict, day: str, start=720, **kw) -> dict:
    """Клиент открывает ссылку мастера и записывается через приложение."""
    client = await api(client_id)
    await client.put("/place", {"to": code_of(boot)})
    mine = await client.get("/bootstrap")
    body = {"services": [mine["services"][0]["id"]], "day": day, "start": start, "name": "Лена", "phone": "+357 99 000000"}
    return (await client.post("/client/bookings", body, **kw)).get("booking")


# ── регистрация ──────────────────────────────────────────────────────────


async def test_men_crafts_are_black(env, api):
    """Барберу без выбора — чёрный кот. Кошка у мастера и клиентов одна, цвет каждый меняет только себе."""
    look = lambda boot: boot["salon"]["look"]
    master, client = await api(ANNA), await api(CLIENT)
    await master.post("/signup", form("Максим", craft="barber"))
    boot = await master.get("/bootstrap")
    assert look(boot) == "mono" and boot["look"] is None
    await client.put("/place", {"to": code_of(boot)})
    assert look(await client.get("/bootstrap")) == "mono"
    for who, color in ((client, ""), (master, "#ff9500")):
        assert (await who.put("/settings", {"color": color}))["look"] == {"color": color}
        assert look(await client.get("/bootstrap")) == look(await master.get("/bootstrap")) == "mono"

    vera = await api(VERA)
    await vera.post("/signup", form("Вера", craft=["barber"]))
    assert look(await vera.get("/bootstrap")) == ""


async def test_master_chooses_the_cat(env, api):
    """Кошку выбирают последним шагом регистрации и потом в настройках; клиенты видят её же."""
    look = lambda boot: boot["salon"]["look"]
    master, client = await api(ANNA), await api(CLIENT)
    await master.put("/settings", {"color": "#ff9500"})
    await master.post("/signup", form(cat="mono"))
    boot = await master.get("/bootstrap")
    assert look(boot) == "mono" and boot["look"] is None, "чёрный кот — и оформление чёрное, прежний цвет не мешает"
    await client.put("/place", {"to": code_of(boot)})
    assert look(await client.get("/bootstrap")) == "mono"

    await master.put("/settings", {"color": "#ff9500"})
    assert (await master.put("/settings", {"cat": "white"}))["look"] == {"color": "#ff9500"}
    assert look(await client.get("/bootstrap")) == ""
    await master.put("/settings", {"color": "mono"})
    assert (await master.put("/settings", {"cat": "white"}))["look"] is None, "белая кошка — цветное оформление"
    await client.put("/settings", {"cat": "mono"}, status=403)
    for bad in ("red", ["mono"], 1):
        await master.put("/settings", {"cat": bad}, status=400)
    vera = await api(VERA)
    await vera.post("/signup", form("Вера", craft="barber", cat="white"))
    assert look(await vera.get("/bootstrap")) == ""


async def test_signup_creates_own_cabinet(env, api):
    master = await api(ANNA)
    boot = await master.get("/bootstrap")
    assert boot["place"] == 0 and boot["accounts"] and boot["mine"] is None and boot["demo"]
    options = await master.get("/signup")
    assert options["crafts"][0]["services"][0]["duration"] == 60 and options["crafts"][-1]["id"] == "other"
    assert {c["id"] for c in options["crafts"] if c["look"] == "mono"} == A.MONO_CRAFTS
    assert {"code": "EUR", "sign": "€"} in options["currencies"] and options["trial_days"] == 14

    link = (await master.post("/signup", form()))["link"]
    assert link.startswith("https://t.me/demo_bot?start=studiyaanna-")

    boot = await master.get("/bootstrap")
    assert boot["role"] == "master" and boot["can_master"] and not boot["demo"] and not boot["sandbox"]
    assert boot["place"] == boot["mine"]["id"] > 0
    assert boot["salon"]["name"] == "Студия Анна" and boot["salon"]["currency"] == "€" and boot["salon"]["open"]
    assert [s["title"] for s in boot["services"]] == ["Маникюр Анна", "Педикюр"]
    assert boot["account"]["profile"]["instagram"] == "anna.nails"
    assert boot["account"]["subscription"]["state"] == "trial" and boot["account"]["subscription"]["days_left"] == 14
    assert boot["reviews"]["count"] == 0          # примеров из демо здесь нет
    assert (await master.get("/clients"))["clients"] == [] and not any(d["clients"] for d in boot["stats"]["week"])
    schedule = await master.get("/schedule")
    assert schedule["weekly"] == [[600, 1200]] * 6 + [None] and not schedule["sandbox"]
    await master.post("/schedule/reset", status=400)

    # второй кабинет не создать, а владельцу бота пришло сообщение о новом мастере
    await master.post("/signup", form(), status=400)
    assert "Новый мастер в боте" in env["session"].texts_to(MASTER_ID)[-1]


@pytest.mark.parametrize("change, text", [
    ({"master": "1"}, "имя"), ({"services": []}, "услугу"), ({"currency": "XXX"}, "валют"), ({"tz": "Mars/Base"}, "пояса"),
    ({"phone": "12"}, "телефон"), ({"instagram": "не ник"}, "Instagram"), ({"days": []}, "рабочий день"),
    ({"hours": [600, 610]}, "1 час"), ({"services": [{"title": "Стрижка", "price": None, "duration": 60}]}, "цену"),
    ({"services": [{"title": "Стрижка", "price": -5, "duration": 60}]}, "цену"),
    ({"services": [{"title": "Стрижка", "price": 5, "duration": 50}]}, "15 минут"),
    ({"services": [{"title": "Стрижка", "price": 5, "duration": 690}]}, "длиннее"),
])
async def test_signup_checks_the_form(env, api, change, text):
    master = await api(ANNA)
    error = (await master.post("/signup", form(**change), status=400))["error"]
    assert text in error, error
    assert await env["db"].account_of(ANNA) is None


async def test_signup_can_be_switched_off(env, api):
    master = await api(ANNA, accounts=False)
    assert not (await master.get("/bootstrap"))["accounts"]
    await master.post("/signup", form(), status=404)
    await master.put("/place", {"to": "mine"}, status=404)


# ── мастера не видят друг друга ──────────────────────────────────────────


async def test_masters_are_isolated(env, api):
    db, s = env["db"], env["session"]
    anna, anna_boot = await signup(api, ANNA, "Анна")
    vera, vera_boot = await signup(api, VERA, "Вера")
    day = working_day(env["settings"]).isoformat()
    s.reset()

    booking = await book_api(api, CLIENT, anna_boot, day)
    assert booking["currency"] == "€" and booking["price"] == 25

    # заявка пришла только Анне: ни Вере, ни владельцу бота
    assert any("Новая запись" in t for t in s.texts_to(ANNA))
    assert s.texts_to(VERA) == [] and s.texts_to(MASTER_ID) == []

    # Вера не видит ни записи, ни клиента, ни занятого времени — и ничего не может с ними сделать
    assert (await vera.get("/pending"))["bookings"] == [] and (await vera.get("/clients"))["clients"] == []
    days = (await vera.get("/days"))["days"]
    assert all(not d["bookings"] and not d["busy_other"] for d in days)
    for action in ("confirm", "decline", "cancel"):
        await vera.post(f"/bookings/{booking['id']}/{action}", status=404)
    assert (await db.get_booking(booking["id"])).status == "pending"
    # и владелец бота в своём салоне — тоже
    owner = await api(MASTER_ID)
    await owner.post(f"/bookings/{booking['id']}/confirm", status=404)
    assert (await owner.get("/pending"))["bookings"] == []

    # чужие услуги не изменить и не удалить, даже зная номер
    foreign = anna_boot["account"]["services"][0]["id"]
    new = {"title": "Взлом", "price": 1, "duration": 60}
    await vera.put(f"/account/services/{foreign}", new, status=404)
    await vera.call("DELETE", f"/account/services/{foreign}", status=404)
    assert (await db.services(anna_boot["place"]))[0]["title"] == "Маникюр Анна"
    # услуги Анны не выбрать при записи к Вере
    await vera.get(f"/slots?day={day}&services={foreign}", status=400)

    # то же время у Веры свободно, у Анны — занято
    await book_api(api, CLIENT + 1, vera_boot, day)
    await book_api(api, CLIENT + 2, anna_boot, day, status=409)

    # Анна видит свою запись и подтверждает её; клиент получает адрес Анны
    pending = (await anna.get("/pending"))["bookings"]
    assert [b["id"] for b in pending] == [booking["id"]] and pending[0]["can_manage"]
    await anna.post(f"/bookings/{booking['id']}/confirm")
    assert "улица Анна, 1" in s.texts_to(CLIENT)[-1]

    # у каждой свои график и часовой пояс
    await vera.put("/schedule/day", {"day": day, "shift": None})
    await vera.put("/settings", {"tz": "Asia/Almaty"})
    assert (await anna.get("/bootstrap"))["tz"]["id"] == "Europe/Moscow"
    assert day not in (await place_schedule(env, ANNA)).days_off and day in (await place_schedule(env, VERA)).days_off


async def place_schedule(env, user_id):
    from bot.schedule import schedule_for
    settings, salon = await place_for(env["db"], env["settings"], SALON, user_id)
    return await schedule_for(env["db"], settings, salon, user_id)


async def test_client_cannot_open_cabinet_of_master(env, api):
    _anna, boot = await signup(api, ANNA, "Анна")
    client = await api(CLIENT)
    await client.put("/place", {"to": code_of(boot)})
    seen = await client.get("/bootstrap")
    assert seen["place"] == boot["place"] and seen["role"] == "client"
    assert not seen["can_master"] and seen["account"] is None and seen["stats"] is None and not seen["is_admin"]
    for method, path in (("GET", "/days"), ("GET", "/pending"), ("GET", "/clients"), ("GET", "/schedule"),
                         ("PUT", "/schedule/day"), ("POST", "/bookings"), ("PUT", "/account"),
                         ("POST", "/account/services"), ("POST", "/account/subscribe")):
        assert (await client.call(method, path, {} if method != "GET" else None, status=403))["code"] == "forbidden"
    await client.put("/role", {"role": "master"}, status=403)


async def test_stale_screen_does_not_change_another_place(env, api):
    """Приложение осталось открытым на своём кабинете, а человек по ссылке ушёл к другому мастеру."""
    anna, boot = await signup(api, ANNA, "Анна")
    _vera, vera_boot = await signup(api, VERA, "Вера")
    anna.headers["X-Place"] = str(boot["place"])
    await anna.get("/schedule")
    await person(env, ANNA).send(f"/start {code_of(vera_boot)}")
    assert (await anna.put("/schedule/day", {"day": "2030-01-01", "shift": None}, status=409))["code"] == "moved"


async def test_places_switch(env, api):
    anna, boot = await signup(api, ANNA, "Анна")
    _vera, vera_boot = await signup(api, VERA, "Вера")
    await anna.put("/place", {"to": vera_boot["place"]}, status=404)      # к Вере по ссылке ещё не заходили
    await anna.put("/place", {"to": "нет-такого"}, status=404)
    await anna.put("/place", {"to": code_of(vera_boot)})
    here = await anna.get("/bootstrap")
    assert here["place"] == vera_boot["place"] and not here["can_master"] and here["mine"]["id"] == boot["place"]
    assert [m["name"] for m in here["masters"]] == ["Студия Вера"]
    await anna.put("/place", {"to": "demo"})
    assert (await anna.get("/bootstrap"))["demo"]
    await anna.put("/place", {"to": vera_boot["place"]})
    await anna.put("/place", {"to": "mine"})
    here = await anna.get("/bootstrap")
    assert here["place"] == boot["place"] and here["role"] == "master" and here["account"]


# ── чат ──────────────────────────────────────────────────────────────────


async def test_link_opens_booking_in_chat(env, api):
    s = env["session"]
    anna, boot = await signup(api, ANNA, "Анна")
    client = person(env, CLIENT, "Лена")
    await client.send(f"/start {code_of(boot)}")
    assert "Студия Анна" in s.texts_to(CLIENT)[-1] and "демо" not in s.texts_to(CLIENT)[-1].lower()
    labels = [b.text for b in client.buttons()]
    assert not any("мастера" in x or "кабинет" in x for x in labels), labels

    await client.press("Услуги и цены")
    assert "Маникюр Анна" in s.texts_to(CLIENT)[-1] and "€" in s.texts_to(CLIENT)[-1] and "₽" not in s.texts_to(CLIENT)[-1]
    await client.press("Записаться")
    await client.press("Маникюр Анна")
    await client.press("Далее")
    day = next(b for b in client.buttons() if b.callback_data and b.callback_data.startswith("d:"))
    await client.press_data(day.callback_data)
    slot = next(b for b in client.buttons() if b.callback_data and b.callback_data.startswith("t:"))
    await client.press_data(slot.callback_data)
    await client.send("Лена")
    await client.send("+357 99 123456")
    s.reset()
    await client.press("Подтвердить запись")
    assert "Заявка отправлена" in s.texts_to(CLIENT)[-1]
    assert s.texts_to(MASTER_ID) == [] and "Новая запись" in s.texts_to(ANNA)[-1]

    # Анна ушла смотреть демо, но карточка заявки в чате всё равно работает
    await anna.put("/place", {"to": "demo"})
    master = person(env, ANNA, "Анна")
    await master.press("Подтвердить")
    assert "улица Анна, 1" in s.texts_to(CLIENT)[-1]

    await client.send("/start нет-такого-кода")
    assert any("не работает" in t for t in s.texts_to(CLIENT)[-2:])
    await client.send("/demo")
    assert "Это демо-бот" in s.texts_to(CLIENT)[-1]


async def test_half_finished_booking_does_not_move_to_another_master(env, api):
    """Начал запись к Анне в чате, потом открыл Веру: старые кнопки не записывают к Вере услуги Анны."""
    _anna, boot = await signup(api, ANNA, "Анна")
    _vera, vera_boot = await signup(api, VERA, "Вера")
    client = person(env, CLIENT, "Лена")
    await client.send(f"/start {code_of(boot)}")
    await client.press("Записаться")
    await client.press("Маникюр Анна")
    await client.press("Далее")
    day = next(b for b in client.buttons() if b.callback_data and b.callback_data.startswith("d:"))
    await client.press_data(day.callback_data)
    slot = next(b for b in client.buttons() if b.callback_data and b.callback_data.startswith("t:"))
    await client.press_data(slot.callback_data)
    await client.send("Лена")
    await client.send("+357 99 123456")
    await (await api(CLIENT)).put("/place", {"to": code_of(vera_boot)})
    await client.press("Подтвердить запись")
    for boot_ in (boot, vera_boot):
        assert await env["db"].user_bookings(CLIENT, boot_["place"]) == []


async def test_master_panel_in_chat(env, api):
    s = env["session"]
    _anna, boot = await signup(api, ANNA, "Анна")
    master = person(env, ANNA, "Анна")
    await master.send("/start")
    assert "Панель мастера" in s.texts_to(ANNA)[-1] and "Демо" not in s.texts_to(ANNA)[-1]
    await master.press("Моя ссылка для клиентов")
    assert code_of(boot) in s.texts_to(ANNA)[-1]
    await master.send(f"/start {code_of(boot)}")                 # проверяет свою ссылку глазами клиента
    assert "Студия Анна" in s.texts_to(ANNA)[-1]
    await master.press("Перейти в режим мастера")
    assert "Панель мастера" in s.texts_to(ANNA)[-1]
    await master.send("/demo")
    await master.press("Мой кабинет")
    assert "Панель мастера" in s.texts_to(ANNA)[-1] and "Демо" not in s.texts_to(ANNA)[-1]


async def test_messages_belong_to_the_right_master(env, api):
    """Клиент двух мастеров: напоминание, адрес и отзыв — того мастера, к кому запись."""
    db, s, settings = env["db"], env["session"], env["settings"]
    anna, anna_boot = await signup(api, ANNA, "Анна")
    vera, vera_boot = await signup(api, VERA, "Вера")
    day = working_day(settings)
    first = await book_api(api, CLIENT, anna_boot, day.isoformat(), 720)
    second = await book_api(api, CLIENT, vera_boot, day.isoformat(), 900)
    await anna.post(f"/bookings/{first['id']}/confirm")
    await vera.post(f"/bookings/{second['id']}/confirm")
    await db.conn.execute("UPDATE bookings SET confirmed_at='2020-01-01T00:00:00+00:00'")
    s.reset()
    now = start_dt(day.isoformat(), 720, settings.tz) - timedelta(hours=2)
    assert await send_due_reminders(env["bot"], db, settings, SALON, now) == 2
    texts = s.texts_to(CLIENT)
    assert "улица Анна, 1" in texts[0] and "улица Вера, 1" in texts[1]

    # сейчас открыта Вера, но «Как нас найти» под напоминанием Анны ведёт к Анне
    client = person(env, CLIENT, "Лена")
    messages = [m for m in s.chats[CLIENT].values() if m.reply_markup and m.text in texts]
    await client.press("Как нас найти", messages[0])
    assert "Студия Анна" in s.texts_to(CLIENT)[-1]

    after = start_dt(day.isoformat(), 960, settings.tz) + timedelta(hours=3)
    assert await send_after_visit(env["bot"], db, settings, SALON, after) == 2
    ask = [m for m in s.chats[CLIENT].values() if m.text and "Как прошёл визит" in m.text]
    s.reset()
    await client.press_data(f"rv:rate:{second['id']}:5", ask[1])
    await client.send("Очень понравилось")
    assert any("Новая оценка" in t for t in s.texts_to(VERA)) and s.texts_to(ANNA) == [] == s.texts_to(MASTER_ID)
    assert (await vera.get("/bootstrap"))["reviews"]["count"] == 1
    assert (await anna.get("/bootstrap"))["reviews"]["count"] == 0

    # «Пора снова» — через срок услуги этого мастера; у него уже есть запись только к Вере
    s.reset()
    later = start_dt(day.isoformat(), 780, settings.tz) + timedelta(days=21, hours=1)
    assert await send_after_visit(env["bot"], db, settings, SALON, later) >= 1
    assert "Маникюр Анна" in "".join(s.texts_to(CLIENT))


# ── услуги и профиль ─────────────────────────────────────────────────────


async def test_services_and_profile_editing(env, api):
    anna, boot = await signup(api, ANNA, "Анна")
    services = (await anna.post("/account/services", {"title": "  Дизайн\nногтей ", "price": 10, "duration": 30,
                                                       "description": "<b>x</b>", "repeat_days": 5}))["services"]
    assert services[-1]["title"] == "Дизайн ногтей" and services[-1]["repeat_days"] == 0
    sid = services[-1]["id"]
    await anna.put(f"/account/services/{sid}", {"title": "Дизайн", "price": 12, "duration": 45, "repeat_days": 21})
    assert (await anna.get("/bootstrap"))["services"][-1]["price"] == 12
    for s in services[:-1]:
        await anna.call("DELETE", f"/account/services/{s['id']}")
    assert "хотя бы одну" in (await anna.call("DELETE", f"/account/services/{sid}", status=400))["error"]

    profile = {**boot["account"]["profile"], "name": "", "address": "Лимассол, 5", "currency": "USD"}
    await anna.put("/account", profile)
    boot = await anna.get("/bootstrap")
    assert boot["salon"]["name"] == "Анна" and boot["salon"]["address"] == "Лимассол, 5"
    assert boot["salon"]["currency"] == "$"
    await anna.put("/account", {**profile, "phone": "5"}, status=400)


# ── подписка ─────────────────────────────────────────────────────────────


async def expire(db, salon_id: int, **delta) -> None:
    until = datetime.now(timezone.utc) + timedelta(**delta)
    await db.conn.execute("UPDATE masters SET paid_until=? WHERE id=?", (until.isoformat(timespec="seconds"), salon_id))


async def test_subscription_over_and_extended_by_owner(env, api):
    db, s = env["db"], env["session"]
    anna, boot = await signup(api, ANNA, "Анна")
    day = working_day(env["settings"]).isoformat()
    booking = await book_api(api, CLIENT, boot, day)
    await expire(db, boot["place"], hours=-1)

    # новые записи закрыты, а с уже сделанными мастер работает как обычно
    client = await api(CLIENT)
    assert not (await client.get("/bootstrap"))["salon"]["open"]
    await book_api(api, CLIENT + 1, boot, day, 900, status=409)
    data = {"services": [boot["services"][0]["id"]], "day": day, "start": 900, "name": "Оля"}
    assert (await anna.post("/bookings", data, status=402))["code"] == "over"
    await anna.post(f"/bookings/{booking['id']}/confirm")
    chat = person(env, CLIENT + 2)
    await chat.send(f"/start {code_of(boot)}")
    assert "не принимает онлайн-запись" in s.texts_to(CLIENT + 2)[-1]
    await chat.send("/book")
    assert "не принимает онлайн-запись" in s.texts_to(CLIENT + 2)[-1]

    # мастер просит продлить — владельцу приходит одно сообщение с кнопкой, даже если нажать дважды
    s.reset()
    assert (await anna.post("/account/subscribe"))["asked"] and (await anna.post("/account/subscribe"))["asked"]
    assert len(s.texts_to(MASTER_ID)) == 1 and "продлить" in s.texts_to(MASTER_ID)[0]

    # чужой человек кнопку «продлить» использовать не может
    await person(env, VERA).send("/start")
    await person(env, VERA).press_data(f"adm:extend:{boot['place']}")
    assert (await anna.get("/bootstrap"))["account"]["subscription"]["state"] == "over"

    owner = person(env, MASTER_ID)
    await owner.press("Продлить на 30 дней")
    sub = (await anna.get("/bootstrap"))["account"]["subscription"]
    assert sub["state"] == "active" and sub["days_left"] == 30
    assert "Подписка продлена" in s.texts_to(ANNA)[-1]
    await anna.post("/bookings", data)
    await owner.send("/masters")
    assert "Студия Анна" in s.texts_to(MASTER_ID)[-1] and "подписка до" in s.texts_to(MASTER_ID)[-1]
    await person(env, ANNA).send("/masters")
    assert "только владельцу" in s.texts_to(ANNA)[-1]


async def test_subscription_notices(env, api):
    db, s, bot, settings = env["db"], env["session"], env["bot"], env["settings"]
    _anna, boot = await signup(api, ANNA, "Анна")
    noon = datetime.now(settings.tz).replace(hour=12, minute=0)

    async def notice(**delta):
        until = noon + timedelta(**delta)
        await db.conn.execute("UPDATE masters SET paid_until=?", (until.astimezone(timezone.utc).isoformat(timespec="seconds"),))
        s.reset()
        await send_subscription_notices(bot, db, settings, noon)
        await send_subscription_notices(bot, db, settings, noon)   # второй раз то же самое не присылаем
        return s.texts_to(ANNA)

    assert await notice(days=10) == []
    texts = await notice(days=2)
    assert len(texts) == 1 and "Пробный период заканчивается" in texts[0] and "15 €" in texts[0]
    texts = await notice(hours=-1)
    assert len(texts) == 1 and "Подписка закончилась" in texts[0]
    assert await notice(hours=-2) == []


async def test_owner_of_the_bot_has_free_cabinet(env, api):
    owner, boot = await signup(api, MASTER_ID, "Хозяйка")
    await expire(env["db"], boot["place"], days=-5)
    boot = await owner.get("/bootstrap")
    assert boot["salon"]["open"] and boot["account"]["subscription"]["state"] == "free"


async def test_stars_subscription(env, api):
    db, s, dp, bot = env["db"], env["session"], env["dp"], env["bot"]
    settings = replace(env["settings"], subscription_stars=750)
    dp["settings"] = settings
    _anna, boot = await signup(api, ANNA, "Анна")
    anna = await api(ANNA, subscription_stars=750)
    await expire(db, boot["place"], hours=-1)
    assert (await anna.post("/account/subscribe"))["invoice"] == "https://t.me/$invoice"
    invoice = next(c for c in s.calls if isinstance(c, CreateInvoiceLink))
    assert invoice.currency == "XTR" and invoice.subscription_period == 2592000 and invoice.prices[0].amount == 750

    user = person(env, ANNA, "Анна").user

    async def checkout(uid, payload, amount=750):
        query = PreCheckoutQuery(id="1", from_user=user.model_copy(update={"id": uid}), currency="XTR",
                                 total_amount=amount, invoice_payload=payload)
        await dp.feed_update(bot, Update(update_id=next(_ids), pre_checkout_query=query))
        return [c for c in s.calls if isinstance(c, AnswerPreCheckoutQuery)][-1].ok

    assert await checkout(ANNA, invoice.payload)
    assert not await checkout(ANNA, invoice.payload, amount=1)     # старая цена
    assert not await checkout(VERA, invoice.payload)               # чужой счёт
    assert not await checkout(ANNA, "sub:999")

    async def pay(charge, ends):
        payment = SuccessfulPayment(currency="XTR", total_amount=750, invoice_payload=invoice.payload,
                                    telegram_payment_charge_id=charge, provider_payment_charge_id="",
                                    subscription_expiration_date=int(ends.timestamp()), is_recurring=True)
        message = Message(message_id=next(_ids), date=datetime.now(), chat=Chat(id=ANNA, type="private"),
                          from_user=user, successful_payment=payment)
        await dp.feed_update(bot, Update(update_id=next(_ids), message=message))
        return (await anna.get("/bootstrap"))["account"]["subscription"]

    ends = datetime.now(timezone.utc) + timedelta(days=30)
    sub = await pay("c1", ends)
    assert sub["state"] == "active" and sub["days_left"] == 31     # день запаса на автоматическое продление
    s.reset()
    assert (await pay("c1", ends + timedelta(days=300)))["days_left"] == 31   # повтор того же платежа не считается
    assert s.texts_to(ANNA) == []
    assert (await pay("c2", ends + timedelta(days=30)))["days_left"] == 61


async def test_launch_price(env, api):
    """Акция: мастер видит, что цена стартовая. Без акции и без оплаты звёздами её нет."""
    plain, _boot = await signup(api, VERA, "Вера")
    assert (await plain.get("/bootstrap"))["account"]["subscription"]["later_price"] == ""
    only_later = await api(VERA, subscription_stars_later=1000)
    assert (await only_later.get("/signup"))["later_price"] == ""
    promo = await api(ANNA, subscription_stars=750, subscription_stars_later=1000)
    form = await promo.get("/signup")
    assert (form["price"], form["later_price"]) == ("750 ⭐", "1000 ⭐")
    await signup(api, ANNA, "Анна")
    state = (await promo.get("/bootstrap"))["account"]["subscription"]
    assert (state["price"], state["later_price"]) == ("750 ⭐", "1000 ⭐")
    assert "1000 ⭐" in T.subscription_soon(state, {"visits": 0, "sum": 0, "trial": True, "money": ""}, "EUR")


async def test_pay_support(env, client):
    s = env["session"]
    await client.send("/paysupport")
    assert "/paysupport" in s.texts_to(42)[-1]
    await client.send("/paysupport списали <b>дважды</b>")
    assert "списали &lt;b&gt;дважды&lt;/b&gt;" in s.texts_to(MASTER_ID)[-1]


# ── бот только для мастеров (своего салона нет) ──────────────────────────

LOBBY = {"demo_mode": False, "main_salon": False}


async def test_lobby_without_link(env, api):
    """Пришли без ссылки: записаться некуда, выдуманного салона из salon.py не видно — ни в чате, ни в приложении."""
    env["dp"]["settings"] = replace(env["settings"], webapp_url="https://app.example", **LOBBY)
    for uid in (CLIENT, MASTER_ID):   # владелец бота без своего кабинета видит то же самое
        guest = person(env, uid, "Лена")
        for text in ("/start", "/book", "/my", "/master", "/role", "/menu", "/demo", "привет"):
            env["session"].reset()
            await guest.send(text)
            said = env["session"].texts_to(uid)[-1]
            assert "Откройте ссылку, которую прислал мастер" in said and "14 дней" in said, text
            assert SALON.name not in said
            urls = [b.web_app.url for b in guest.buttons() if b.web_app]
            assert urls == ["https://app.example?new=1", "https://app.example?enter=1"], text
        await guest.send("/settings")
        await guest.press("Назад")
        assert "Откройте ссылку" in env["session"].texts_to(uid)[-1]

    app = await api(CLIENT, **LOBBY)
    boot = await app.get("/bootstrap")
    assert boot["lobby"] and boot["can_sign_up"] and not boot["can_master"] and not boot["has_demo"]
    assert boot["services"] == [] and boot["salon"]["name"] == "" and not boot["salon"]["open"] and boot["stats"] is None
    owner = await (await api(MASTER_ID, **LOBBY)).get("/bootstrap")
    assert owner["lobby"] and not owner["can_master"]
    day = working_day(env["settings"]).isoformat()
    body = {"services": [SALON.services[0].id], "day": day, "start": 720, "name": "Лена", "phone": "+357 99 000000"}
    resp = await app.http.post("/api/client/bookings", headers=app.headers, json=body)
    assert resp.status >= 400 and await env["db"].user_bookings(CLIENT, 0) == []
    await app.put("/place", {"to": "demo"}, status=404)


async def test_lobby_signup_and_client(env, api):
    """Мастер создаёт кабинет, клиент приходит по ссылке — дальше всё как обычно."""
    env["dp"]["settings"] = replace(env["settings"], webapp_url="https://app.example", **LOBBY)
    anna = await api(ANNA, **LOBBY)
    await anna.post("/signup", form("Анна"))
    boot = await anna.get("/bootstrap")
    assert not boot["lobby"] and not boot["can_sign_up"] and boot["role"] == "master" and boot["account"]
    client = person(env, CLIENT, "Лена")
    await client.send(f"/start {code_of(boot)}")
    assert "Студия Анна" in env["session"].texts_to(CLIENT)[-1]
    assert not any(b.web_app and "new=1" in b.web_app.url for b in client.buttons())   # на странице мастера рекламы нет
    seen = await (await api(CLIENT, **LOBBY)).get("/bootstrap")
    assert not seen["lobby"] and seen["place"] == boot["place"] and seen["can_sign_up"]
    await client.send("/master")   # клиент сам оказался мастером — предлагаем создать кабинет
    assert [b.web_app.url for b in client.buttons() if b.web_app] == ["https://app.example?new=1"]

    await env["db"].set_place(ANNA, 0)   # мастера без открытого места ведём в его кабинет
    assert (await anna.get("/bootstrap"))["place"] == boot["place"]


def test_main_salon_setting(monkeypatch):
    from bot import config
    monkeypatch.setattr(config, "load_dotenv", lambda: None)
    monkeypatch.setenv("BOT_TOKEN", "42:TEST")
    for name in ("DEMO_MODE", "MASTER_ACCOUNTS", "MAIN_SALON"):
        monkeypatch.delenv(name, raising=False)
    assert not config.get_settings().lobby                    # демо
    monkeypatch.setenv("DEMO_MODE", "false")
    assert not config.get_settings().lobby                    # бот одного мастера
    monkeypatch.setenv("MASTER_ACCOUNTS", "true")
    assert config.get_settings().lobby                        # бот только для аккаунтов
    monkeypatch.setenv("MAIN_SALON", "true")
    assert not config.get_settings().lobby


# ── прежние данные ───────────────────────────────────────────────────────


async def test_old_database_is_upgraded(tmp_path):
    """База прошлой версии: записи остаются в салоне из bot/salon.py, ничего не теряется."""
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript("""
        CREATE TABLE users (user_id INTEGER PRIMARY KEY, username TEXT, full_name TEXT, name TEXT, phone TEXT,
                            created_at TEXT NOT NULL, role TEXT);
        CREATE TABLE bookings (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, username TEXT,
            client_name TEXT NOT NULL, phone TEXT NOT NULL, service_id TEXT NOT NULL, service_title TEXT NOT NULL,
            price INTEGER NOT NULL, duration INTEGER NOT NULL, day TEXT NOT NULL, start_min INTEGER NOT NULL,
            end_min INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'pending', cancelled_by TEXT, client_answer TEXT,
            reminded INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, confirmed_at TEXT, updated_at TEXT);
        INSERT INTO users VALUES (42, 'anna', 'Анна', 'Анна', '+7', '2026-01-01', 'client');
        INSERT INTO bookings(user_id, client_name, phone, service_id, service_title, price, duration, day, start_min,
            end_min, status, created_at) VALUES (42, 'Анна', '+7', 'mani', 'Маникюр', 1200, 60, '2030-01-01', 600, 660,
            'confirmed', '2026-01-01');
    """)
    old.commit()
    old.close()
    db = Database(str(path))
    for _again in range(2):   # второй запуск — уже по обновлённой базе
        await db.connect()
        booking = (await db.user_upcoming(42, "2029-01-01", 0))[0]
        assert booking.salon_id == 0 and booking.currency == "RUB" and booking.price == 1200
        assert await db.get_place(42) == 0 and await db.get_role(42) == "client"
        await db.close()


def test_link_codes():
    for name in ("Анна", "Студия «Їжак & Ґава»", "Nails by Kate 💅", "💅💅"):
        code = A.make_code(name)
        assert 6 <= len(code) <= 64 and code.replace("-", "").isalnum() and code.isascii()
    assert len({A.make_code("Анна") for _n in range(200)}) == 200
