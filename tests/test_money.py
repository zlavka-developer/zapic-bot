"""Предоплата мастеру, «Не пришёл», «Заполнить окошки», перенос клиентов из заметок и итог перед оплатой."""

import sqlite3
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from bot import earned, fill, importer, prepay
from bot.db import Database
from bot.i18n import use_lang
from bot.places import open_account
from bot.salon import SALON, Salon, Service
from bot.scheduler import check_prepay, send_after_visit, send_subscription_notices
from bot.ui import today
from tests.test_accounts import ANNA, CLIENT, VERA, api, book_api, person, signup  # noqa: F401
from tests.test_extras import enter, visit
from tests.test_web import working_day

CARD = "Revolut 4149 4999 1234 5678\nАнна П."
TERMS = {"active": True, "who": "all", "amount": 10, "details": CARD, "hours": 6}


async def prepaid(env, api, **over):
    """Мастер с предоплатой: (API мастера, bootstrap, рабочий день)."""
    master, boot = await signup(api, ANNA, "Анна")
    await master.put("/account/prepay", {**TERMS, **over})
    return master, boot, working_day(env["settings"]).isoformat()


# ── предоплата ───────────────────────────────────────────────────────────


async def test_prepayment_from_booking_to_visit(env, api):
    master, boot, day = await prepaid(env, api)
    s = env["session"]
    assert (await master.get("/bootstrap"))["account"]["prepay"] == {**TERMS, "hours_options": [3, 6, 12, 24, 0]}
    client = await enter(api, CLIENT, boot)
    assert (await client.get("/bootstrap"))["prepay"] == 10          # до записи виден только размер, без реквизитов
    assert "4149" not in str(await client.get("/bootstrap"))

    booking = await book_api(api, CLIENT, boot, day)
    assert booking["prepay"] == 10 and booking["prepay_state"] == "asked" and booking["pay_to"] == CARD
    text = texts(env, CLIENT)[-1]
    assert "Переведите мастеру предоплату 10 €" in text and "<code>4149 4999 1234 5678</code>" in text
    assert "ждём перевод" in texts(env, ANNA)[-1]

    chat, count = person(env, CLIENT), len(s.sent_to(ANNA))
    await chat.press("Перевод сделан")
    assert "Мастер знает, что вы перевели 10 €" in texts(env, CLIENT)[-1]
    assert "Клиент перевёл 10 €" in texts(env, ANNA)[-1] and len(s.sent_to(ANNA)) > count
    await client.post(f"/client/bookings/{booking['id']}/paid", status=409)      # второй раз не отметить
    assert (await master.get("/pending"))["bookings"][0]["prepay_state"] == "sent"

    await person(env, ANNA, "Анна").press("Деньги пришли")
    mine = (await client.get("/client/bookings"))["upcoming"][0]
    assert mine["status"] == "confirmed" and mine["prepay_state"] == "got" and mine["pay_to"] == ""
    assert "Предоплата 10 € получена, на месте останется 15 €" in texts(env, CLIENT)[-1]

    await client.post(f"/client/bookings/{booking['id']}/cancel")
    assert "Клиент переводил предоплату 10 €" in texts(env, ANNA)[-1]


async def test_master_can_skip_or_refuse_prepayment(env, api):
    master, boot, day = await prepaid(env, api)
    first = await book_api(api, CLIENT, boot, day, start=720)
    await master.post(f"/bookings/{first['id']}/confirm-free")
    b = await env["db"].get_booking(first["id"])
    assert (b.status, b.prepay_state) == ("confirmed", "off") and "Предоплата" not in texts(env, CLIENT)[-1]

    second = await book_api(api, CLIENT, boot, day, start=840)
    await (await api(CLIENT)).post(f"/client/bookings/{second['id']}/paid")
    await master.post(f"/bookings/{second['id']}/decline")
    assert "О возврате договоритесь с мастером" in texts(env, CLIENT)[-1]
    # чужую запись не отметить
    third = await book_api(api, CLIENT, boot, day, start=960)
    await (await enter(api, CLIENT + 1, boot)).post(f"/client/bookings/{third['id']}/paid", status=404)


