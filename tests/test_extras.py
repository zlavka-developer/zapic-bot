"""Лист ожидания, карта с лапками, фото работ, картинка для сторис и заметки о клиентах."""

import sqlite3
from datetime import datetime, timedelta

from aiogram.methods import SendMessage, SendPhoto

from bot import earned, gallery, paws
from bot.db import Database, PawCard
from bot.salon import SALON
from bot.scheduler import check_waitlist, send_after_visit, send_subscription_notices
from bot.ui import today
from bot.utils import now_local, start_dt, utc_ago_iso
from tests.test_accounts import ANNA, CLIENT, VERA, api, book_api, code_of, form, person, signup  # noqa: F401
from tests.test_web import working_day

JPEG = b"\xff\xd8\xff\xe0" + b"photo" * 20 + b"\xff\xd9"
CONTACTS = {"name": "Оля", "phone": "+357 99 111111"}


async def tiny_day(env, api):
    """День из одного часа: одна запись — и он полностью занят."""
    master, boot = await signup(api, ANNA, "Анна", hours=[600, 660],
                                services=[{"title": "Маникюр Анна", "price": 25, "duration": 60}])
    day = working_day(env["settings"]).isoformat()
    booking = await book_api(api, CLIENT, boot, day, start=600)
    return master, boot, day, booking


async def enter(api, user_id, boot):
    client = await api(user_id)
    await client.put("/place", {"to": code_of(boot)})
    return client


async def wait_for(api, user_id, boot, day, **kw):
    client = await enter(api, user_id, boot)
    await client.post("/client/waits", {"services": [boot["services"][0]["id"]], "day": day, **CONTACTS}, **kw)
    return client


def offers(env, user_id: int) -> list[SendMessage]:
    return [c for c in env["session"].sent_to(user_id) if isinstance(c, SendMessage) and "Освободилось время" in c.text]


# ── лист ожидания ────────────────────────────────────────────────────────


async def test_freed_time_goes_to_the_first_who_taps(env, api):
    master, boot, day, booking = await tiny_day(env, api)
    service = boot["services"][0]["id"]
    olya = await enter(api, CLIENT + 1, boot)
    row = next(d for d in (await olya.get(f"/client/slots?services={service}"))["days"] if d["day"] == day)
    assert row["starts"] == [] and row["can_wait"] and row["wait"] is None
    await wait_for(api, CLIENT + 1, boot, day)
    await wait_for(api, CLIENT + 2, boot, day)

    row = next(d for d in (await olya.get(f"/client/slots?services={service}"))["days"] if d["day"] == day)
    assert row["wait"]
    mine = (await olya.get("/client/bookings"))["waits"]
    assert [(w["day"], w["title"]) for w in mine] == [(day, "Маникюр Анна")]
    days = {d["day"]: d for d in (await master.get("/days"))["days"]}
    assert days[day]["waiting"] == ["Оля", "Оля"]

    # клиент отменил: обоим сразу пришло время, мастер видит, что их уже позвали
    await (await api(CLIENT)).post(f"/client/bookings/{booking['id']}/cancel")
    assert len(offers(env, CLIENT + 1)) == len(offers(env, CLIENT + 2)) == 1 and not offers(env, CLIENT)
    assert "ждал этот день: 2" in env["session"].texts_to(ANNA)[-1]

    # второе сообщение об одном и том же не приходит
    assert await check_waitlist(env["bot"], env["db"], env["settings"], SALON) == 0

    first, second = person(env, CLIENT + 1), person(env, CLIENT + 2)
    await first.press("10:00")
    assert "Заявка отправлена" in env["session"].texts_to(CLIENT + 1)[-1]
    taken = (await master.get("/pending"))["bookings"][0]
    assert taken["name"] == "Оля" and taken["source"] == "wait" and taken["start"] == 600
    assert any("Из листа ожидания" in t for t in env["session"].texts_to(ANNA))

    await second.press("10:00")
    assert "уже заняли" in env["session"].texts_to(CLIENT + 2)[-1]
    left = await env["db"].all_waits()
    assert [w.user_id for w in left] == [CLIENT + 2]   # первый записан и больше не ждёт, второй ждёт дальше

    # освободилось снова — второму приходит новое сообщение
    assert await check_waitlist(env["bot"], env["db"], env["settings"], SALON) == 0
    await master.post(f"/bookings/{taken['id']}/decline")
    assert len(offers(env, CLIENT + 2)) == 2
    await second.press("Больше не ждать")
    assert await env["db"].all_waits() == []


