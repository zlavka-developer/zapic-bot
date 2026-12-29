"""Мини-приложение: подпись Telegram, роли, запись клиента, заявки, ручная запись, график, клиенты."""

import hashlib
import hmac
import json
import re
import time
from dataclasses import replace
from datetime import date, timedelta
from urllib.parse import urlencode

from aiogram.methods import EditMessageText
from aiohttp.test_utils import TestClient

from bot import accounts
from bot.salon import SALON
from bot.ui import today
from bot.web import WEBAPP_DIR
from tests.conftest import MASTER_ID
from tests.test_flow import book, start_as_client


def init_data(token: str, user_id: int, first_name: str = "Анна", auth_date: int | None = None,
              language_code: str | None = None) -> str:
    """initData так, как его подписывает Telegram."""
    user = {"id": user_id, "first_name": first_name}
    if language_code:
        user["language_code"] = language_code
    fields = {
        "auth_date": str(auth_date or int(time.time())),
        "query_id": "AAHdF6IQAAAAAN0XohDhrOrc",
        "user": json.dumps(user, separators=(",", ":"), ensure_ascii=False),
    }
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


class Api:
    def __init__(self, http: TestClient, token: str, user_id: int, language_code: str | None = None) -> None:
        self.http = http
        self.headers = {"X-Telegram-Init-Data": init_data(token, user_id, language_code=language_code)}

    async def call(self, method: str, path: str, body=None, status: int = 200) -> dict:
        resp = await self.http.request(method, "/api" + path, headers=self.headers, json=body)
        data = await resp.json()
        assert resp.status == status, (resp.status, data)
        return data

    async def get(self, path, **kw):
        return await self.call("GET", path, **kw)

    async def post(self, path, body=None, **kw):
        return await self.call("POST", path, body, **kw)

    async def put(self, path, body=None, **kw):
        return await self.call("PUT", path, body, **kw)

    async def delete(self, path, **kw):
        return await self.call("DELETE", path, **kw)


def working_day(settings, offset=2):
    d = today(settings) + timedelta(days=offset)
    while d.weekday() == 6:
        d += timedelta(days=1)
    return d


async def test_auth_is_required(env, web):
    http = await web()
    token = env["settings"].bot_token
    assert (await http.get("/api/bootstrap")).status == 401
    forged = init_data("1:OTHER", MASTER_ID)
    assert (await http.get("/api/bootstrap", headers={"X-Telegram-Init-Data": forged})).status == 401
    stale = init_data(token, MASTER_ID, auth_date=int(time.time()) - 3 * 24 * 3600)
    assert (await http.get("/api/bootstrap", headers={"X-Telegram-Init-Data": stale})).status == 401

    boot = await Api(http, token, MASTER_ID).get("/bootstrap")
    assert boot["is_admin"] and not boot["sandbox"] and boot["user"]["first_name"] == "Анна"
    assert len(boot["services"]) == len(SALON.services)

    # без демо-режима обычный человек — клиент: запись работает, кабинет мастера закрыт
    private = await web(replace(env["settings"], demo_mode=False))
    stranger = Api(private, token, 42)
    boot = await stranger.get("/bootstrap")
    assert boot["role"] == "client" and not boot["can_master"] and boot["stats"] is None
    for path in ("/days", "/pending", "/clients", "/schedule", "/slots?day=2030-01-01&services=mani"):
        assert (await stranger.get(path, status=403))["code"] == "forbidden"
    await stranger.put("/role", {"role": "master"}, status=403)
    assert (await stranger.get("/client/bookings"))["upcoming"] == []


async def test_static_page(web):
    http = await web()
    page = await http.get("/")
    html = await page.text()
    assert page.status == 200 and "telegram-web-app.js" in html and "{{v}}" not in html
    assert (await http.get("/static/app.js")).status == 200
    assert (await http.get("/health")).status == 200


async def test_confirm_from_mini_app_notifies_client(env, client, web):
    s, token = env["session"], env["settings"].bot_token
    await book(client)
    master = Api(await web(), token, MASTER_ID)

    pending = (await master.get("/pending"))["bookings"]
    assert len(pending) == 1 and pending[0]["can_manage"] and pending[0]["name"] == "Анна"
    booking_id = pending[0]["id"]

    data = await master.post(f"/bookings/{booking_id}/confirm")
    assert data["booking"]["status"] == "confirmed" and data["stats"]["pending"] == 0
    assert "Запись подтверждена" in s.texts_to(42)[-1]
    # карточка заявки в чате мастера обновилась и потеряла кнопки
    edits = [c for c in s.calls if isinstance(c, EditMessageText) and c.chat_id == MASTER_ID]
    assert edits and edits[-1].reply_markup is None

    await master.post(f"/bookings/{booking_id}/confirm", status=409)   # второй раз — уже обработана
    assert (await master.get("/pending"))["bookings"] == []