async def test_who_is_asked_to_prepay(env, api):
    """«Кто впервые» — это новые клиенты и те, кто в прошлый раз не пришёл."""
    master, boot, _day = await prepaid(env, api, who="new")
    db, salon = env["db"], boot["place"]
    place, _salon = await open_account(db, env["settings"], await db.account(salon))
    ask = lambda user, phone="", price=25: prepay.amount_for(db, place, user, phone, price)
    assert await ask(CLIENT) == 10 and await ask(CLIENT, price=7) == 7
    b_id = await visit(env, salon, 3)
    assert await ask(CLIENT) == 0 and await ask(CLIENT + 1) == 10
    await master.post(f"/bookings/{b_id}/no-show")
    assert await ask(CLIENT) == 10 and await ask(0, "+35799000000") == 10
    await visit(env, salon, 1)                                      # снова пришёл — доверие вернулось
    assert await ask(CLIENT) == 0

    await db.add_known_client(salon, "p35799777777", "Ира", "+35799777777")      # из заметок мастера — не новая
    assert await ask(CLIENT + 1, "+35799777777") == 0
    await master.put("/account/prepay", {**TERMS, "who": "all"})
    assert await ask(CLIENT) == 10
    await master.put("/account/prepay", {**TERMS, "active": False})
    assert await ask(CLIENT + 1) == 0


async def test_removed_choice_becomes_first_timers(env, api):
    """Раньше был вариант «Кто подвёл»: у кого он стоял, теперь «Кто впервые»."""
    master, boot, _day = await prepaid(env, api)
    await master.put("/account/prepay", {**TERMS, "who": "risky"}, status=400)
    db = env["db"]
    await db.conn.execute("UPDATE prepay SET who='risky'")
    await db._migrate()
    assert (await master.get("/bootstrap"))["account"]["prepay"]["who"] == "new"


@pytest.mark.parametrize("change, text", [
    ({"amount": 0}, "сумму"), ({"amount": "10"}, "сумму"), ({"details": "  "}, "куда переводить"), ({"who": "me"}, "с кого"),
    ({"hours": 5}, "сколько ждать"), ({"hours": True}, "сколько ждать"),
])
async def test_prepayment_settings_are_checked(env, api, change, text):
    master, _boot = await signup(api, ANNA, "Анна")
    assert text in (await master.put("/account/prepay", {**TERMS, **change}, status=400))["error"]
    await (await enter(api, CLIENT, _boot)).put("/account/prepay", TERMS, status=403)
    await master.put("/account/prepay", {"active": False, "who": "all", "amount": 0, "details": ""})


def test_card_number_is_found():
    for text, number in ((CARD, "4149 4999 1234 5678"), ("IBAN CY17 0020 0128 0000 0012 0052 7600", "CY17 0020 0128 0000 0012 0052 7600"),
                         ("+357 99 123456 Revolut", "+357 99 123456"), ("https://revolut.me/anna1234567890", ""), ("наличными", "")):
        before, found, after = prepay.split_number(text)
        assert found == number and before + found + after == text


MOSCOW = ZoneInfo("Europe/Moscow")


@pytest.mark.parametrize("now, visit, hours, until", [
    ("2026-12-29 12:30", "2026-12-31 15:00", 6, "2026-12-29T18:30"),
    ("2026-12-29 12:31", "2026-12-31 15:00", 6, "2026-12-29T18:35"),       # до пяти минут, в пользу клиента
    ("2026-12-29 17:00", "2026-12-31 15:00", 6, "2026-12-30T12:00"),       # 23:00 — ночь: ждём до обеда
    ("2026-12-29 02:00", "2026-12-31 15:00", 6, "2026-12-29T12:00"),
    ("2026-12-29 14:59", "2026-12-31 15:00", 6, "2026-12-30T12:00"),       # округлили до 21:00 — уже поздно
    ("2026-12-29 12:00", "2026-12-29 16:00", 6, "2026-12-29T15:00"),       # визит раньше срока: за час до него
    ("2026-12-29 17:00", "2026-12-30 10:00", 6, "2026-12-29T20:00"),       # визит утром: вечером накануне
    ("2026-12-29 19:30", "2026-12-30 10:00", 6, None),                     # времени почти нет: решает мастер
    ("2026-12-29 12:00", "2026-12-29 13:30", 6, None),
    ("2026-12-29 12:00", "2027-01-15 15:00", 24, "2026-12-30T12:00"),
    ("2026-12-29 12:00", "2027-01-15 15:00", 0, None),
])
def test_deadline_for_prepayment(now, visit, hours, until):
    at = lambda s: datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=MOSCOW)
    assert prepay.deadline(at(now), at(visit), hours) == until


