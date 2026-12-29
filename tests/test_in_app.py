"""Есть мини-приложение — клиенты записываются только там, а чат показывает одну зелёную кнопку."""

from dataclasses import replace

import pytest
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import GetMe, SendMessage
from aiogram.types import User

from bot import keyboards as K
from bot import texts as T
from bot.emoji import runtime
from tests.test_accounts import ANNA, CLIENT, LOBBY, VERA, api, book_api, code_of, form, person  # noqa: F401
from tests.test_web import working_day

APP = {"webapp_url": "https://app.example", **LOBBY}
BOOK = "https://app.example?role=client"


@pytest.fixture
async def salon(env, api):
    """Бот для мастеров с мини-приложением и кабинет Анны в нём."""
    env["dp"]["settings"] = replace(env["settings"], **APP)
    anna = await api(ANNA, **APP)
    await anna.post("/signup", form("Анна"))
    return anna, await anna.get("/bootstrap")


def apps(who) -> list[tuple[str, str, str | None]]:
    return [(b.text, b.web_app.url, b.style) for b in who.buttons() if b.web_app]


async def test_start_shows_one_green_button(env, salon):
    _anna, boot = salon
    lena = person(env, CLIENT, "Лена")
    for text in (f"/start {code_of(boot)}", "/start", "/menu", "/book", "привет"):
        env["session"].reset()
        await lena.send(text)
        said = env["session"].texts_to(CLIENT)
        assert len(said) == 1 and "Студия Анна" in said[0], text
        assert ("Здравствуйте, Лена!" in said[0]) == text.startswith("/start")
        assert [b.text for b in lena.buttons()] == ["Записаться"], text
        assert apps(lena) == [("Записаться", BOOK, "success")], text


async def test_old_chat_buttons_lead_to_the_app(env, salon):
    """Под старыми сообщениями остались кнопки прежней записи в чате: ни одна из них больше не записывает."""
    _anna, boot = salon
    lena, service = person(env, CLIENT, "Лена"), boot["services"][0]["id"]
    await lena.send(f"/start {code_of(boot)}")
    day = working_day(env["settings"]).isoformat()
    for data in (K.Menu(action="book"), K.Svc(id=service), K.Flow(action="days"), K.Day(day=day), K.Slot(minute=720),
                 K.Flow(action="me"), K.Flow(action="confirm"), K.Flow(action="services"), K.Rebook(id=777)):
        await lena.press_data(data.pack())
        assert apps(lena) == [("Записаться", BOOK, "success")], data
    assert await env["db"].user_bookings(CLIENT, boot["place"]) == []

    stranger = person(env, CLIENT + 5, "Без ссылки")
    await stranger.send("/start")
    await stranger.press_data(K.Menu(action="book").pack())   # мастер не открыт — записывать не к кому
    assert "Откройте ссылку" in env["session"].texts_to(CLIENT + 5)[-1]


async def test_my_bookings_stay_in_the_chat(env, api, salon):
    """Свои записи в чате посмотреть и отменить можно по-прежнему."""
    _anna, boot = salon
    in_app = lambda uid: api(uid, **APP)
    lena = person(env, CLIENT, "Лена")
    await lena.send(f"/start {code_of(boot)}")
    await lena.send("/my")
    assert apps(lena) == [("Записаться", BOOK, "success")]
    booking = await book_api(in_app, CLIENT, boot, working_day(env["settings"]).isoformat())
    await lena.send("/my")
    assert apps(lena) == [("Записаться ещё", BOOK, "success")]
    await lena.press("Отменить")
    await lena.press("Да, отменить")
    assert (await env["db"].get_booking(booking["id"])).status == "cancelled"