async def test_decline_and_cancel_from_mini_app(env, client, web):
    s, token = env["session"], env["settings"].bot_token
    master = Api(await web(), token, MASTER_ID)

    await book(client)
    first = (await master.get("/pending"))["bookings"][0]["id"]
    await master.post(f"/bookings/{first}/decline")
    assert "не сможет принять" in s.texts_to(42)[-1]

    day, start = await book(client)
    second = (await master.get("/pending"))["bookings"][0]["id"]
    await master.post(f"/bookings/{second}/confirm")
    data = await master.post(f"/bookings/{second}/cancel")
    assert data["booking"]["status"] == "cancelled" and data["booking"]["cancelled_by"] == "master"
    assert "Мастер отменил вашу запись" in s.texts_to(42)[-1]
    assert "Выбрать другое время" in [b.text for b in client.buttons()]

    days = (await master.get(f"/days?from={day}&count=1"))["days"][0]
    assert days["bookings"] == [] and any(a <= start < b for a, b in days["free"]), "время снова свободно"


async def test_client_cancel_shows_up_until_seen(env, client, web):
    """Клиент отменил — мастер видит это в мини-приложении, пока не посмотрит."""
    db, token = env["db"], env["settings"].bot_token
    http = await web()
    master, anna = Api(http, token, MASTER_ID), Api(http, token, 42)
    await book(client)
    first = (await master.get("/pending"))["bookings"][0]["id"]
    assert (await master.get("/pending"))["cancelled"] == []
    await master.post(f"/bookings/{first}/confirm")
    await anna.post(f"/client/bookings/{first}/cancel")
    news = await master.get("/pending")
    assert news["bookings"] == [] and [(b["id"], b["cancelled_by"]) for b in news["cancelled"]] == [(first, "client")]
    await master.post(f"/bookings/{first}/seen")
    assert (await master.get("/pending"))["cancelled"] == []

    # отменил сам мастер — это не новость; прошедший визит тоже
    await book(client)
    second = (await master.get("/pending"))["bookings"][0]["id"]
    await master.post(f"/bookings/{second}/cancel")
    assert (await master.get("/pending"))["cancelled"] == []
    await db.conn.execute("UPDATE bookings SET cancelled_by='client', day='2020-01-01' WHERE id=?", (second,))
    assert (await master.get("/pending"))["cancelled"] == []


async def test_week_chart_counts_clients_by_day(env, web):
    """График: визиты по дням с понедельника; отмены и заявки без ответа не считаются, недели листаются."""
    db, settings = env["db"], env["settings"]
    master = Api(await web(), settings.bot_token, MASTER_ID)
    now = today(settings)
    monday = now - timedelta(days=now.weekday() + 7)   # прошлая неделя: вся уже прошла

    async def visit(day, start, status, price=1000):
        return await db.create_booking(
            user_id=0, username=None, client_name="Аня", phone="+7 900 000-00-00", service_id="mani", service_title="Маникюр",
            price=price, duration=60, day=day.isoformat(), start_min=start, status=status)

    await visit(monday, 600, "confirmed")
    await visit(monday, 720, "confirmed", 1500)
    await visit(monday, 840, "pending")                 # так и не ответили
    gone = await visit(monday + timedelta(days=2), 600, "confirmed")
    await visit(monday + timedelta(days=6), 600, "confirmed")
    await visit(monday + timedelta(days=7), 1430, "confirmed")   # уже другая неделя
    await db.set_status(gone, "cancelled", from_statuses=("confirmed",), cancelled_by="client")

    week = (await master.get(f"/week?from={(monday + timedelta(days=3)).isoformat()}"))["days"]
    assert [d["day"] for d in week] == [(monday + timedelta(days=i)).isoformat() for i in range(7)]
    assert [d["clients"] for d in week] == [2, 0, 0, 0, 0, 0, 1]
    assert week[0]["revenue"] == 2500

    # календарь на главном считает так же; в прошедшем дне ничего не свободно
    past = (await master.get(f"/days?from={monday.isoformat()}&count=7"))["days"]
    assert [d["clients"] for d in past] == [2, 0, 0, 0, 0, 0, 1] and past[0]["revenue"] == 2500
    assert not any(d["free"] for d in past)

    this = (await master.get("/bootstrap"))["stats"]["week"]
    assert this[0]["day"] == (monday + timedelta(days=7)).isoformat() and this[0]["clients"] >= 1
    await master.get("/week?from=завтра", status=400)


