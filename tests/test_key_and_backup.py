"""Ключ от кабинета (вход с другого Telegram) и ночная копия данных."""

import io
import itertools
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import SendDocument
from aiogram.types import CallbackQuery, Chat, Document, Message, SuccessfulPayment, Update, User

from bot import accounts as A
from bot import backup
from bot import keyboards as K
from bot.db import Database
from tests.conftest import MASTER_ID
from tests.test_accounts import CLIENT, LOBBY, book_api, code_of, person, signup
from tests.test_accounts import api  # noqa: F401  — фикстура
from tests.test_web import working_day

ANNA, VERA, NEW = 501, 502, 777
_ids = itertools.count(700_000)


@pytest.fixture(autouse=True)
def fresh_limits():
    A._wrong_keys.clear()
    backup._next_try = 0.0


async def cabinet(env, api, uid=ANNA, name="Анна"):
    master, boot = await signup(lambda u: api(u, **LOBBY), uid, name)
    return master, boot, (await master.get("/account/key"))["key"]


# ── ключ ─────────────────────────────────────────────────────────────────


async def test_key_opens_the_cabinet_from_another_telegram(env, api):
    db, s = env["db"], env["session"]
    anna, boot, key = await cabinet(env, api)
    assert A.clean_key(key) == key and (await anna.get("/account/key"))["key"] == key
    assert key not in str(boot)                     # ключ отдаём, только когда мастер открыл его сам
    day = working_day(env["settings"]).isoformat()
    booking = await book_api(lambda u: api(u, **LOBBY), CLIENT, boot, day)
    await anna.put("/settings", {"mode": "dark", "color": "#ff9500"})
    assert await db.master_cards(booking["id"]) and s.texts_to(ANNA)

    new = await api(NEW, **LOBBY)
    assert (await new.get("/bootstrap"))["lobby"]
    s.reset()
    typed = key.lower().replace("-", " ").replace("k", "к").replace("m", "м")   # пробелы, строчные, русские буквы
    assert (await new.post("/enter", {"key": f" {typed} "}))["name"] == "Студия Анна"

    now = await new.get("/bootstrap")
    assert now["role"] == "master" and now["can_master"] and now["place"] == boot["place"]
    assert now["account"]["link"] == boot["account"]["link"] and now["services"] == boot["services"]
    assert now["look"] == {"mode": "dark", "color": "#ff9500"}
    assert [c["name"] for c in (await new.get("/clients"))["clients"]] == ["Лена"]

    # прежний Telegram: сообщение, стартовый экран и никакого доступа
    said = s.texts_to(ANNA)
    assert len(said) == 1 and "вошли с другого Telegram" in said[0]
    old = await anna.get("/bootstrap")
    assert old["lobby"] and old["mine"] is None and old["masters"] == [] and old["account"] is None
    for path in ("/account/key", "/clients"):
        assert (await anna.http.get("/api" + path, headers=anna.headers)).status == 403
    assert await db.master_cards(booking["id"]) == []

    # новые заявки идут на новый
    s.reset()
    second = await book_api(lambda u: api(u, **LOBBY), CLIENT + 1, boot, day, start=840)
    assert s.texts_to(NEW) and not s.texts_to(ANNA)
    await new.post(f"/bookings/{second['id']}/confirm")
    assert (await db.get_booking(second["id"])).status == "confirmed"

    # и обратно тем же ключом
    await anna.post("/enter", {"key": key})
    assert (await anna.get("/bootstrap"))["mine"]["id"] == boot["place"] and (await new.get("/bootstrap"))["lobby"]


async def test_old_chat_buttons_stop_working(env, api):
    """Заявка пришла на прежний Telegram, кабинет уже на новом: подтвердить её оттуда нельзя."""
    db = env["db"]
    env["dp"]["settings"] = replace(env["settings"], **LOBBY)
    _anna, boot, key = await cabinet(env, api)
    booking = await book_api(lambda u: api(u, **LOBBY), CLIENT, boot, working_day(env["settings"]).isoformat())
    card = env["session"].last_with_buttons(ANNA)
    await (await api(NEW, **LOBBY)).post("/enter", {"key": key})
    confirm = next(b for row in card.reply_markup.inline_keyboard for b in row if "Подтвердить" in b.text)
    await person(env, ANNA).press_data(confirm.callback_data, message=card)
    assert (await db.get_booking(booking["id"])).status == "pending"
    await person(env, NEW).press_data(confirm.callback_data, message=card)      # а у нового хозяина она работает
    assert (await db.get_booking(booking["id"])).status == "confirmed"