async def unpaid(env, api, until: datetime, **ago):
    """Запись без перевода со сроком until, созданная столько-то времени назад."""
    master, boot, day = await prepaid(env, api)
    booking = await book_api(api, CLIENT, boot, day, start=960)
    db, tz = env["db"], env["settings"].tz
    created = (until - timedelta(**ago)).astimezone(timezone.utc).isoformat(timespec="seconds")
    await db.conn.execute("UPDATE bookings SET created_at=?, pay_until=? WHERE id=?",
                          (created, until.astimezone(tz).strftime("%Y-%m-%dT%H:%M"), booking["id"]))
    run = lambda now: check_prepay(env["bot"], db, env["settings"], SALON, now)
    return master, boot, booking, run


async def test_unpaid_booking_is_cancelled(env, api):
    until = datetime.now(env["settings"].tz).replace(hour=18, minute=30, second=0, microsecond=0)
    master, boot, booking, run = await unpaid(env, api, until, hours=6)
    client, s = await enter(api, CLIENT, boot), env["session"]
    assert "ждём перевод" in texts(env, ANNA)[-1]
    assert await run(until - timedelta(hours=3)) == 0
    assert await run(until - timedelta(hours=2)) == 1 and await run(until - timedelta(hours=1)) == 0   # предупредили один раз
    text = texts(env, CLIENT)[-1]
    assert "Запись ждёт предоплату" in text and "Успейте до 18:30" in text and "4149" in text
    mine = (await client.get("/client/bookings"))["upcoming"][0]
    assert mine["status"] == "pending" and mine["pay_until"] == until.strftime("%Y-%m-%dT18:30")

    sent = len(s.sent_to(ANNA))
    assert await run(until) == 1 and await run(until + timedelta(minutes=1)) == 0
    text = texts(env, CLIENT)[-1]
    assert "не дождались предоплаты" in text and "напишите мастеру" in text
    assert "клиент не перевёл предоплату" in texts(env, ANNA)[-1] and len(s.sent_to(ANNA)) > sent
    b = await env["db"].get_booking(booking["id"])
    assert (b.status, b.cancelled_by) == ("cancelled", "unpaid")
    assert (await master.get("/bootstrap"))["stats"] and (await master.get("/pending"))["bookings"] == []
    await client.post(f"/client/bookings/{booking['id']}/paid", status=409)
    assert (await book_api(api, CLIENT + 1, boot, booking["day"], start=960))["id"], "время снова свободно"


async def test_paid_in_time_is_not_cancelled(env, api):
    until = datetime.now(env["settings"].tz).replace(hour=18, minute=30, second=0, microsecond=0)
    master, boot, booking, run = await unpaid(env, api, until, hours=6)
    await run(until - timedelta(hours=1))
    await person(env, CLIENT).press("Перевод сделан")
    assert await run(until + timedelta(minutes=5)) == 0
    assert (await env["db"].get_booking(booking["id"])).status == "pending", "деньги проверяет мастер"
    assert not await env["db"].cancel_unpaid(booking["id"])