async def test_manual_booking(env, client, web):
    settings, token = env["settings"], env["settings"].bot_token
    master = Api(await web(), token, MASTER_ID)
    d = working_day(settings)

    slots = await master.get(f"/slots?day={d.isoformat()}&services=mani,brows")
    assert slots["duration"] == 120 and slots["price"] == 2700 and 12 * 60 in slots["starts"]

    body = {"services": ["mani", "brows"], "day": d.isoformat(), "start": 12 * 60, "name": "Ольга", "phone": "89005553535"}
    created = (await master.post("/bookings", body))["booking"]
    assert created["status"] == "confirmed" and created["manual"] and created["phone"] == "+7 900 555-35-35"
    await master.post("/bookings", body, status=409)                                   # то же время занято
    await master.post("/bookings", {**body, "start": 15 * 60, "name": ""}, status=400)  # без имени нельзя
    await master.post("/bookings", {**body, "start": 15 * 60, "phone": "12"}, status=400)

    day = (await master.get(f"/days?from={d.isoformat()}&count=1"))["days"][0]
    assert [b["id"] for b in day["bookings"]] == [created["id"]]

    # клиент в боте это время больше не видит
    await start_as_client(client)
    await client.press("Записаться")
    await client.press("Маникюр без покрытия")
    await client.press("Далее")
    await client.press_data(f"d:{d.isoformat()}")
    starts = [int(b.callback_data[2:]) for b in client.buttons() if b.callback_data.startswith("t:")]
    assert all(t + 60 <= 12 * 60 or t >= 14 * 60 for t in starts)

    clients = (await master.get("/clients"))["clients"]
    olga = next(c for c in clients if c["name"] == "Ольга")
    assert olga["visits"] == 1 and olga["spent"] == 2700 and olga["next"]["start"] == 12 * 60


async def change_week(api, change, status=200):
    """Как в приложении: берём неделю целиком, меняем и отправляем обратно."""
    sc = await api.get("/schedule")
    week = {"usual": sc["usual"], "days": [h and {"hours": h, "breaks": sc["breaks"][wd]} for wd, h in enumerate(sc["weekly"])]}
    change(week)
    return await api.put("/schedule/week", week, status=status)


async def test_schedule_editing_from_mini_app(env, web):
    settings, token = env["settings"], env["settings"].bot_token
    master = Api(await web(), token, MASTER_ID)
    d = working_day(settings)
    iso, wd = d.isoformat(), d.weekday()

    sched = await change_week(master, lambda w: w["days"][wd].update(hours=[9 * 60, 15 * 60]))
    assert sched["weekly"][wd] == [540, 900]
    day = (await master.get(f"/days?from={iso}&count=1"))["days"][0]
    assert day["hours"] == [540, 900]

    # час, закрытый кнопкой в чате, приложение показывает перерывом
    await env["db"].toggle_blocked_hour(0, iso, 11 * 60)
    entry = next(x for x in (await master.get("/schedule"))["days"] if x["day"] == iso)
    assert entry["hours"] == [540, 900] and entry["breaks"] == [[660, 720]]
    day = (await master.get(f"/days?from={iso}&count=1"))["days"][0]
    assert day["blocked"] == [[660, 720]] and all(not (s < 720 and e > 660) for s, e in day["free"])
    slots = await master.get(f"/slots?day={iso}&services=mani")
    assert 660 not in slots["starts"] and 600 in slots["starts"]

    for hours in ([900, 600], [600, 630], [605, 900], [600, 1500], [600], "10-19", None, [True, 900]):
        await change_week(master, lambda w: w["days"][wd].update(hours=hours), status=400)
        await master.put("/schedule/day", {"day": iso, "shift": {"hours": hours, "breaks": []}}, status=400)
    await master.put("/schedule/week", {"usual": sched["usual"], "days": [None] * 6}, status=400)

    await master.put("/schedule/day", {"day": iso}, status=400)
    sched = await master.put("/schedule/day", {"day": iso, "shift": None})
    assert next(x for x in sched["days"] if x["day"] == iso)["hours"] is None
    assert (await master.get(f"/slots?day={iso}&services=mani"))["starts"] == []

    await master.post("/schedule/reset", status=400)   # у настоящего мастера нет «демо-копии»


async def test_breaks_from_mini_app(env, web):
    settings, token = env["settings"], env["settings"].bot_token
    master = Api(await web(), token, MASTER_ID)
    client = Api(await web(), token, 555)
    d = working_day(settings)
    while d.weekday() > 4:
        d += timedelta(days=1)
    iso, wd = d.isoformat(), d.weekday()

    def breaks(*ranges, day=wd):
        return lambda w: w["days"][day].update(breaks=[list(x) for x in ranges])

    sched = await change_week(master, breaks((960, 990), (780, 840)))
    assert sched["breaks"][wd] == [[780, 840], [960, 990]], "порядок наводит сервер"
    entry = next(x for x in sched["days"] if x["day"] == iso)
    assert entry["breaks"] == [[780, 840], [960, 990]]

    day = (await master.get(f"/days?from={iso}&count=1"))["days"][0]
    assert day["breaks"] == [[780, 840], [960, 990]]
    assert all(not (s < 840 and e > 780) for s, e in day["free"])
    slots = await client.get("/client/slots?services=mani")
    starts = next(x for x in slots["days"] if x["day"] == iso)["starts"]
    assert 720 in starts and 840 in starts and not {750, 780, 810, 960} & set(starts)

    # не по сетке 30 минут, на весь день, не пара чисел
    await change_week(master, breaks((790, 840)), status=400)
    await change_week(master, breaks((0, 1440)), status=400)
    await change_week(master, breaks((780,)), status=400)
    # вне рабочих часов — просто не нужен
    assert (await change_week(master, breaks((780, 840), (1380, 1440))))["breaks"][wd] == [[780, 840]]

    salon = (await client.get("/bootstrap"))["salon"]
    assert any("перерыв 13:00–14:00" in line for line in salon["schedule"])

    # демо: тестер меняет только свою копию графика
    sched = await change_week(client, breaks((600, 660)))
    assert sched["sandbox"] and [600, 660] in sched["breaks"][wd]
    assert [600, 660] not in (await master.get("/schedule"))["breaks"][wd]