async def test_again_opens_the_same_master(env, api, salon):
    """«Выбрать другое время» под отказом: приложение открывается у того же мастера и с теми же услугами."""
    anna, boot = salon
    in_app = lambda uid: api(uid, **APP)
    booking = await book_api(in_app, CLIENT, boot, working_day(env["settings"]).isoformat())
    await anna.post(f"/bookings/{booking['id']}/decline")
    lena = person(env, CLIENT, "Лена")
    assert apps(lena) == [("Выбрать другое время", f"{BOOK}&again={booking['id']}", "success")]

    vera = await in_app(VERA)
    await vera.post("/signup", form("Вера"))
    client = await in_app(CLIENT)
    await client.put("/place", {"to": code_of(await vera.get("/bootstrap"))})
    assert (await client.get("/bootstrap"))["salon"]["name"] == "Студия Вера"
    await lena.press_data(K.Rebook(id=booking["id"]).pack())   # то же с кнопкой из старого сообщения
    assert "Студия Анна" in env["session"].texts_to(CLIENT)[-1]
    assert apps(lena) == [("Записаться", f"{BOOK}&again={booking['id']}", "success")]

    await client.put("/place", {"to": code_of(await vera.get("/bootstrap"))})
    again = await client.post(f"/client/bookings/{booking['id']}/again")
    assert again == {"services": [boot["services"][0]["id"]]}
    now = await client.get("/bootstrap")
    assert now["salon"]["name"] == "Студия Анна" and now["role"] == "client"
    await vera.post(f"/client/bookings/{booking['id']}/again", status=404)
    assert (await vera.get("/bootstrap"))["place"] != boot["place"], "по чужой записи никуда не переходим"


async def test_closed_master(env, api, salon):
    """Подписка мастера закончилась: зовём не записываться, а связаться с мастером."""
    _anna, boot = salon
    await env["db"].conn.execute("UPDATE masters SET paid_until='2020-01-01T00:00:00+00:00'")
    lena = person(env, CLIENT, "Лена")
    await lena.send(f"/start {code_of(boot)}")
    assert "не принимает онлайн-запись" in env["session"].texts_to(CLIENT)[-1]
    assert apps(lena) == [("Открыть приложение", BOOK, None)]


async def test_master_sees_the_way_back(env, salon):
    """Мастер проверяет свою ссылку: видит то же, что клиент, и кнопку обратно в кабинет."""
    _anna, boot = salon
    anna = person(env, ANNA, "Анна")
    await anna.send(f"/start {code_of(boot)}")
    assert [b.text for b in anna.buttons()] == ["Записаться", "Перейти в режим мастера"]
    await anna.press("Перейти в режим мастера")
    assert "Открыть кабинет мастера" in [b.text for b in anna.buttons()]


async def test_link_opens_the_app_at_once(env, api, salon, monkeypatch):
    """В BotFather включено главное мини-приложение — ссылка мастера открывает его без чата."""
    anna, boot = salon
    assert "?start=" in boot["account"]["link"]
    real = env["session"].make_request

    async def with_app(bot, method, timeout=None):
        if isinstance(method, GetMe):
            return User(id=1, is_bot=True, first_name="Bot", username="demo_bot", has_main_web_app=True)
        return await real(bot, method, timeout)
    monkeypatch.setattr(env["session"], "make_request", with_app)
    monkeypatch.setattr(env["bot"], "_me", None)
    now = await anna.get("/bootstrap")
    assert now["account"]["link"] == f"https://t.me/demo_bot?startapp={code_of(boot)}"


async def test_green_button_survives_without_premium(env, salon):
    """Telegram не принял премиум-эмодзи: они пропадают, а цвет кнопки остаётся."""
    _anna, boot = salon

    def no_premium(method):
        if not isinstance(method, SendMessage):
            return None
        icons = method.reply_markup and any(b.icon_custom_emoji_id for r in method.reply_markup.inline_keyboard for b in r)
        return TelegramBadRequest(method=method, message="DOCUMENT_INVALID") if icons or "<tg-emoji" in method.text else None
    env["session"].fail = no_premium
    try:
        lena = person(env, CLIENT, "Лена")
        await lena.send(f"/start {code_of(boot)}")
        (text, url, style), = apps(lena)
        assert text.endswith("Записаться") and url == BOOK and style == "success"
        assert not runtime.text and not runtime.buttons and runtime.styles
    finally:
        runtime.text = runtime.buttons = runtime.styles = True


def test_invite_is_short(env):
    from bot.salon import SALON
    assert len(T.invite(SALON, "Лена").split("\n")) <= 6