async def test_no_cancel_without_a_warning(env, api):
    """Бот был выключен и не предупредил: сначала предупреждаем и даём ещё час."""
    until = datetime.now(env["settings"].tz).replace(hour=14, minute=0, second=0, microsecond=0)
    master, boot, booking, run = await unpaid(env, api, until, hours=6)
    assert await run(until + timedelta(hours=1)) == 1
    assert "Успейте до 16:00" in texts(env, CLIENT)[-1]
    assert await run(until + timedelta(hours=1, minutes=30)) == 0
    assert await run(until + timedelta(hours=2)) == 1
    assert (await env["db"].get_booking(booking["id"])).cancelled_by == "unpaid"


async def test_waiting_time_is_up_to_the_master(env, api):
    master, boot, day = await prepaid(env, api, hours=0)
    booking = await book_api(api, CLIENT, boot, day, start=960)
    assert booking["pay_until"] is None and "отменится" not in texts(env, CLIENT)[-1]
    await master.put("/account/prepay", {**TERMS, "hours": 24})
    assert (await master.get("/bootstrap"))["account"]["prepay"]["hours"] == 24
    assert (await env["db"].get_booking(booking["id"])).pay_until is None, "срок у прежних записей не меняется"


async def test_prepayment_is_reminded_once(env, api):
    _master, boot, day = await prepaid(env, api, hours=0)
    booking = await book_api(api, CLIENT, boot, day)
    db, settings, s = env["db"], env["settings"], env["session"]
    noon = datetime.now(settings.tz).replace(hour=12, minute=0)
    created = lambda **ago: db.conn.execute("UPDATE bookings SET created_at=?", (
        (noon - timedelta(**ago)).astimezone(timezone.utc).isoformat(timespec="seconds"),))
    nudge = lambda now=noon: check_prepay(env["bot"], db, settings, SALON, now)
    await created(hours=1)
    assert await nudge() == 0
    await created(hours=4)
    assert await nudge(noon.replace(hour=23)) == 0
    assert await nudge() == 1 and await nudge() == 0
    assert "Запись ждёт предоплату" in texts(env, CLIENT)[-1] and "4149" in texts(env, CLIENT)[-1]
    await person(env, CLIENT).press("Перевод сделан")
    assert (await db.get_booking(booking["id"])).prepay_state == "sent"


async def test_prepayment_in_chat(env, api):
    _master, boot, _day = await prepaid(env, api, who="new")
    client, s = person(env, CLIENT), env["session"]
    await (await enter(api, CLIENT, boot)).put("/settings", {"color": ""})
    await client.send("/book")
    await client.press("Маникюр Анна")
    await client.press("Далее")
    await client.press("Завтра" if today(env["settings"]).weekday() != 5 else "Пн")
    await client.press("12:00")
    await client.send("Лена")
    await client.send("+357 99 000000")
    assert "Предоплата 10 €: куда перевести, пришлю сразу после записи" in texts(env, CLIENT)[-1]
    await client.press("Подтвердить")
    assert "Переведите мастеру предоплату 10 €" in texts(env, CLIENT)[-1]
    await client.send("/my")
    assert "ждём перевод" in texts(env, CLIENT)[-1] and "<code>4149 4999 1234 5678</code>" in texts(env, CLIENT)[-1]
    await client.press("Перевод сделан")
    assert "Клиент перевёл" in texts(env, ANNA)[-1]


# ── не пришёл ────────────────────────────────────────────────────────────


async def test_no_show_changes_the_numbers(env, api):
    master, boot = await signup(api, ANNA, "Анна")
    db, salon = env["db"], boot["place"]
    b_id = await visit(env, salon, 1)
    await visit(env, salon, 40, price=30)
    future = await visit(env, salon, -3)
    await master.post(f"/bookings/{future}/no-show", status=409)       # визит ещё не начался
    data = await master.post(f"/bookings/{b_id}/no-show")
    assert data["booking"]["no_show"] and data["booking"]["no_shows"] == 1
    await master.post(f"/bookings/{b_id}/no-show", status=409)

    person_ = (await master.get("/clients"))["clients"][0]
    assert (person_["visits"], person_["spent"], person_["no_shows"]) == (2, 55, 1)   # прошлый и будущий
    day = (await master.get(f"/days?from={data['booking']['day']}&n=1"))["days"][0]
    assert day["clients"] == 0 and day["revenue"] == 0 and day["bookings"][0]["no_show"]
    evening = datetime.now(env["settings"].tz).replace(hour=15, minute=0)
    assert await send_after_visit(env["bot"], db, env["settings"], SALON, evening) == 0   # отзыв не просим

    # мастер ошибся — всё возвращается
    data = await master.post(f"/bookings/{b_id}/came")
    assert not data["booking"]["no_show"] and data["booking"]["no_shows"] == 0
    assert await send_after_visit(env["bot"], db, env["settings"], SALON, evening) == 1


