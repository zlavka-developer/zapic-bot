"""Несколько кабинетов у одного мастера: переключение, общая подписка, общий ключ и общее занятое время."""

import sqlite3
from dataclasses import replace
from datetime import date, timedelta

import pytest

from bot import accounts as A
from bot.db import Database, SlotTaken
from bot.scheduler import send_subscription_notices
from tests.conftest import MASTER_ID
from tests.test_accounts import ANNA, CLIENT, LOBBY, VERA, api, book_api, code_of, form, person  # noqa: F401
from tests.test_web import working_day

NEW = 777
WEEK = [0, 1, 2, 3, 4, 5, 6]


def cab(name, master="Анна", **over):
    return {**form(master, **over), "name": name}


async def two(api, second="Анна", **over):
    """Анна с двумя кабинетами: ногти и ресницы. Открыт второй."""
    anna = await api(ANNA, **LOBBY)
    await anna.post("/signup", cab("Ногти", days=WEEK))
    nails = await anna.get("/bootstrap")
    await anna.post("/signup", cab("Ресницы", second, days=WEEK, **over))
    return anna, nails, await anna.get("/bootstrap")


async def slots_of(api, code, day, uid=CLIENT):
    client = await api(uid, **LOBBY)
    await client.put("/place", {"to": code})
    boot = await client.get("/bootstrap")
    days = (await client.get(f"/client/slots?services={boot['services'][0]['id']}"))["days"]
    return next((d["starts"] for d in days if d["day"] == day), []), client, boot


async def test_second_cabinet_and_switching(env, api):
    anna, nails, lashes = await two(api)
    assert nails["cabinets"] == [] and nails["can_add"]
    assert nails["place"] != lashes["place"] and lashes["role"] == "master"
    assert [c["name"] for c in lashes["cabinets"]] == ["Ногти", "Ресницы"]
    assert nails["account"]["link"] != lashes["account"]["link"]

    # у каждого кабинета свои услуги, профиль, кошка и записи
    await anna.post("/account/services", {"title": "Ламинирование", "price": 40, "duration": 60})
    await anna.put("/settings", {"cat": "mono"})
    await anna.put("/place", {"to": nails["place"]})
    boot = await anna.get("/bootstrap")
    assert boot["place"] == nails["place"] and boot["can_master"] and boot["role"] == "master"
    assert len(boot["services"]) == 2 and boot["salon"]["look"] == ""

    # заявка в соседний кабинет видна числом, а в чате подписана
    env["session"].reset()
    day = working_day(env["settings"]).isoformat()
    await book_api(lambda u: api(u, **LOBBY), CLIENT, lashes, day)
    assert {c["name"]: c["pending"] for c in (await anna.get("/pending"))["cabinets"]} == {"Ногти": 0, "Ресницы": 1}
    assert "Ресницы" in env["session"].texts_to(ANNA)[0].splitlines()[0]
    assert (await anna.get("/pending"))["bookings"] == []

    # «Мой кабинет» из чужой записи открывает тот, где мастер был последним
    vera = await api(VERA, **LOBBY)
    await vera.post("/signup", form("Вера"))
    await anna.put("/place", {"to": code_of(await vera.get("/bootstrap"))})
    boot = await anna.get("/bootstrap")
    assert boot["role"] == "client" and boot["mine"]["id"] == nails["place"] and len(boot["cabinets"]) == 2
    await anna.put("/place", {"to": (await vera.get("/bootstrap"))["place"]})   # к Вере Анна заходила — но только клиентом
    assert not (await anna.get("/bootstrap"))["can_master"]
    await vera.put("/place", {"to": nails["place"]}, status=404)


async def test_limit_and_double_tap(env, api):
    anna = await api(ANNA, **LOBBY)
    for i in range(A.MAX_CABINETS):
        for _tap in range(2):   # ответ потерялся, и мастер нажал ещё раз
            await anna.post("/signup", cab(f"Кабинет {i}"))
    assert len(await env["db"].accounts_of(ANNA)) == A.MAX_CABINETS
    assert not (await anna.get("/bootstrap"))["can_add"]
    assert "Больше 5" in (await anna.post("/signup", cab("Лишний"), status=400))["error"]
    assert len((await anna.get("/bootstrap"))["services"]) == 2