async def test_waiting_has_limits(env, api):
    _master, boot, day, _booking = await tiny_day(env, api)
    free = working_day(env["settings"], 4).isoformat()
    await wait_for(api, CLIENT + 1, boot, free, status=409)          # свободное время и так есть
    sunday = today(env["settings"])
    while sunday.weekday() != 6:
        sunday += timedelta(days=1)
    await wait_for(api, CLIENT + 1, boot, sunday.isoformat(), status=409)   # выходной: не освободится

    for i in range(3):
        day_i = (start_dt(day, 0, env["settings"].tz) + timedelta(days=20 + i)).date().isoformat()
        await env["db"].add_wait(salon_id=boot["place"], user_id=CLIENT + 1, username=None, name="Оля", phone="1",
                                 day=day_i, services="1")
    client = await enter(api, CLIENT + 1, boot)
    error = await client.post("/client/waits", {"services": [boot["services"][0]["id"]], "day": day, **CONTACTS}, status=409)
    assert error["code"] == "many"

    # чужое ожидание не снять
    w = (await env["db"].all_waits())[0]
    await (await enter(api, CLIENT + 2, boot)).call("DELETE", f"/client/waits/{w.id}")
    assert len(await env["db"].all_waits()) == 3
    await client.call("DELETE", f"/client/waits/{w.id}")
    assert len(await env["db"].all_waits()) == 2


async def test_opened_hours_reach_the_waiting_list(env, api):
    master, boot, day, _booking = await tiny_day(env, api)
    await wait_for(api, CLIENT + 1, boot, day)
    weekday = (start_dt(day, 0, env["settings"].tz)).weekday()
    await master.put("/schedule/weekly", {"wd": weekday, "hours": [600, 780]})
    assert await check_waitlist(env["bot"], env["db"], env["settings"], SALON) == 1
    assert [b.text for b in person(env, CLIENT + 1).buttons()][:3] == ["11:00", "11:30", "12:00"]

    # прошедшие дни из листа пропадают
    await check_waitlist(env["bot"], env["db"], env["settings"], SALON, now_local(env["settings"].tz) + timedelta(days=9))
    assert await env["db"].all_waits() == []


async def test_stranger_cannot_use_the_offer(env, api):
    _master, boot, day, _booking = await tiny_day(env, api)
    await wait_for(api, CLIENT + 1, boot, day)
    w = (await env["db"].all_waits())[0]
    await env["db"].set_status(1, "cancelled", from_statuses=("pending",))
    thief = person(env, CLIENT + 5)
    await thief.send("/start")
    await thief.press_data(f"hot:take:{w.id}:600")
    await thief.press_data(f"hot:leave:{w.id}:-1")
    assert [x.id for x in await env["db"].all_waits()] == [w.id]
    assert await env["db"].busy_intervals(day, boot["place"]) == []


# ── карта с лапками ──────────────────────────────────────────────────────


async def visit(env, salon_id, days_ago, user_id=CLIENT, phone="+35799000000", **over) -> int:
    d = today(env["settings"]) - timedelta(days=days_ago)
    return await env["db"].create_booking(**{
        "user_id": user_id, "username": None, "client_name": "Лена", "phone": phone, "service_id": "1",
        "service_title": "Маникюр", "price": 25, "duration": 60, "day": d.isoformat(), "start_min": 600,
        "status": "confirmed", "salon_id": salon_id, "currency": "EUR", **over})