async def test_prepaid_no_show_keeps_the_prepayment(env, api):
    master, boot = await signup(api, ANNA, "Анна")
    b_id = await visit(env, boot["place"], 1, prepay=10)
    await env["db"].set_prepay_state(b_id, "got", from_states=("asked",))
    data = await master.post(f"/bookings/{b_id}/no-show")
    assert (await master.get(f"/days?from={data['booking']['day']}&n=1"))["days"][0]["revenue"] == 10
    await enter(api, CLIENT, boot)
    await book_api(api, CLIENT, boot, working_day(env["settings"]).isoformat())
    assert "Раньше не пришёл: 1 раз" in texts(env, ANNA)[-1]


# ── «Заполнить окошки» ───────────────────────────────────────────────────


@pytest.fixture
def daytime(monkeypatch):
    monkeypatch.setattr(fill, "AWAKE", range(24))


async def regular(env, salon, user_id, ago, name="Лена", service="1", **over):
    start = 480 + 60 * (user_id % 10)
    return await visit(env, salon, ago, user_id=user_id, client_name=name, service_id=service, start_min=start,
                       phone=f"+3579900{user_id:04d}", **over)


def texts(env, user_id: int) -> list[str]:
    """Сообщения человеку; неразрывные пробелы в суммах и датах — как обычные."""
    return [text.replace("\u00a0", " ") for text in env["session"].texts_to(user_id)]


async def test_free_day_is_offered_to_those_who_are_due(env, api, daytime):
    master, boot = await signup(api, ANNA, "Анна")
    db, s, salon, day = env["db"], env["session"], boot["place"], working_day(env["settings"]).isoformat()
    service = boot["services"][0]["id"]                                  # повторять через 21 день
    await regular(env, salon, CLIENT, 25, service=service)
    await regular(env, salon, CLIENT + 1, 5, "Рано", service=service)
    await regular(env, salon, CLIENT + 2, 25, "Уже записана", service=service)
    await regular(env, salon, CLIENT + 2, -5, "Уже записана", service=service)
    await regular(env, salon, CLIENT + 3, 25, "Просила не звать", service=service)
    await db.set_no_return(CLIENT + 3)
    await regular(env, salon, CLIENT + 4, 25, "Не пришла", service=service)
    await db.conn.execute("UPDATE bookings SET no_show=1 WHERE client_name='Не пришла'")
    await regular(env, salon, 0, 25, "По телефону", service=service)      # бот не может ей написать
    vera, vera_boot = await signup(api, VERA, "Вера")
    await regular(env, vera_boot["place"], CLIENT + 5, 25, "Чужая", service=vera_boot["services"][0]["id"])

    found = await master.get(f"/account/fill?day={day}")
    assert [c["name"] for c in found["clients"]] == ["Лена"] and found["others"] == 4 and found["awake"]
    await (await enter(api, CLIENT, boot)).post("/account/fill", {"day": day}, status=403)
    s.reset()
    assert (await master.post("/account/fill", {"day": day}))["sent"] == 1
    assert (await master.post("/account/fill", {"day": day}))["sent"] == 0       # чаще раза в неделю не зовём
    assert "Лена, мастер Анна приглашает вас снова" in texts(env, CLIENT)[-1]
    assert not any(s.sent_to(CLIENT + i) for i in range(1, 6))

    client = person(env, CLIENT)
    assert len([b for b in client.buttons() if ":" in b.text]) == fill.MAX_TIMES
    await client.press("10:00")
    booking = (await master.get("/pending"))["bookings"][0]
    assert (booking["day"], booking["start"], booking["source"], booking["name"]) == (day, 600, "fill", "Лена")
    assert "Из приглашения на свободное время" in texts(env, ANNA)[-1]