async def test_usual_time_is_shared_and_own_days_stay(env, web):
    master = Api(await web(), env["settings"].bot_token, MASTER_ID)
    sched = await master.get("/schedule")
    assert sched["usual"] == {"hours": sched["weekly"][0], "breaks": []}, "обычный день — тот, что у большинства"

    lunch = {"hours": [660, 1200], "breaks": [[780, 840]]}
    sched = await master.put("/schedule/week", {"usual": lunch, "days": [lunch] * 2 + [{"hours": [600, 720], "breaks": []}] * 2 + [None] * 3})
    assert sched["usual"] == lunch and sched["weekly"] == [[660, 1200]] * 2 + [[600, 720]] * 2 + [None] * 3
    # дней со своим временем поровну, но мастер назвал обычным именно это
    sched = await master.put("/schedule/week", {"usual": lunch, "days": [{"hours": [600, 720], "breaks": []}] * 5 + [lunch, None]})
    assert sched["usual"] == lunch
    # все дни выходные — время не забываем
    sched = await master.put("/schedule/week", {"usual": lunch, "days": [None] * 7})
    assert sched["usual"] == lunch and sched["weekly"] == [None] * 7


async def test_any_date_has_its_own_hours(env, web):
    settings, token = env["settings"], env["settings"].bot_token
    master, client = Api(await web(), token, MASTER_ID), Api(await web(), token, 555)
    d = working_day(settings)
    iso, wd = d.isoformat(), d.weekday()
    usual, short = {"hours": [600, 1140], "breaks": []}, {"hours": [660, 960], "breaks": [[780, 840]]}

    async def starts():
        days = (await client.get("/client/slots?services=mani"))["days"]
        return next(x for x in days if x["day"] == iso)["starts"]

    def entry(sc, day=iso):
        return {k: v for k, v in next(x for x in sc["days"] if x["day"] == day).items() if k in ("hours", "breaks")}

    week = lambda *days: {"usual": usual, "days": [usual if x in days else None for x in range(7)]}
    await master.put("/schedule/week", week(*range(7)))
    sched = await master.put("/schedule/day", {"day": iso, "shift": short})
    assert entry(sched) == short and sched["weekly"][wd] == [600, 1140], "день недели не поменялся"
    after = (d + timedelta(days=7)).isoformat()
    assert entry(sched, after) == usual, "через неделю всё как обычно"
    assert min(await starts()) == 660 and 780 not in await starts() and max(await starts()) < 960
    home = (await master.get(f"/days?from={iso}&count=1"))["days"][0]
    assert home["hours"] == [660, 960] and home["breaks"] == [[780, 840]]
    # обычная неделя поменялась, а своё время даты осталось; день недели стал выходным — дата всё равно рабочая
    assert entry(await master.put("/schedule/week", week())) == short and 660 in await starts()

    # выходной и обратно: у даты без рабочего дня недели отметка «закрыто» не нужна
    assert entry(await master.put("/schedule/day", {"day": iso, "shift": None}))["hours"] is None and await starts() == []
    assert await env["db"].days_off(0) == set() and await env["db"].day_shifts(0) == {}
    await master.put("/schedule/week", week(wd))
    assert entry(await master.put("/schedule/day", {"day": iso, "shift": None}))["hours"] is None
    assert await env["db"].days_off(0) == {iso}
    # «как обычно» отдельно не хранится: потом дата меняется вместе с неделей
    assert entry(await master.put("/schedule/day", {"day": iso, "shift": usual})) == usual
    assert await env["db"].days_off(0) == set() and await env["db"].day_shifts(0) == {}

    # закрыли дату, а потом и весь день недели, и снова открыли — старая отметка не мешает
    await master.put("/schedule/day", {"day": iso, "shift": None})
    await master.put("/schedule/week", week())
    assert entry(await master.put("/schedule/week", week(wd))) == usual

    # часы, закрытые в чате, приходят перерывом и сохраняются вместе с днём
    await env["db"].toggle_blocked_hour(0, iso, 660)
    seen = entry(await master.get("/schedule"))
    assert seen["breaks"] == [[660, 720]]
    assert entry(await master.put("/schedule/day", {"day": iso, "shift": seen})) == seen and 660 not in await starts()
    assert entry(await master.put("/schedule/day", {"day": iso, "shift": usual})) == usual and 660 in await starts()