async def test_full_paw_card_gives_a_discount(env, api):
    db = env["db"]
    master, boot = await signup(api, ANNA, "Анна")
    salon = boot["place"]
    assert boot["account"]["paws"]["active"] is False and boot["paws"] is None
    await master.put("/account/paws", {"active": True, "goal": 4, "percent": 10}, status=400)
    await master.put("/account/paws", {"active": True, "goal": 3, "percent": 20})
    await db.conn.execute("UPDATE paw_cards SET since=date('now', '-60 day')")

    await visit(env, salon, 30)
    await visit(env, salon, 20)
    client = await enter(api, CLIENT, boot)
    assert (await client.get("/bootstrap"))["paws"] == {"goal": 3, "percent": 20, "count": 2, "ready": False, "booked": None}
    # мастер добавил визит сам, по телефону этого клиента — лапка тоже ставится
    await visit(env, salon, 10, user_id=0, created_by=ANNA)
    await visit(env, salon, 9, user_id=0, created_by=ANNA, phone="+35799777777")   # это другой человек
    assert (await client.get("/bootstrap"))["paws"]["ready"]

    # запись со скидкой: цена уже меньше, в чатах скидка подписана
    day = working_day(env["settings"]).isoformat()
    booking = await book_api(api, CLIENT, boot, day)
    assert booking["price"] == 20 and booking["discount"] == 20
    assert "Скидка 20%" in env["session"].texts_to(CLIENT)[-1] and "Скидка 20%" in env["session"].texts_to(ANNA)[-1]
    state = (await client.get("/client/bookings"))["paws"]
    assert state["booked"] == day and not state["ready"]
    # вторая запись — без скидки: карта одна
    assert (await book_api(api, CLIENT, boot, day, start=900))["price"] == 25
    row = next(c for c in (await master.get("/clients"))["clients"] if c["key"] == "p35799000000")
    assert row["paws"]["booked"] == day and row["visits"] == 5

    # отменил — скидка вернулась
    await client.post(f"/client/bookings/{booking['id']}/cancel")
    assert (await client.get("/client/bookings"))["paws"]["ready"]

    # мастер выключил карту: клиент её не видит, но лапки не потерялись
    await master.put("/account/paws", {"active": False, "goal": 3, "percent": 20})
    assert (await client.get("/bootstrap"))["paws"] is None
    await master.put("/account/paws", {"active": True, "goal": 3, "percent": 20})
    assert (await client.get("/bootstrap"))["paws"]["ready"]


async def test_manual_booking_uses_the_card_by_phone(env, api):
    master, boot = await signup(api, ANNA, "Анна")
    await master.put("/account/paws", {"active": True, "goal": 3, "percent": 50})
    await env["db"].conn.execute("UPDATE paw_cards SET since=date('now', '-60 day')")
    for ago in (30, 20, 10):
        await visit(env, boot["place"], ago, user_id=0, created_by=ANNA)
    body = {"services": [boot["services"][1]["id"]], "day": working_day(env["settings"]).isoformat(), "start": 600, "name": "Лена"}
    assert (await master.post("/bookings", {**body, "phone": "+357 99 000000"}))["booking"]["price"] == 18   # 35 € пополам
    assert (await master.post("/bookings", {**body, "start": 720}))["booking"]["price"] == 35               # без телефона


def test_discounted_visit_starts_a_new_card():
    class B:
        def __init__(self, day, discount=0, status="confirmed"):
            self.day, self.discount, self.status, self.start_min, self.end_min = day, discount, status, 600, 660
    card = PawCard(1, 3, 10, "2026-01-01", 1)
    now = ("2026-03-01", 700)
    done = [B("2026-01-02"), B("2026-01-03"), B("2026-01-04")]
    assert paws.count(card, done, now).ready
    assert paws.count(card, [B("2025-12-31"), *done[1:]], now).count == 2             # до включения карты не считаем
    assert paws.count(card, [*done, B("2026-02-01", 10)], now).count == 0             # скидку уже использовали
    assert paws.count(card, [*done, B("2026-02-01", 10), B("2026-02-02")], now).count == 1
    assert paws.count(card, [*done, B("2026-02-01", 10, "pending")], now).ready       # мастер не ответил — визита не было
    assert paws.count(card, [*done, B("2026-03-01")], ("2026-03-01", 630)).count == 3  # идёт прямо сейчас
    assert paws.with_discount(1999, 15) == 1699