async def test_wrong_keys_are_limited(env, api):
    _anna, _boot, key = await cabinet(env, api)
    thief = await api(NEW, **LOBBY)
    for bad in ("", None, 5, ["x"], "ZB-0000-0000-0000"):
        assert "Такого ключа нет" in (await thief.post("/enter", {"key": bad}, status=400))["error"]
    assert "15 минут" in (await thief.post("/enter", {"key": key}, status=400))["error"]   # уже и верный не примет
    assert (await thief.get("/bootstrap"))["lobby"]
    other = await api(VERA, **LOBBY)                         # другим людям это не мешает
    assert (await other.post("/enter", {"key": key}))["name"] == "Студия Анна"


async def test_entering_from_an_account_with_its_own_cabinet(env, api):
    db = env["db"]
    _anna, anna_boot, key = await cabinet(env, api)
    vera, vera_boot, vera_key = await cabinet(env, api, VERA, "Вера")
    assert (await vera.post("/enter", {"key": key}))["own"] == {"name": "Студия Вера", "key": vera_key}
    assert (await vera.get("/bootstrap"))["place"] == vera_boot["place"]      # пока ничего не изменилось

    await vera.post("/enter", {"key": key, "leave": True})
    assert (await vera.get("/bootstrap"))["place"] == anna_boot["place"]
    left = await db.account(vera_boot["place"])
    assert left.is_away
    # в оставленный кабинет не записаться: заявку никто бы не увидел
    client = await api(CLIENT, **LOBBY)
    await client.put("/place", {"to": code_of(vera_boot)})
    seen = await client.get("/bootstrap")
    assert not seen["salon"]["open"] and seen["salon"]["name"] == "Студия Вера"
    await env["dp"]["db"].set_paid_until(left.id, "2020-01-01T00:00:00+00:00")
    from bot.scheduler import send_subscription_notices
    env["session"].reset()
    await send_subscription_notices(env["bot"], db, replace(env["settings"], **LOBBY))
    assert all(getattr(c, "chat_id", 1) > 0 for c in env["session"].calls)

    # вернуться можно с любого аккаунта; хозяйке ключ можно сменить сразу
    await db.set_paid_until(left.id, "2090-01-01T00:00:00+00:00")
    await vera.post("/enter", {"key": vera_key, "leave": True})
    assert (await vera.get("/bootstrap"))["place"] == vera_boot["place"]
    assert (await client.get("/bootstrap"))["salon"]["open"]


async def test_key_can_be_changed_but_not_right_after_entering(env, api):
    """Подсмотревший ключ не успеет его сменить: сутки есть только у мастера, который был здесь раньше."""
    db = env["db"]
    anna, boot, key = await cabinet(env, api)
    fresh = (await anna.post("/account/key"))["key"]          # новый кабинет — меняем сразу
    assert fresh != key
    thief = await api(NEW, **LOBBY)
    await thief.post("/enter", {"key": key}, status=400)
    await db.conn.execute("UPDATE masters SET created_at='2026-01-01T00:00:00+00:00'")
    await thief.post("/enter", {"key": fresh})
    assert "через сутки" in (await thief.post("/account/key", status=400))["error"]
    account = await db.account(boot["place"])
    assert not await A.can_change_key(db, account, datetime.now(timezone.utc) + timedelta(hours=23))
    assert await A.can_change_key(db, account, datetime.now(timezone.utc) + timedelta(hours=25))

    await anna.post("/enter", {"key": fresh})
    last = (await anna.post("/account/key"))["key"]
    await thief.post("/enter", {"key": fresh}, status=400)
    assert last not in (key, fresh)