async def test_demo_tester_sandbox_and_scope(env, client, web):
    s, settings, token = env["session"], env["settings"], env["settings"].bot_token
    http = await web()
    tester = Api(http, token, 42)
    other = Api(http, token, 77)
    master = Api(http, token, MASTER_ID)

    boot = await tester.get("/bootstrap")
    assert boot["demo"] and boot["sandbox"] and not boot["is_admin"]

    await book(client)
    mine = (await tester.get("/pending"))["bookings"]
    assert len(mine) == 1 and mine[0]["can_manage"]
    assert (await other.get("/pending"))["bookings"] == [], "чужие тестовые записи не видны"
    assert len((await master.get("/pending"))["bookings"]) == 1

    await other.post(f"/bookings/{mine[0]['id']}/confirm", status=403)
    await tester.post(f"/bookings/{mine[0]['id']}/confirm")
    assert "Запись подтверждена" in s.texts_to(42)[-1]

    # демо-копия графика: тестер закрывает день — у остальных он открыт
    d = working_day(settings)
    await tester.put("/schedule/day", {"day": d.isoformat(), "shift": None})
    assert (await tester.get(f"/slots?day={d.isoformat()}&services=mani"))["starts"] == []
    assert (await other.get(f"/slots?day={d.isoformat()}&services=mani"))["starts"]
    sched = await tester.post("/schedule/reset")
    assert next(x for x in sched["days"] if x["day"] == d.isoformat())["hours"]

    # ручная запись тестера видна только ему, но занимает время для всех
    body = {"services": ["mani"], "day": d.isoformat(), "start": 16 * 60, "name": "Ирина"}
    created = (await tester.post("/bookings", body))["booking"]
    other_day = (await other.get(f"/days?from={d.isoformat()}&count=1"))["days"][0]
    assert created["id"] not in [b["id"] for b in other_day["bookings"]]
    assert [16 * 60, 17 * 60] in other_day["busy_other"]


async def test_bot_offers_mini_app_when_url_is_set(env, client):
    from aiogram.methods import SetChatMenuButton

    from bot.profile import setup_menu_button

    settings = replace(env["settings"], webapp_url="https://app.example.com")
    env["dp"]["settings"] = settings
    await client.send("/master")
    button = next(b for b in client.buttons() if b.web_app)
    assert button.text == "Открыть кабинет мастера" and button.web_app.url == "https://app.example.com?role=master"
    await client.press("Режим клиента")
    button = next(b for b in client.buttons() if b.web_app)
    assert button.text == "Записаться" and button.web_app.url == "https://app.example.com?role=client"

    await setup_menu_button(env["bot"], settings)       # кнопка «Приложение» у всех: режим выберет роль
    call = [c for c in env["session"].calls if isinstance(c, SetChatMenuButton)][-1]
    assert call.chat_id is None and call.menu_button.text == "Приложение"
    assert call.menu_button.web_app.url == "https://app.example.com"

    await client.send("/start")                         # и каждому лично — при старте
    call = [c for c in env["session"].calls if isinstance(c, SetChatMenuButton)][-1]
    assert call.chat_id == client.user.id and call.menu_button.web_app.url == "https://app.example.com"


async def test_no_mini_app_button_without_url(env, client):
    await client.send("/master")
    assert not any(b.web_app for b in client.buttons())
    await client.press("Режим клиента")
    assert not any(b.web_app for b in client.buttons())


# ── клиент в мини-приложении ─────────────────────────────────────────────


async def test_client_books_in_mini_app(env, web):
    s, settings, token = env["session"], env["settings"], env["settings"].bot_token
    http = await web()
    anna, master = Api(http, token, 42), Api(http, token, MASTER_ID)

    boot = await anna.get("/bootstrap")
    assert boot["role"] is None and boot["can_master"], "в демо роль выбирают при первом запуске"
    assert boot["profile"] == {"name": None, "phone": None}
    assert boot["salon"]["schedule"] and boot["services"][0]["description"] and boot["services"][0]["emoji"]
    assert (await anna.put("/role", {"role": "client"}))["role"] == "client"
    assert await env["db"].get_role(42) == "client"

    slots = await anna.get("/client/slots?services=mani_gel,brows")
    assert slots["duration"] == 180 and slots["price"] == 3700 and len(slots["days"]) == settings.booking_days
    day = next(d for d in slots["days"] if d["starts"])
    start = day["starts"][0]
    assert not any(d["starts"] for d in slots["days"] if d["off"])
    await anna.get("/client/slots?services=extension,mani_gel,pedi,brow_lami,mani,brows", status=400)

    body = {"services": ["mani_gel", "brows"], "day": day["day"], "start": start, "name": "Анна", "phone": "89001234567"}
    await anna.post("/client/bookings", {**body, "phone": "12"}, status=400)
    await anna.post("/client/bookings", {**body, "name": ""}, status=400)
    created = (await anna.post("/client/bookings", body))["booking"]
    assert created["status"] == "pending" and created["title"] == "Маникюр + гель-лак + Коррекция и окрашивание бровей"
    assert "Заявка отправлена" in "".join(s.texts_to(42)), "подтверждение пришло и в чат с ботом"
    assert "Новая запись" in s.texts_to(MASTER_ID)[-1], "мастер получил карточку с кнопками"
    assert (await anna.post("/client/bookings", body, status=409))["code"] == "slot_taken"

    boot = await anna.get("/bootstrap")
    assert boot["profile"] == {"name": "Анна", "phone": "+7 900 123-45-67"}, "контакты запомнились"
    mine = await anna.get("/client/bookings")
    assert [b["id"] for b in mine["upcoming"]] == [created["id"]] and mine["history"] == []

    # мастер подтверждает в кабинете — клиент видит статус в приложении
    await master.post(f"/bookings/{created['id']}/confirm")
    assert (await anna.get("/client/bookings"))["upcoming"][0]["status"] == "confirmed"

    # отменить чужую запись нельзя, свою — можно; мастеру приходит уведомление
    await Api(http, token, 77).post(f"/client/bookings/{created['id']}/cancel", status=404)
    cancelled = (await anna.post(f"/client/bookings/{created['id']}/cancel"))["booking"]
    assert cancelled["status"] == "cancelled" and cancelled["cancelled_by"] == "client"
    assert any("Клиент отменил запись" in t for t in s.texts_to(MASTER_ID))
    await anna.post(f"/client/bookings/{created['id']}/cancel", status=409)
    mine = await anna.get("/client/bookings")
    assert mine["upcoming"] == [] and mine["history"][0]["status"] == "cancelled"
    assert start in next(d for d in (await anna.get("/client/slots?services=mani_gel,brows"))["days"]
                         if d["day"] == day["day"])["starts"], "время снова свободно"