async def test_paw_is_mentioned_after_the_visit(env, api):
    _master, boot = await signup(api, ANNA, "Анна")
    await env["db"].set_paw_card(boot["place"], 5, 10, True, (today(env["settings"]) - timedelta(days=60)).isoformat())
    b_id = await visit(env, boot["place"], 1, start_min=540)
    b = await env["db"].get_booking(b_id)
    when = start_dt(b.day, 0, env["settings"].tz) + timedelta(hours=14)
    assert await send_after_visit(env["bot"], env["db"], env["settings"], SALON, when) == 1
    assert "лапку: 1 из 5" in env["session"].texts_to(CLIENT)[-1]


# ── сколько вернул бот ───────────────────────────────────────────────────


async def test_money_brought_back(env, api):
    """Бот позвал снова, клиент записался сам — после визита деньги видны мастеру. Без приглашения не считаем."""
    db, s, settings = env["db"], env["session"], env["settings"]
    master, boot = await signup(api, ANNA, "Анна")
    salon, d0 = boot["place"], today(settings)
    service = await db.services(salon)
    await db.conn.execute("UPDATE master_services SET repeat_days=21 WHERE salon_id=?", (salon,))
    day = working_day(settings).isoformat()

    async def stats():
        return (await master.get("/bootstrap"))["stats"]["earned"]

    async def booked(b_id):
        return (await db.get_booking(b_id)).source

    assert (await stats())["sum"] == 0 and (await stats())["last"] == []
    old = await db.create_booking(
        user_id=CLIENT, username=None, client_name="Лена", phone="+35799111111", service_id=str(service[0]["id"]),
        service_title="Маникюр Анна", price=25, duration=60, day=(d0 - timedelta(days=21)).isoformat(), start_min=600,
        status="confirmed", salon_id=salon, currency="EUR")
    await db.mark(old, "review_asked")
    assert not await db.called_back(salon, CLIENT, "2000-01-01")
    when = start_dt(d0.isoformat(), 0, settings.tz) + timedelta(hours=14)
    assert await send_after_visit(env["bot"], db, settings, SALON, when) == 1

    first = await book_api(api, CLIENT, boot, day, start=600)
    assert await booked(first["id"]) == "return"
    assert any("Бот позвал снова" in t for t in s.texts_to(ANNA))
    second = await book_api(api, CLIENT, boot, day, start=720)      # одно приглашение — одна запись
    stranger = await book_api(api, CLIENT + 1, boot, day, start=840)
    assert [await booked(b["id"]) for b in (second, stranger)] == [None, None]

    # отменил и записался снова — это всё ещё после приглашения
    for b in (first, second):
        await (await api(CLIENT)).post(f"/client/bookings/{b['id']}/cancel")
    again = await book_api(api, CLIENT, boot, day, start=660)
    assert await booked(again["id"]) == "return"
    assert (await stats())["ahead"]["visits"] == 0                  # мастер ещё не ответил
    await master.post(f"/bookings/{again['id']}/confirm")
    e = await stats()
    assert e["sum"] == 0 and e["ahead"]["visits"] == 1 and e["ahead"]["sum"] == again["price"]

    # визит прошёл
    await db.conn.execute("UPDATE bookings SET day=? WHERE id=?", ((d0 - timedelta(days=1)).isoformat(), again["id"]))
    e = await stats()
    assert e["sum"] == e["back"]["sum"] == e["all"]["sum"] == again["price"] and e["wait"]["visits"] == e["ahead"]["visits"] == 0
    assert e["last"][0]["source"] == "return"

    # чужих денег не видно, а мастеру бот напоминает о них вместе с подпиской
    vera, _vera_boot = await signup(api, VERA, "Вера")
    assert (await vera.get("/bootstrap"))["stats"]["earned"]["sum"] == 0
    ends = datetime.fromisoformat((await db.account(salon)).paid_until)
    s.reset()
    await send_subscription_notices(env["bot"], db, settings, (ends - timedelta(days=2)).replace(hour=10))
    assert "Zabook вернул вам" in s.texts_to(ANNA)[-1]
    assert "Zabook вернул вам" not in "".join(s.texts_to(VERA))