async def test_owner_makes_a_new_key_for_a_lost_one(env, api):
    s = env["session"]
    env["dp"]["settings"] = replace(env["settings"], **LOBBY)
    _anna, boot, key = await cabinet(env, api)
    owner = person(env, MASTER_ID)
    for text in ("/key", "/key abc", "/key 999"):
        await owner.send(text)
        assert "/key 5" in s.texts_to(MASTER_ID)[-1]
    await person(env, CLIENT).send(f"/key {boot['place']}")
    assert "только владельцу" in s.texts_to(CLIENT)[-1]
    await owner.send(f"/key {boot['place']}")
    fresh = (await env["db"].account(boot["place"])).key
    assert fresh != key and fresh in s.texts_to(MASTER_ID)[-1]
    await (await api(NEW, **LOBBY)).post("/enter", {"key": fresh})


async def test_stars_renewal_from_the_old_telegram_still_counts(env, api):
    """Подписку в Stars продлевает тот Telegram, где её оформили, — деньги засчитываются кабинету."""
    env["dp"]["settings"] = replace(env["settings"], subscription_stars=500, **LOBBY)
    _anna, boot, key = await cabinet(env, api)
    await (await api(NEW, **LOBBY)).post("/enter", {"key": key})
    ends = datetime.now(timezone.utc) + timedelta(days=60)
    pay = SuccessfulPayment(currency="XTR", total_amount=500, invoice_payload=f"sub:{boot['place']}", is_recurring=True,
                            telegram_payment_charge_id="r1", provider_payment_charge_id="",
                            subscription_expiration_date=int(ends.timestamp()))
    await env["dp"].feed_update(env["bot"], Update(update_id=next(_ids), message=_message(ANNA, successful_payment=pay)))
    account = await env["db"].account(boot["place"])
    assert account.paid and datetime.fromisoformat(account.paid_until) > ends
    assert "Подписка продлена" in env["session"].texts_to(NEW)[-1]


async def test_old_database_gets_keys(tmp_path):
    path = str(tmp_path / "bot.db")
    db = Database(path)
    await db.connect()
    sid = await db.create_account(user_id=1, code="a", paid_until="2090-01-01T00:00:00+00:00", services=[],
                                  name="А", master="А", currency="EUR")
    await db.conn.execute("DROP INDEX ix_masters_key")
    await db.conn.execute("ALTER TABLE masters DROP COLUMN key")
    await db.close()
    await db.connect()
    key = await A.key_of(db, await db.account(sid))
    assert (await db.account_by_key(key)).id == sid
    await db.close()


# ── копия данных ─────────────────────────────────────────────────────────


def _message(uid, **kw) -> Message:
    return Message(message_id=next(_ids), date=datetime.now(), chat=Chat(id=uid, type="private"),
                   from_user=User(id=uid, is_bot=False, first_name="А"), **kw)


def test_copy_is_locked_with_the_password():
    data = b"SQLite" * 1000
    locked = backup.lock(data, "верный пароль")
    assert backup.unlock(locked, "верный пароль") == data and b"SQLite" not in locked and len(locked) < 200
    for broken, password in ((locked, "другой"), (locked[:-1] + bytes([locked[-1] ^ 1]), "верный пароль"),
                             (b"PK" + locked, "верный пароль"), (b"ZBK1", "верный пароль")):
        with pytest.raises(backup.BadCopy):
            backup.unlock(broken, password)