async def test_one_subscription_for_all(env, api):
    db, settings = env["db"], replace(env["settings"], **LOBBY)
    anna, nails, lashes = await two(api)
    ids = [nails["place"], lashes["place"]]
    assert nails["account"]["subscription"]["until"] == lashes["account"]["subscription"]["until"]
    assert len({(await db.account(i)).paid_until for i in ids}) == 1

    # закончилась — один раз на человека, а не на каждый кабинет
    await db.conn.execute("UPDATE masters SET paid_until='2020-01-01T00:00:00+00:00'")
    env["session"].reset()
    for _again in range(2):
        await send_subscription_notices(env["bot"], db, settings)
    said = env["session"].texts_to(ANNA)
    assert len(said) <= 1   # ночью бот молчит
    _slots, client, boot = await slots_of(api, code_of(nails), working_day(settings).isoformat())
    assert not boot["salon"]["open"]

    # продлили из любого — открылись все; новый кабинет дней не добавляет
    await A.extend(env["bot"], db, settings, await db.account(ids[1]))
    assert len({(await db.account(i)).paid_until for i in ids}) == 1
    for i in ids:
        await anna.put("/place", {"to": i})
        assert (await anna.get("/bootstrap"))["account"]["subscription"]["state"] == "active"
    await anna.post("/signup", cab("Третий"))
    third = await anna.get("/bootstrap")
    assert third["account"]["subscription"] == {**(await anna.get("/bootstrap"))["account"]["subscription"], "state": "active"}
    assert (await db.account(third["place"])).paid_until == (await db.account(ids[0])).paid_until


async def test_one_key_opens_all(env, api):
    db = env["db"]
    A._wrong_keys.clear()
    anna, nails, lashes = await two(api)
    key = await anna.get("/account/key")
    assert key["names"] == ["Ногти", "Ресницы"]
    new = await api(NEW, **LOBBY)
    env["session"].reset()
    assert (await new.post("/enter", {"key": key["key"]}))["names"] == ["Ресницы", "Ногти"]   # открыт тот же, что был
    boot = await new.get("/bootstrap")
    assert boot["place"] == lashes["place"] and len(boot["cabinets"]) == 2
    assert (await anna.get("/bootstrap"))["lobby"]
    said = env["session"].texts_to(ANNA)
    assert len(said) == 1 and "Ногти, Ресницы" in said[0]

    # новый ключ — тоже для всех сразу
    await anna.post("/enter", {"key": key["key"]})
    await db.conn.execute("UPDATE masters SET created_at='2026-01-01T00:00:00+00:00'")
    fresh = (await anna.post("/account/key"))["key"]
    assert {(await db.account(b["place"])).key for b in (nails, lashes)} == {fresh}
    await new.post("/enter", {"key": key["key"]}, status=400)


async def test_same_master_is_busy_in_both(env, api):
    """Один человек не может делать ногти и ресницы одновременно."""
    db = env["db"]
    anna, nails, lashes = await two(api)
    day = working_day(env["settings"]).isoformat()
    before, _client, _boot = await slots_of(api, code_of(nails), day, 602)
    booking = await book_api(lambda u: api(u, **LOBBY), CLIENT, lashes, day, start=840)
    after, other, boot = await slots_of(api, code_of(nails), day, 602)
    assert 840 in before and not {810, 840, 870} & set(after) and 780 in after and 900 in after
    await other.post("/client/bookings", {"services": [boot["services"][0]["id"]], "day": day, "start": 840,
                                          "name": "Оля", "phone": "+357 99 000000"}, status=409)

    await anna.put("/place", {"to": nails["place"]})
    seen = next(d for d in (await anna.get("/days"))["days"] if d["day"] == day)
    assert seen["bookings"] == [] and seen["elsewhere"] == [[840, 900, "Ресницы"]] and [600, 840] in seen["free"]
    await anna.put("/place", {"to": lashes["place"]})
    await anna.post(f"/bookings/{booking['id']}/decline")   # отказали — время снова свободно в обоих
    assert (await slots_of(api, code_of(nails), day, 602))[0] == before


async def test_another_master_is_not_busy(env, api):
    """Во втором кабинете работает другой человек: у него своё время."""
    _anna, nails, lashes = await two(api, "Вера")
    day = working_day(env["settings"]).isoformat()
    await book_api(lambda u: api(u, **LOBBY), CLIENT, lashes, day, start=840)
    assert 840 in (await slots_of(api, code_of(nails), day, 602))[0]


async def test_busy_time_in_another_time_zone(env, api):
    """Москва и Кипр: одно и то же время на часах разное."""
    db = env["db"]
    _anna, nails, lashes = await two(api, tz="Asia/Almaty")
    day = working_day(env["settings"])
    here, there = await db.get_tz(-nails["place"]), await db.get_tz(-lashes["place"])
    assert here == "Europe/Moscow" and there == "Asia/Almaty"
    common = dict(user_id=0, username=None, client_name="Оля", phone="", service_id="1", service_title="x", price=1)
    await db.create_booking(**common, duration=60, day=day.isoformat(), start_min=600, salon_id=lashes["place"])
    found = await db.busy_intervals(day.isoformat(), nails["place"])
    assert found == [(480, 540)]   # 10:00 в Алматы — это 8:00 в Москве
    with pytest.raises(SlotTaken):
        await db.create_booking(**common, duration=60, day=day.isoformat(), start_min=510, salon_id=nails["place"])

    # визит через полночь занимает время в обоих днях
    before = (day - timedelta(days=1)).isoformat()
    await db.create_booking(**common, duration=120, day=day.isoformat(), start_min=60, salon_id=lashes["place"])
    assert (1380, 1440) in await db.busy_intervals(before, nails["place"])
    assert (0, 60) in await db.busy_intervals(day.isoformat(), nails["place"])