def test_old_calls_and_visits_do_not_count():
    class B:
        client_name = "Лена"

        def __init__(self, day, price, source="wait", end=660):
            self.day, self.price, self.source, self.start_min, self.end_min = day, price, source, 600, end
    now = ("2026-03-31", 660)
    e = earned.count([B("2026-03-31", 10), B("2026-03-31", 1, end=690), B("2026-03-02", 20, "return"), B("2026-03-01", 40)], now)
    assert (e["sum"], e["visits"], e["wait"]["sum"], e["back"]["sum"], e["ahead"]["sum"], e["all"]["sum"]) == (30, 2, 10, 20, 1, 70)
    assert [x["price"] for x in e["last"]] == [10, 20]


async def test_invitation_expires(env):
    db = env["db"]
    await db.add_return_call(5, CLIENT)
    assert await db.called_back(5, CLIENT, utc_ago_iso(timedelta(days=14)))
    assert not await db.called_back(6, CLIENT, utc_ago_iso(timedelta(days=14)))
    await db.conn.execute("UPDATE return_calls SET sent_at=?", (utc_ago_iso(timedelta(days=15)),))
    assert not await db.called_back(5, CLIENT, utc_ago_iso(timedelta(days=14)))


# ── фото работ ───────────────────────────────────────────────────────────


async def send_image(api_, path, data=JPEG, status=200):
    resp = await api_.http.post("/api" + path, headers=api_.headers, data=data)
    body = await resp.json()
    assert resp.status == status, (resp.status, body)
    return body


async def test_photos_and_i_want_the_same(env, api):
    master, boot = await signup(api, ANNA, "Анна")
    service = boot["services"][0]["id"]
    photo = (await send_image(master, f"/account/photos?service={service}"))["photos"][0]
    assert photo["service"] == service
    assert (await send_image(master, "/account/photos"))["photos"][0]["service"] is None
    await send_image(master, "/account/photos", b"<html>", status=400)
    await send_image(master, "/account/photos", b"\xff\xd8\xff" + bytes(gallery.MAX_PHOTO_BYTES), status=413)
    await send_image(master, "/account/photos?service=9999", status=404)

    # картинку видно без подписи Telegram, но только по точному адресу
    resp = await master.http.get(photo["url"])
    assert resp.status == 200 and resp.content_type == "image/jpeg" and await resp.read() == JPEG
    assert (await master.http.get("/photo/nope.jpg")).status == 404

    client = await enter(api, CLIENT, boot)
    mine = await client.get("/bootstrap")
    assert [p["id"] for p in mine["photos"]] == [photo["id"] + 1, photo["id"]] and mine["account"] is None
    await send_image(client, "/account/photos", status=403)
    day = working_day(env["settings"]).isoformat()
    body = {"services": [service], "day": day, "start": 600, **CONTACTS}
    await client.post("/client/bookings", {**body, "photo": photo["id"]})
    await client.post("/client/bookings", {**body, "start": 720, "photo": 777})   # такого фото нет — просто запись
    first, second = (await master.get("/pending"))["bookings"]
    assert first["photo"] == photo["url"] and second["photo"] is None

    # чужие фото не изменить и не удалить
    vera, _ = await signup(api, VERA, "Вера")
    await vera.call("DELETE", f"/account/photos/{photo['id']}", status=404)
    await vera.put(f"/account/photos/{photo['id']}", {"service": None}, status=404)

    # услугу удалили — фото осталось без услуги
    await master.call("DELETE", f"/account/services/{service}")
    left = (await master.call("DELETE", f"/account/photos/{photo['id'] + 1}"))["photos"]
    assert left == [{"id": photo["id"], "url": photo["url"], "service": None}]


async def test_photo_link_is_on_the_card(env, api):
    master = await api(ANNA, webapp_url="https://zabook.example")
    await master.post("/signup", form("Анна"))
    boot = await master.get("/bootstrap")
    photo = (await send_image(master, "/account/photos"))["photos"][0]
    client = await api(CLIENT, webapp_url="https://zabook.example")
    await client.put("/place", {"to": code_of(boot)})
    await client.post("/client/bookings", {"services": [boot["services"][0]["id"]], "photo": photo["id"], "start": 600,
                                           "day": working_day(env["settings"]).isoformat(), **CONTACTS})
    assert f'https://zabook.example{photo["url"]}' in env["session"].texts_to(ANNA)[-1]