async def test_nightly_copy(env, api):
    bot, db, s = env["bot"], env["db"], env["session"]
    await cabinet(env, api)
    settings = replace(env["settings"], backup_password="secret", **LOBBY)
    night = datetime(2026, 12, 28, 3, 59, tzinfo=settings.tz)
    docs = lambda: [c for c in s.calls if isinstance(c, SendDocument)]
    s.reset()
    assert not await backup.nightly(bot, db, env["settings"], night.replace(hour=5))   # пароля нет — копий нет
    assert not await backup.nightly(bot, db, settings, night)
    s.fail = lambda m: TelegramBadRequest(method=m, message="chat not found") if isinstance(m, SendDocument) else None
    assert not await backup.nightly(bot, db, settings, night.replace(hour=4))
    s.fail = None
    assert not await backup.nightly(bot, db, settings, night.replace(hour=4))          # следующая попытка — через час
    backup._next_try = 0.0
    assert await backup.nightly(bot, db, settings, night.replace(hour=5))
    assert not await backup.nightly(bot, db, settings, night.replace(hour=6)) and len(docs()) == 1
    assert await backup.nightly(bot, db, settings, night.replace(day=29, hour=4))

    sent = docs()[0]
    assert sent.chat_id == MASTER_ID and sent.disable_notification and "мастеров: 1" in sent.caption
    assert sent.document.filename.endswith(".zbk") and backup.unlock(sent.document.data, "secret").startswith(b"SQLite format 3")
    assert "secret" not in repr(settings)


async def test_restore_from_the_copy(env, tmp_path):
    """Копия → всё пропало → ответ /restore на файл → данные на месте."""
    bot, dp, s = env["bot"], env["dp"], env["session"]
    db = Database(str(tmp_path / "bot.db"))
    await db.connect()
    settings = replace(env["settings"], backup_password="secret", accounts=True, **LOBBY)
    dp["db"], dp["settings"] = db, settings
    profile = {"paid_until": "2090-01-01T00:00:00+00:00", "services": [], "name": "Анна", "master": "Анна", "currency": "EUR"}
    sid = await db.create_account(user_id=ANNA, code="anna", **profile)
    owner = person(env, MASTER_ID)
    await owner.send("/backup")
    file = [c for c in s.calls if isinstance(c, SendDocument)][-1].document.data

    await db.conn.execute("DELETE FROM masters")
    await db.create_account(user_id=VERA, code="vera", **profile)
    downloads = {"copy": file, "junk": b"hello"}

    async def download(document):
        return io.BytesIO(downloads[document.file_id])
    bot.download = download
    doc = lambda name: _message(MASTER_ID, document=Document(file_id=name, file_unique_id=name, file_size=5))
    ask = lambda uid, source: dp.feed_update(bot, Update(update_id=next(_ids), message=_message(
        uid, text="/restore", reply_to_message=source)))

    await ask(MASTER_ID, None)
    assert "Ответьте этой командой" in s.texts_to(MASTER_ID)[-1]
    await ask(MASTER_ID, doc("junk"))
    assert "не файл с копией" in s.texts_to(MASTER_ID)[-1]
    await ask(CLIENT, doc("copy"))
    assert "только владельцу" in s.texts_to(CLIENT)[-1]
    await ask(MASTER_ID, doc("copy"))
    assert "Вернуть данные" in s.texts_to(MASTER_ID)[-1]
    assert await db.account_of(ANNA) is None                  # до нажатия ничего не меняется

    async def press(uid):
        shown = _message(uid, text="?", reply_to_message=doc("copy"))
        await dp.feed_update(bot, Update(update_id=next(_ids), callback_query=CallbackQuery(
            id="1", chat_instance="1", from_user=User(id=uid, is_bot=False, first_name="А"), message=shown,
            data=K.Adm(action="restore").pack())))
    await press(CLIENT)
    assert await db.account_of(ANNA) is None
    s.reset()
    await press(MASTER_ID)
    assert "Данные вернулись" in s.texts_to(MASTER_ID)[-1]
    assert (await db.account_of(ANNA)).id == sid and await db.account_of(VERA) is None
    before = [c for c in s.calls if isinstance(c, SendDocument)]        # нынешние данные сначала пришли файлом
    assert len(before) == 1 and backup.unlock(before[0].document.data, "secret") != backup.unlock(file, "secret")
    await db.set_note(-sid, "x", "запись в базу работает")
    assert {p.name for p in tmp_path.iterdir()} <= {"bot.db", "bot.db-wal", "bot.db-shm", "bot.db.before"}

    # замена не удалась — остаются прежние данные
    (tmp_path / "bad.db").write_bytes(b"not a database" * 100)
    with pytest.raises(Exception):
        await db.replace_with(str(tmp_path / "bad.db"))
    assert (await db.account_of(ANNA)).id == sid
    await db.close()