async def test_close_one_of_cabinets(env, api):
    db = env["db"]
    A._wrong_keys.clear()
    anna, nails, lashes = await two(api)
    key = (await anna.get("/account/key"))["key"]
    day = working_day(env["settings"]).isoformat()
    booking = await book_api(lambda u: api(u, **LOBBY), CLIENT, lashes, day)
    error = (await anna.delete("/account", status=400))["error"]
    assert "записи: 1" in error
    await anna.post(f"/bookings/{booking['id']}/decline")
    await anna.delete("/account")
    boot = await anna.get("/bootstrap")
    assert boot["place"] == nails["place"] and boot["cabinets"] == [] and boot["role"] == "master"
    assert "единственный" in (await anna.delete("/account", status=400))["error"]
    _slots, _client, seen = await slots_of(api, code_of(lashes), day)
    assert not seen["salon"]["open"]
    # общий ключ его больше не открывает, но данные целы: ключ может выдать владелец бота
    await (await api(NEW, **LOBBY)).post("/enter", {"key": key})
    assert [a.id for a in await db.accounts_of(NEW)] == [nails["place"]]
    env["dp"]["settings"] = replace(env["settings"], **LOBBY)
    await person(env, MASTER_ID).send(f"/key {lashes['place']}")
    await anna.post("/enter", {"key": (await db.account(lashes["place"])).key})
    assert (await anna.get("/bootstrap"))["place"] == lashes["place"]


async def test_switch_in_the_chat(env, api):
    env["dp"]["settings"] = replace(env["settings"], **LOBBY)
    _anna, nails, lashes = await two(api)
    anna = person(env, ANNA)
    await anna.send("/master")
    panel = env["session"].last_with_buttons(ANNA)
    assert "Открыт кабинет «Ресницы»" in panel.text
    button = next(b for row in panel.reply_markup.inline_keyboard for b in row if b.text == "Ногти")
    await anna.press_data(button.callback_data)
    assert await env["db"].get_place(ANNA) == nails["place"]
    stranger = person(env, CLIENT)
    await stranger.press_data(button.callback_data, message=panel)
    assert await env["db"].get_place(CLIENT) != nails["place"]


async def test_old_database_allows_several_cabinets(tmp_path):
    """База прошлой версии: у user_id и ключа стоит UNIQUE. Все данные и номера сохраняются."""
    path = str(tmp_path / "bot.db")
    db = Database(path)
    await db.connect()
    async with db.conn.execute("SELECT sql FROM sqlite_master WHERE name='masters'") as cur:
        now = (await cur.fetchone())[0]
    await db.close()
    old = sqlite3.connect(path)
    old.executescript("DROP TABLE masters;" + now.replace("user_id    INTEGER NOT NULL, ", "user_id    INTEGER NOT NULL UNIQUE, ") + ";"
                      "CREATE UNIQUE INDEX ix_masters_key ON masters(key);")
    old.execute("INSERT INTO masters(id, user_id, code, name, master, currency, created_at, paid_until, key) "
                "VALUES (7, 1, 'a', 'А', 'А', 'EUR', '2026-01-01T00:00:00+00:00', '2090-01-01T00:00:00+00:00', 'K')")
    with pytest.raises(sqlite3.IntegrityError):
        old.execute("INSERT INTO masters(user_id, code, name, master, currency, created_at, paid_until) VALUES (1, 'b', '', '', '', '', '')")
    old.execute("DELETE FROM sqlite_sequence WHERE name='masters'")
    old.execute("INSERT INTO sqlite_sequence(name, seq) VALUES ('masters', 9)")
    old.commit()
    old.close()
    for _start in range(2):
        await db.connect()
        account = await db.account(7)
        assert (account.user_id, account.code, account.key, account.paid_until[:4]) == (1, "a", "K", "2090")
        await db.close()
    await db.connect()
    new = await db.create_account(user_id=1, code="c", paid_until=account.paid_until, services=[], key="K", limit=5,
                                  name="Б", master="А", currency="EUR")
    assert new == 10 and [a.id for a in await db.accounts_by_key("K")] == [7, 10]
    await db.close()