async def test_offered_time_can_be_taken_by_another(env, api, daytime):
    master, boot = await signup(api, ANNA, "Анна", hours=[600, 660], services=[{"title": "Маникюр", "price": 25, "duration": 60}])
    db, salon, day, service = env["db"], boot["place"], working_day(env["settings"]).isoformat(), boot["services"][0]["id"]
    for i in range(8):
        await regular(env, salon, CLIENT + i, 60 + i, f"Клиент {i}", service=service)
    assert (await master.post("/account/fill", {"day": day}))["sent"] == fill.PER_PLACE     # место одно — всех не зовём
    await person(env, CLIENT).press("10:00")
    await person(env, CLIENT + 1).press("10:00")
    assert "Это время уже заняли" in texts(env, CLIENT + 1)[-1]
    await person(env, CLIENT + 2).press("Не напоминать")
    assert await db.no_return(CLIENT + 2)
    # записался сам после приглашения — тоже засчитали
    sql = "SELECT source FROM bookings WHERE user_id=? ORDER BY id DESC LIMIT 1"
    await book_api(api, CLIENT + 3, boot, working_day(env["settings"], 4).isoformat(), start=600)
    async with db.conn.execute(sql, (CLIENT + 3,)) as cur:
        assert (await cur.fetchone())[0] == "fill"
    for b in (await master.get("/pending"))["bookings"]:
        await master.post(f"/bookings/{b['id']}/confirm")
    now = ((today(env["settings"]) + timedelta(days=20)).isoformat(), 0)
    assert earned.count(await db.brought(salon, "EUR"), now)["fill"]["visits"] == 2


async def test_nobody_is_written_to_at_night(env, api, monkeypatch):
    monkeypatch.setattr(fill, "AWAKE", ())
    master, _boot = await signup(api, ANNA, "Анна")
    day = working_day(env["settings"]).isoformat()
    assert (await master.get(f"/account/fill?day={day}")) == {"awake": False, "others": 0, "clients": []}
    assert "поздно" in (await master.post("/account/fill", {"day": day}, status=400))["error"]


def test_times_are_spread_over_the_day():
    assert fill.pick_times([600, 630]) == [600, 630]
    assert fill.pick_times(list(range(600, 1200, 30))) == [600, 720, 840, 930, 1050, 1170]


# ── перенос из заметок ───────────────────────────────────────────────────

NOTES = Salon(id=1, name="", master="", tagline="", address="", directions=None, latitude=None, longitude=None, phone="",
              telegram=None, instagram=None, schedule={}, currency="EUR", services=tuple(
                  Service(str(i), title, 20, 60, "tag", None) for i, title in enumerate(
                      ("Маникюр", "Маникюр + гель-лак", "Педикюр", "Брови: коррекция и окрашивание"), 1)))