# ── картинка для сторис ──────────────────────────────────────────────────


async def test_story_goes_to_chat_or_gets_a_link(env, api):
    master, boot = await signup(api, ANNA, "Анна")
    await send_image(master, "/account/story?to=chat")
    photo = env["session"].sent_to(ANNA)[-1]
    assert isinstance(photo, SendPhoto) and boot["account"]["link"] in photo.caption and photo.photo.data == JPEG
    await send_image(master, "/account/story", status=503)          # адреса приложения нет — ссылку не дать

    public = await api(ANNA, webapp_url="https://zabook.example/?x=1")
    url = (await send_image(public, "/account/story"))["url"]
    assert url.startswith("https://zabook.example/story/")
    resp = await public.http.get(url.removeprefix("https://zabook.example"))
    assert resp.status == 200 and await resp.read() == JPEG
    await send_image(await api(CLIENT), "/account/story", status=403)


def test_stories_are_forgotten(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(gallery.time, "monotonic", lambda: clock[0])
    stories = gallery.Stories()
    names = [stories.add(JPEG) for _ in range(gallery.MAX_STORIES + 1)]
    assert stories.get(names[0]) is None and stories.get(names[-1]) == JPEG
    clock[0] += gallery.STORY_SECONDS
    assert stories.get(names[-1]) is None


# ── заметки ──────────────────────────────────────────────────────────────


async def test_notes_are_seen_only_by_the_master(env, api):
    master, boot = await signup(api, ANNA, "Анна")
    day = working_day(env["settings"]).isoformat()
    booking = await book_api(api, CLIENT, boot, day)
    key = (await master.get("/clients"))["clients"][0]["key"]
    secret = "Аллергия на акрил.\nФорма: миндаль"
    assert (await master.put("/clients/note", {"client": key, "note": f"  {secret} "}))["note"] == secret
    assert (await master.get("/clients"))["clients"][0]["note"] == secret
    assert (await master.get("/pending"))["bookings"][0]["note"] == secret

    client = await api(CLIENT)
    seen = str(await client.get("/client/bookings")) + str(await client.get("/bootstrap"))
    seen += "".join(env["session"].texts_to(CLIENT)) + str(booking)
    assert "Аллергия" not in seen
    await client.put("/clients/note", {"client": key, "note": "взлом"}, status=403)
    # у другого мастера с тем же клиентом заметки нет
    vera, vera_boot = await signup(api, VERA, "Вера")
    await book_api(api, CLIENT, vera_boot, day)
    assert (await vera.get("/clients"))["clients"][0]["note"] == ""

    for bad in ({"client": "x1", "note": "a"}, {"client": key, "note": 5}, {"client": None, "note": "a"}):
        await master.put("/clients/note", bad, status=400)
    assert len((await master.put("/clients/note", {"client": key, "note": "я" * 900}))["note"]) == 500
    await master.put("/clients/note", {"client": key, "note": "  "})
    assert await env["db"].notes(-boot["place"]) == {}


# ── обновление старой базы ───────────────────────────────────────────────


async def test_old_database_gets_new_columns(tmp_path):
    path = tmp_path / "bot.db"
    db = Database(str(path))
    await db.connect()
    for column in ("discount", "source", "photo_id"):
        await db.conn.execute(f"ALTER TABLE bookings DROP COLUMN {column}")
    for table in ("client_notes", "waitlist", "paw_cards", "photos"):
        await db.conn.execute(f"DROP TABLE {table}")
    await db.close()
    con = sqlite3.connect(path)
    con.execute("""INSERT INTO bookings(user_id, client_name, phone, service_id, service_title, price, duration, day,
                   start_min, end_min, created_at) VALUES (1, 'А', '1', '1', 'М', 10, 60, '2026-01-01', 600, 660, 'x')""")
    con.commit()
    con.close()
    db = Database(str(path))
    await db.connect()
    b = await db.get_booking(1)
    assert (b.discount, b.source, b.photo_id) == (0, None, None) and await db.photos(1) == []
    await db.close()