async def test_client_booking_limit_in_mini_app(env, web):
    settings, token = env["settings"], env["settings"].bot_token
    anna = Api(await web(), token, 42)
    days = [d for d in (await anna.get("/client/slots?services=mani"))["days"] if d["starts"]]
    for d in days[: settings.max_active_per_user]:
        await anna.post("/client/bookings", {"services": ["mani"], "day": d["day"], "start": d["starts"][0],
                                             "name": "Анна", "phone": "+79001234567"})
    extra = days[settings.max_active_per_user]
    data = await anna.post("/client/bookings", {"services": ["mani"], "day": extra["day"], "start": extra["starts"][0],
                                                "name": "Анна", "phone": "+79001234567"}, status=409)
    assert data["code"] == "too_many"


async def test_role_switch_in_mini_app_changes_bot_menu(env, client, web):
    s, token = env["session"], env["settings"].bot_token
    anna = Api(await web(), token, 42)
    await anna.put("/role", {"role": "master"})
    await client.send("/start")
    assert "Панель мастера" in s.texts_to(42)[-1]
    await anna.put("/role", {"role": "client"})
    await client.send("/start")
    assert "Записаться" in [b.text for b in client.buttons()]
    await anna.put("/role", {"role": "boss"}, status=403)


async def test_reviews_in_mini_app(env, web, settings):
    from dataclasses import replace

    db = env["db"]
    token = settings.bot_token
    boot = await Api(await web(), token, 77).get("/bootstrap")
    assert boot["reviews"]["count"] == 3 and len(boot["reviews"]["items"]) == 3   # демо: примеры

    prod = replace(settings, demo_mode=False)
    http = await web(prod)
    assert (await Api(http, token, 77).get("/bootstrap"))["reviews"] == {"count": 0, "avg": 0.0, "items": []}
    good = await db.get_booking(await db.create_booking(
        user_id=5, username=None, client_name="Ира", phone="+7", service_id="mani", service_title="Маникюр без покрытия",
        price=1200, duration=60, day="2026-01-10", start_min=600, status="confirmed"))
    bad = await db.get_booking(await db.create_booking(
        user_id=6, username=None, client_name="Оля", phone="+7", service_id="mani", service_title="Маникюр без покрытия",
        price=1200, duration=60, day="2026-01-11", start_min=600, status="confirmed"))
    await db.save_rating(good, 5)
    await db.save_review_text(good.id, "Супер!")
    await db.save_rating(bad, 2)
    await db.save_review_text(bad.id, "Долго ждала")
    rv = (await Api(http, token, 77, language_code="en").get("/bootstrap"))["reviews"]
    assert rv["count"] == 2 and rv["avg"] == 3.5
    assert [(r["name"], r["text"], r["title"]) for r in rv["items"]] == [("Ира", "Супер!", "Manicure, no polish")]


async def test_unanswered_request_expires(env, client, web):
    """Мастер не ответил до визита: заявка не ждёт решения, не считается визитом, подтвердить её нельзя."""
    s, db, token = env["session"], env["db"], env["settings"].bot_token
    master = Api(await web(), token, MASTER_ID)
    await book(client)
    booking_id = (await master.get("/pending"))["bookings"][0]["id"]
    past = (date.today() - timedelta(days=5)).isoformat()
    await db.conn.execute("UPDATE bookings SET day=? WHERE id=?", (past, booking_id))

    assert (await master.get("/pending"))["bookings"] == []
    anna = next(c for c in (await master.get("/clients"))["clients"] if c["name"] == "Анна")
    assert anna["visits"] == 0 and anna["spent"] == 0 and anna["last"] is None
    assert [b["id"] for b in anna["history"]] == [booking_id], "в истории заявка остаётся"

    s.reset()
    error = await master.post(f"/bookings/{booking_id}/confirm", status=409)
    assert "уже прошло" in error["error"]
    assert (await db.get_booking(booking_id)).status == "pending"
    assert not any("подтверждена" in t.lower() for t in s.texts_to(42)), "клиенту ничего не пришло"