@pytest.mark.parametrize("line, name, day, start, services, rest", [
    ("Аня, 15 января, 14:00, маникюр", "Аня", "2027-01-15", 840, "1", {}),
    ("15.01 16.30 Оля педик 25€", "Оля", "2027-01-15", 990, "3", {"price": 25}),
    ("Лена 89991234567 16.01 в 14 маникюр с покрытием гель-лаком 2 500 р", "Лена", "2027-01-16", 840, "2",
     {"phone": "+7 999 123-45-67", "price": 2500}),
    ("8 999 123-45-67 5 мая Катя", "Катя", "2026-05-05", None, "", {"phone": "+7 999 123-45-67"}),
    ("Катя 99 123456 завтра 10:00", "Катя", "2026-12-30", 600, "", {"phone": "+35799123456"}),
    ("Оленка, 15 січня о 14:00, манікюр", "Оленка", "2027-01-15", 840, "1", {}),
    ("Anna, January 15th, 2 pm", "Anna", "2027-01-15", 840, "", {}),
    ("в пятницу Женя 18:00 маникюр + педикюр", "Женя", "2027-01-01", 1080, "1,3", {}),
    ("Ира 14 января 12-14 брови", "Ира", "2027-01-14", 720, "4", {"duration": 120}),
    ("2) Вика — аллергия на лак", "Вика", None, None, "", {"note": "аллергия на лак"}),
    ("20.12.2026 Инна, маникюр, постоянная клиентка", "Инна", "2026-12-20", None, "1", {"note": "постоянная клиентка"}),
    ("Марина, послезавтра в 3", "Марина", "2026-12-31", 900, "", {}),
    ("Юля 14:00 цвет 245", "Юля", None, 840, "", {"note": "цвет 245", "price": 0}),
    ("Мария Иванова", "Мария Иванова", None, None, "", {}),
    ("просто какой-то текст без имени", "", None, None, "", {}),
])
def test_line_from_notes(line, name, day, start, services, rest):
    row, _header = importer.parse_line(line, None, date(2026, 12, 29), NOTES)
    assert (row.name, row.day, row.start, ",".join(row.services)) == (name, day, start, services)
    assert {k: getattr(row, k) for k in rest} == rest


def test_date_above_the_lines():
    rows = importer.parse("Мои записи:\n\nПт, 16 января\n10.00 Света маник\n12:30 Юля\n17 января:\n14.10 Ира\n18.01 Оля 9:00",
                          date(2026, 12, 29), NOTES)
    assert [(r.name, r.day, r.start) for r in rows] == [
        ("Света", "2027-01-16", 600), ("Юля", "2027-01-16", 750), ("Ира", "2027-01-17", 850), ("Оля", "2027-01-18", 540)]


def test_titles_and_contacts_in_a_mixed_list():
    """«Мои записи» — не клиент, а строка с телефоном под чужой датой — просто контакт."""
    rows = importer.parse("Мои записи\n01.01\n9:00 Аня маникюр\nЛена +35799000501\nНастя\nВера 20 декабря педикюр\nДина\n12:00 Мила",
                          date(2026, 12, 29), NOTES)
    assert [(r.name, r.day, r.start) for r in rows] == [
        ("Аня", "2027-01-01", 540), ("Лена", None, None), ("Настя", "2027-01-01", None), ("Вера", "2026-12-20", None),
        ("Дина", None, None), ("Мила", "2027-01-01", 720)]
    for title in ("Клиенты", "Мої записи на тиждень", "My clients", "15 января"):
        assert importer.parse(title, date(2026, 12, 29), NOTES) == []


async def test_notes_become_bookings_and_clients(env, api):
    master, boot = await signup(api, ANNA, "Анна")
    d = working_day(env["settings"])
    past = today(env["settings"]) - timedelta(days=10)
    await book_api(api, CLIENT, boot, d.isoformat(), start=720)
    text = "\n".join((
        f"Аня {d:%d.%m.%Y} 10:00 маникюр 30 €, аллергия на лак", f"Оля {d:%d.%m.%Y} 12:30 педикюр",
        f"Ира {past:%d.%m.%Y} педикюр", "Света +357 99 222333", f"Катя {d:%d.%m.%Y}", "14:00"))
    rows = (await master.post("/account/import", {"text": text, "service": boot["services"][1]["id"]}))["rows"]
    assert [r["kind"] for r in rows] == ["visit", "client", "past", "client", "client", "skip"]
    assert rows[0]["price"] == 30 and rows[0]["title"] == "Маникюр Анна" and rows[2]["price"] == 35
    assert "занято: Лена" in rows[1]["problem"] and "Нет времени" in rows[4]["problem"] and rows[5]["problem"]
    assert (await master.get("/clients"))["clients"][0]["name"] == "Лена"          # пока ничего не сохранили

    sent = len(env["session"].calls)
    await master.post("/account/import", {"text": text, "save": True})
    clients = {c["name"]: c for c in (await master.get("/clients"))["clients"]}
    assert set(clients) == {"Аня", "Оля", "Ира", "Света", "Катя", "Лена"} and len(env["session"].calls) == sent
    assert clients["Аня"]["next"]["start"] == 600 and clients["Аня"]["note"] == "аллергия на лак"
    assert clients["Ира"]["last"] == past.isoformat() and clients["Света"]["phone"] == "+35799222333"
    # тот же список ещё раз ничего не удвоит, а чужому мастеру ничего не видно
    again = (await master.post("/account/import", {"text": text}))["rows"]
    assert [r["kind"] for r in again][:4] == ["same", "client", "same", "same"]
    vera, _ = await signup(api, VERA, "Вера")
    assert (await vera.get("/clients"))["clients"] == []
    assert (await master.get("/bootstrap"))["account"]["subscription"]["made"]["visits"] == 0   # это не заслуга бота

    await master.post("/account/import", {"text": " "}, status=400)
    await master.post("/account/import", {"text": "а" * 20_001}, status=400)
    await (await enter(api, CLIENT, boot)).post("/account/import", {"text": text}, status=403)


# ── итог перед оплатой ───────────────────────────────────────────────────


async def test_summary_before_the_trial_ends(env, api):
    master, boot = await signup(api, ANNA, "Анна")
    db, s, settings, salon = env["db"], env["session"], env["settings"], boot["place"]
    noon = datetime.now(settings.tz).replace(hour=12, minute=0)

    async def notice(**left):
        until = (noon + timedelta(**left)).astimezone(timezone.utc).isoformat(timespec="seconds")
        await db.conn.execute("UPDATE masters SET paid_until=?, warned=NULL", (until,))
        s.reset()
        await send_subscription_notices(env["bot"], db, settings, noon)
        return texts(env, ANNA)

    assert await notice(days=2, hours=5) == []
    assert "Записей пока не было. Отправьте клиентам свою ссылку" in (await notice(days=2))[0]
    await visit(env, salon, 2)
    await visit(env, salon, 1, price=1000, source="wait")
    await visit(env, salon, 3, price=7, status="cancelled")
    await visit(env, salon, 3, price=9, source="import")
    text = (await notice(days=2))[0]
    assert "За пробный период: <b>2 записи на 1 025 €</b>" in text and "Zabook вернул вам 1 000 €" in text and "15 €" in text
    assert (await master.get("/bootstrap"))["account"]["subscription"]["made"] == {"visits": 2, "sum": 1025, "trial": True}
    await db.conn.execute("UPDATE masters SET paid=1")
    await db.conn.execute("UPDATE bookings SET created_at='2020-01-01T00:00:00+00:00' WHERE source='wait'")
    assert "За последние 30 дней: <b>1 запись на 25 €</b>" in (await notice(days=1))[0]
    with use_lang("en"):
        assert (await master.get("/bootstrap"))["account"]["subscription"]["made"]["visits"] == 1


async def test_old_database_gets_new_columns(tmp_path):
    path = tmp_path / "old.db"
    db = Database(str(path))
    await db.connect()
    await db.close()
    raw = sqlite3.connect(path)
    for column in ("prepay", "prepay_state", "prepay_asked", "no_show"):
        raw.execute(f"ALTER TABLE bookings DROP COLUMN {column}")
    raw.execute("ALTER TABLE return_calls DROP COLUMN kind")
    raw.executescript("DROP TABLE prepay; DROP TABLE known_clients;")
    raw.execute("""INSERT INTO bookings(user_id, client_name, phone, service_id, service_title, price, duration, day, start_min,
                   end_min, status, created_at, updated_at) VALUES (1, 'Лена', '1', '1', 'Маникюр', 5, 60, '2026-01-01', 600, 660,
                   'confirmed', '2026-01-01', '2026-01-01')""")
    raw.commit()
    raw.close()
    db = Database(str(path))
    await db.connect()
    b = await db.get_booking(1)
    assert (b.client_name, b.prepay, b.prepay_state, b.no_show, b.income) == ("Лена", 0, None, 0, 5)
    assert await db.set_no_show(1, True) and (await db.get_booking(1)).income == 0
    assert await db.prepay(1) is None and await db.called_back(0, 1, "2020") is None
    await db.close()