async def test_unanswered_request_in_chat(env, client, master):
    """Старая карточка в чате мастера: кнопка не подтверждает прошедший визит, а карточка обновляется."""
    s, db = env["session"], env["db"]
    await book(client)
    card = s.last_with_buttons(MASTER_ID)
    await db.conn.execute("UPDATE bookings SET day=?", ((date.today() - timedelta(days=5)).isoformat(),))
    await master.press("Подтвердить", card)
    edit = [c for c in s.calls if isinstance(c, EditMessageText) and c.chat_id == MASTER_ID][-1]
    assert "Без ответа" in edit.text and edit.reply_markup is None
    async with db.conn.execute("SELECT status FROM bookings") as cur:
        assert [r[0] for r in await cur.fetchall()] == ["pending"]


async def test_theme_is_personal(env, web):
    """Светлую или тёмную каждый выбирает себе; пока не выбрал — как в Telegram, другого не принимаем."""
    token, db = env["settings"].bot_token, env["db"]
    http = await web()
    anna, ira = Api(http, token, 42), Api(http, token, 43)
    assert (await anna.get("/bootstrap"))["look"] is None
    assert (await anna.put("/settings", {"mode": "dark"}))["look"] == {"mode": "dark"}
    assert (await anna.put("/settings", {"mode": "light"}))["look"] == {"mode": "light"}
    assert (await anna.get("/bootstrap"))["look"] == {"mode": "light"}
    assert (await ira.get("/bootstrap"))["look"] is None
    await anna.put("/settings", {"mode": "auto"}, status=400)
    await anna.put("/settings", {"mode": ["dark"]}, status=400)
    await db.set_theme_mode(42, "auto")   # так записывала прошлая версия
    assert (await anna.get("/bootstrap"))["look"] is None


async def test_color_is_personal(env, web):
    """Свой цвет у каждого свой, хранится отдельно от темы; пустой — вернуть обычный синий."""
    token = env["settings"].bot_token
    http = await web()
    anna, ira = Api(http, token, 42), Api(http, token, 43)
    assert (await anna.put("/settings", {"color": "#ff5c9a"}))["look"] == {"color": "#ff5c9a"}
    assert (await anna.put("/settings", {"mode": "dark"}))["look"] == {"mode": "dark", "color": "#ff5c9a"}
    assert (await ira.get("/bootstrap"))["look"] is None
    for bad in ("red", "#fff", "#FF5C9A", "#ff5c9a;}", "#ff5c9a\n", 5, ["#ff5c9a"]):
        await anna.put("/settings", {"color": bad}, status=400)
    assert (await anna.get("/bootstrap"))["look"] == {"mode": "dark", "color": "#ff5c9a"}
    assert (await anna.put("/settings", {"color": ""}))["look"] == {"mode": "dark", "color": ""}


async def test_phone_look_is_personal(env, web):
    """Вид «Айфон» или «Андроид» каждый выбирает себе; пусто — снова по телефону. Тема и цвет при этом не меняются."""
    token = env["settings"].bot_token
    http = await web()
    anna, ira = Api(http, token, 42), Api(http, token, 43)
    assert (await anna.put("/settings", {"ui": "android"}))["look"] == {"ui": "android"}
    assert (await anna.put("/settings", {"mode": "dark"}))["look"] == {"mode": "dark", "ui": "android"}
    assert (await anna.put("/settings", {"ui": "ios"}))["look"] == {"mode": "dark", "ui": "ios"}
    assert (await ira.get("/bootstrap"))["look"] is None
    for bad in ("windows", 5, ["ios"], {"ui": "ios"}):
        await anna.put("/settings", {"ui": bad}, status=400)
    assert (await anna.put("/settings", {"ui": ""}))["look"] == {"mode": "dark"}


def test_android_look_touches_only_android():
    """Всё в android.css — только для вида «Андроид»: у айфона ничего не меняется."""
    css = re.sub(r"/\*.*?\*/", "", (WEBAPP_DIR / "android.css").read_text(), flags=re.S)
    css = re.sub(r"@media \([^)]*\) \{", "", css)
    css = re.sub(r"@keyframes wave \{.*?\}\s*\}", "", css, flags=re.S)
    for rule in re.findall(r"([^{}]+)\{", css):
        for one in re.split(r",(?![^(]*\))", rule):
            assert one.strip().startswith(('[data-ui="android"]', ".wave")), one.strip()


def test_windows_follow_the_keyboard():
    """Telegram на айфоне меняет свою высоту на полсекунды раньше, чем сжимает страницу: если считать размер окна
    от неё, окно проваливается за клавиатуру. Поэтому высоту считает только watchKeyboard — --page и --kb."""
    css, android, js = ((WEBAPP_DIR / f).read_text() for f in ("app.css", "android.css", "app.js"))
    assert "--tg-viewport" not in css + android
    assert "max-height: calc(var(--page, 100vh) - 16px); padding-bottom: var(--kb, 0px);" in css
    assert js.count("visualViewport") == 4, "видимую высоту узнаёт только seenLine"


def test_call_button_reaches_the_phone():
    """На айфоне Telegram отдаёт номер телефону, только если ссылка открывается в новом окне; на Android — наоборот."""
    js = (WEBAPP_DIR / "app.js").read_text()
    assert re.search(r"""const phoneHref = .*href="tel:.*onAndroid\(\) \? '' : ' target="_blank"'""", js)
    assert js.count("tel:") == 1 and js.count("phoneHref(") == 2, "номер всегда открываем через phoneHref"


def test_mini_app_files_agree():
    """Тема одна, светлая и тёмная; у каждого пейзажа есть краски, а у каждого текста — перевод."""
    css, js, i18n = ((WEBAPP_DIR / f).read_text() for f in ("app.css", "app.js", "i18n.js"))
    assert "data-theme" not in css + js and all(f'[data-scheme="{mode}"]' in css for mode in ("light", "dark"))
    assert css.count(".cw {") >= 1 and "window.ZCat" in (WEBAPP_DIR / "cat.js").read_text() and "/static/cat.js" in (WEBAPP_DIR / "index.html").read_text()
    # пейзажи виджета: у каждого места есть рисунок и краски на утро, день, вечер и ночь
    scene = (WEBAPP_DIR / "scene.js").read_text()
    places = re.findall(r"'(\w+)'", re.search(r"const SCENES = \[(.*?)\]", scene)[1])
    paints, drawings = scene.split("const PLACE = {")
    assert len(places) == 4 and "/static/scene.js" in (WEBAPP_DIR / "index.html").read_text()
    for place in places:
        block = re.search(rf"(?ms)^    {place}: \{{\n(.*?)^    \}},", paints)[1]
        assert re.findall(r"(?m)^      (\w+): \{ sky:", block) == ["morning", "day", "evening", "night"], place
        assert re.search(rf"(?m)^    {place}: \(c, time\) =>", drawings), place
    # небо с воздушным шаром на экране записи: тоже четыре времени суток
    air = re.search(r"(?ms)^  Object\.assign\(C, \{ air: \{\n(.*?)^  \} \}\);", scene)[1]
    assert re.findall(r"(?m)^    (\w+): \{ sky:.* ball: .* basket: .* tint: ", air) == ["morning", "day", "evening", "night"]
    assert "scene: 'air'" in js and all(f"@keyframes {k} " in css for k in ("craft-fly", "cat-leap", "rider-head", "rider-paws"))
    # картинка для сторис: всё, что можно выбрать, есть и в рисунке, и на сервере; файл подключён раньше приложения
    story, page = (WEBAPP_DIR / "story.js").read_text(), (WEBAPP_DIR / "index.html").read_text()
    known = {key: set(re.findall(r"'(\w+)'", re.search(rf"{name} = \[(.*?)\]", story)[1])) for key, name in (("room", "ROOMS"), ("cat", "CATS"))}
    known["view"] = set(re.findall(r"(?m)^    (\w+): \{ sky:.* hills: .* town: .* lamp: ", story))
    known["font"] = set(re.findall(r"(?m)^    (\w+): \{ (?:file: true, )?title: ", story))
    assert known == accounts.STORY_CHOICES
    files = {f.stem for f in (WEBAPP_DIR / "fonts").glob("*.woff2")}
    assert files == set(re.findall(r"(?m)^    (\w+): \{ file: true, title: ", story)) == known["font"] - {"plain"}
    assert all(f'"zb-{f}"' in css for f in files) and "SIL Open Font License" in (WEBAPP_DIR / "fonts" / "OFL.txt").read_text()
    assert 0 < page.index("/static/story.js") < page.index("/static/app.js")
    # чёрное оформление: свой город вместо холмов
    city = re.search(r"(?ms)^  MONO\.city = \{\n(.*?)^  \};", scene)[1]
    assert re.findall(r"(?m)^    (\w+): \{ sky:", city) == ["morning", "day", "evening", "night"] and "PLACE.city = (c, time) =>" in scene
    assert all(f'[data-tone="mono"][data-scheme="{mode}"]' in css for mode in ("light", "dark"))
    keys = {k.replace("\\'", "'") for k in re.findall(r"\bt\(\s*'((?:[^'\\]|\\.)*)'", js)}
    uk, en = i18n[:i18n.index("  en: {")], i18n[i18n.index("  en: {"):]
    for catalog in (uk, en):
        have = set(re.findall(r'(?m)^    "((?:[^"\\]|\\.)*)":', catalog))
        assert sorted(keys - have) == []
