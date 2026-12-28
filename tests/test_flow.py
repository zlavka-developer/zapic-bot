"""Сквозные сценарии: клиент записывается, мастер подтверждает, напоминание, отмена."""

from datetime import datetime, timedelta, timezone

from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import DeleteMessage, EditMessageText, SendMessage

from bot.emoji import E, runtime
from bot.scheduler import seed_demo_bookings, send_due_reminders
from bot.utils import start_dt
from tests.conftest import MASTER_ID


async def start_as_client(client):
    """/start и, если нужно, выбор роли «клиент» — на экране меню клиента."""
    await client.send("/start")
    labels = [b.text for b in client.buttons()]
    if "Я клиент" in labels:
        await client.press("Я клиент")
    elif "Режим клиента" in labels:
        await client.press("Режим клиента")


async def book(client, service="Маникюр + гель-лак", phone="89001234567", extra=()):
    """Проходит весь сценарий записи и возвращает (день, время начала)."""
    s = client.session
    await start_as_client(client)
    await client.press("Записаться")
    for title in (service, *extra):
        await client.press(title)
    await client.press("Далее")
    day_buttons = [b for b in client.buttons() if b.callback_data.startswith("d:")]
    assert day_buttons, "нет свободных дней"
    await client.press_data(day_buttons[0].callback_data)
    time_buttons = [b for b in client.buttons() if b.callback_data.startswith("t:")]
    assert time_buttons, "нет свободного времени"
    await client.press_data(time_buttons[0].callback_data)
    if "Указать другие данные" in [b.text for b in client.buttons()]:
        await client.press("Да, всё верно")
    else:
        await client.send(client.user.first_name)
        await client.send(contact_phone=phone)
    assert "Проверьте запись" in s.texts_to(client.user.id)[-1]
    await client.press("Подтвердить запись")
    return day_buttons[0].callback_data[2:], int(time_buttons[0].callback_data[2:])


async def test_start_uses_premium_emoji(env, client):
    s = env["session"]
    await client.send("/start")
    first = s.sent_to(42)[0]
    assert isinstance(first, SendMessage)
    assert '<tg-emoji emoji-id="' in first.text and "Кто вы?" in first.text
    assert [b.text for b in client.buttons()] == ["Я клиент", "Я мастер", "Язык · Мова · Language"]
    assert all(b.icon_custom_emoji_id for b in client.buttons())

    await client.press("Я клиент")
    buttons = client.buttons()
    assert all(b.icon_custom_emoji_id for b in buttons), "у каждой кнопки меню должна быть премиум-иконка"
    book_btn = next(b for b in buttons if b.text == "Записаться")
    assert book_btn.icon_custom_emoji_id == E.calendar.id and book_btn.style == "primary"
    assert "режиме клиента" in s.texts_to(42)[-1]
    labels = [b.text for b in buttons]
    assert "Перейти в режим мастера" in labels and not any("Панель мастера" in t for t in labels)


async def test_role_choice_is_remembered_and_switchable(env, client):
    s, db = env["session"], env["db"]
    await client.send("/start")
    await client.press("Я мастер")
    assert "Панель мастера" in s.texts_to(42)[-1]
    assert "Режим клиента" in [b.text for b in client.buttons()]
    assert await db.get_role(42) == "master"

    await client.send("/start")                      # роль запомнилась — сразу панель
    assert "Панель мастера" in s.texts_to(42)[-1]
    await client.press("Режим клиента")
    assert "Здравствуйте" in s.texts_to(42)[-1] and await db.get_role(42) == "client"
    await client.press("Мои записи")
    await client.press("Главное меню")               # «домой» — в меню клиента
    assert "Чем могу помочь?" in s.texts_to(42)[-1]

    await client.send("/role")
    assert [b.text for b in client.buttons()][:2] == ["Я клиент · сейчас", "Я мастер"]
    await client.press("Я мастер")
    assert "Панель мастера" in s.texts_to(42)[-1]


async def test_roles_without_demo(env, client, master):
    from dataclasses import replace

    from aiogram.methods import AnswerCallbackQuery

    s = env["session"]
    env["dp"]["settings"] = replace(env["settings"], demo_mode=False)
    await client.send("/start")                      # обычный клиент — сразу меню записи, без выбора роли
    labels = [b.text for b in client.buttons()]
    assert "Записаться" in labels and "Перейти в режим мастера" not in labels
    await client.send("/role")
    assert "только мастеру" in s.texts_to(42)[-1]
    await client.press_data("role:master")
    answer = [c for c in s.calls if isinstance(c, AnswerCallbackQuery)][-1]
    assert answer.show_alert and await env["db"].get_role(42) is None

    await master.send("/start")                      # мастер из ADMIN_IDS — сразу панель
    assert "Панель мастера" in s.texts_to(MASTER_ID)[-1]
    await master.press("Режим клиента")              # и может посмотреть бота глазами клиента
    assert "Перейти в режим мастера" in [b.text for b in master.buttons()]


async def test_full_booking_flow(env, client, master):
    db, s = env["db"], env["session"]
    day, start = await book(client)

    booking = (await db.user_upcoming(42, "2000-01-01", 0))[0]
    assert booking.status == "pending" and booking.phone == "+7 900 123-45-67" and booking.client_name == "Анна"
    assert (booking.day, booking.start_min) == (day, start)

    # телефонная клавиатура запрашивала контакт и потом была убрана
    phone_req = next(c for c in s.sent_to(42) if isinstance(c, SendMessage) and c.reply_markup is not None
                     and getattr(c.reply_markup, "keyboard", None))
    assert phone_req.reply_markup.keyboard[0][0].request_contact
    assert phone_req.reply_markup.keyboard[0][0].icon_custom_emoji_id == E.phone.id
    assert any(isinstance(c, DeleteMessage) for c in s.calls)

    # мастер получил карточку с кнопками, клиент в демо — свою копию
    master_card = s.last_with_buttons(MASTER_ID)
    assert "Новая запись" in master_card.text
    assert [b.text for b in master.buttons(master_card)] == ["Подтвердить", "Отклонить"]
    demo_copy = s.last_with_buttons(42)
    assert "Демо: так эту заявку видит мастер" in demo_copy.text

    # мастер подтверждает → клиент получает уведомление, карточки обновлены
    s.reset()
    await master.press("Подтвердить", master_card)
    assert (await db.get_booking(booking.id)).status == "confirmed"
    client_texts = s.texts_to(42)
    assert any("Запись подтверждена" in t for t in client_texts)
    edited = [c for c in s.calls if isinstance(c, EditMessageText)]
    assert {c.chat_id for c in edited} >= {MASTER_ID, 42}
    assert all("Подтверждена" in c.text for c in edited)

    # повторное нажатие не ломает ничего
    await master.press_data(f"ms:accept:{booking.id}", master_card)


async def test_busy_slot_hidden_for_other_clients(env, client):
    day, start = await book(client)
    other = type(client)(env["dp"], env["bot"], env["session"], user_id=77, name="Олег", username=None)
    await start_as_client(other)
    await other.press("Записаться")
    await other.press("Маникюр + гель-лак")
    await other.press("Далее")
    await other.press_data(f"d:{day}")
    starts = [int(b.callback_data[2:]) for b in other.buttons() if b.callback_data.startswith("t:")]
    assert start not in starts
    assert all(t + 120 <= start or t >= start + 120 for t in starts), "пересекающееся время должно быть скрыто"


async def test_decline_notifies_client(env, client, master):
    await book(client)
    s = env["session"]
    card = s.last_with_buttons(MASTER_ID)
    await master.press("Отклонить", card)
    assert any("не сможет принять" in t for t in s.texts_to(42))
    assert "Выбрать другое время" in [b.text for b in client.buttons()]


async def test_client_cancels_from_my_bookings(env, client):
    db, s = env["db"], env["session"]
    await book(client)
    await client.send("/my")
    assert "Мои записи" in s.texts_to(42)[-1]
    await client.press("Отменить")
    await client.press("Да, отменить")
    booking = (await db.bookings_between("2000-01-01", "9999-12-31", statuses=("cancelled",)))[0]
    assert booking.cancelled_by == "client"
    assert any("Клиент отменил запись" in t for t in s.texts_to(MASTER_ID))


async def test_reminder_and_answer(env, client, master):
    db, s, settings = env["db"], env["session"], env["settings"]
    day, start = await book(client)
    booking = (await db.user_upcoming(42, "2000-01-01", 0))[0]
    await master.press("Подтвердить", s.last_with_buttons(MASTER_ID))
    # делаем вид, что подтвердили давно, а сейчас — за 23 часа до визита
    long_ago = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat(timespec="seconds")
    await db.conn.execute("UPDATE bookings SET created_at=?, confirmed_at=? WHERE id=?", (long_ago, long_ago, booking.id))
    visit = start_dt(day, start, settings.tz)

    assert await send_due_reminders(env["bot"], db, settings, env["dp"]["salon"], now=visit - timedelta(hours=25)) == 0
    s.reset()
    assert await send_due_reminders(env["bot"], db, settings, env["dp"]["salon"], now=visit - timedelta(hours=23)) == 1
    assert "Напоминание о записи" in s.texts_to(42)[-1]
    assert await send_due_reminders(env["bot"], db, settings, env["dp"]["salon"], now=visit - timedelta(hours=22)) == 0

    await client.press("Приду")
    assert (await db.get_booking(booking.id)).client_answer == "coming"
    assert any("Клиент подтвердил визит" in t for t in s.texts_to(MASTER_ID))


async def test_reminder_skipped_when_confirmed_late(env, client, master):
    db, settings = env["db"], env["settings"]
    day, start = await book(client)
    booking = (await db.user_upcoming(42, "2000-01-01", 0))[0]
    await master.press("Подтвердить", env["session"].last_with_buttons(MASTER_ID))
    visit = start_dt(day, start, settings.tz)
    # подтвердили уже внутри 24-часового окна → клиент только что получил уведомление, второе не шлём
    confirmed = (visit - timedelta(hours=3)).astimezone(timezone.utc).isoformat(timespec="seconds")
    await db.conn.execute("UPDATE bookings SET created_at=?, confirmed_at=? WHERE id=?", (confirmed, confirmed, booking.id))
    sent = await send_due_reminders(env["bot"], db, settings, env["dp"]["salon"], now=visit - timedelta(hours=2))
    assert sent == 0
    assert (await db.get_booking(booking.id)).reminded == 1


async def test_demo_samples_block_slots_and_show_in_panel(env, client):
    db, settings, s = env["db"], env["settings"], env["session"]
    salon = env["dp"]["salon"]
    created = await seed_demo_bookings(db, settings, salon)
    assert created > 0
    assert await seed_demo_bookings(db, settings, salon) == 0, "повторный запуск не дублирует примеры"
    samples = await db.bookings_between("2000-01-01", "9999-12-31")
    assert all(b.user_id == 0 and b.status == "confirmed" for b in samples)

    # время примеров скрыто для клиентов
    sample = samples[0]
    service = salon.service(sample.service_id)
    await client.send("/book")
    await client.press(service.title)
    await client.press("Далее")
    await client.press_data(f"d:{sample.day}")
    starts = [int(b.callback_data[2:]) for b in client.buttons() if b.callback_data.startswith("t:")]
    assert sample.start_min not in starts

    # в демо-панели клиент видит примеры с пометкой и без телефонов
    await client.send("/master")
    await client.press("Неделя")
    week = s.texts_to(42)[-1]
    if any(b.day <= (datetime.now(settings.tz).date() + timedelta(days=6)).isoformat() for b in samples):
        assert "(пример)" in week
    assert "+7 900 000-00-00" not in week


async def test_demo_test_reminder_button(env, client):
    s = env["session"]
    await book(client)
    # клиент в демо сам подтверждает заявку из своей копии карточки мастера
    await client.press("Подтвердить", s.last_with_buttons(42))
    assert any("Запись подтверждена" in t for t in s.texts_to(42))
    await client.send("/master")
    await client.press("Тест: напоминания")
    assert "Напоминание о записи" in s.texts_to(42)[-2]
    assert "Скоро ваш визит" in s.texts_to(42)[-1] and "за 2 часа до визита" in s.texts_to(42)[-1]
    await client.press("Отменить")
    assert "Отменить запись?" in s.texts_to(42)[-1]
    await client.press("Да, отменить")
    assert any("Демо: такое уведомление получит мастер" in t for t in s.texts_to(42))


async def test_other_user_cannot_manage_foreign_booking(env, client):
    db, s = env["db"], env["session"]
    await book(client)
    booking = (await db.user_upcoming(42, "2000-01-01", 0))[0]
    stranger = type(client)(env["dp"], env["bot"], s, user_id=555, name="Чужой")
    await stranger.send("/start")
    await stranger.press_data(f"ms:accept:{booking.id}", s.last_with_buttons(555))
    await stranger.press_data(f"my:yes:{booking.id}", s.last_with_buttons(555))
    assert (await db.get_booking(booking.id)).status == "pending"


async def test_master_panel(env, client, master):
    await book(client)
    s = env["session"]
    await master.send("/master")
    assert "Панель мастера" in s.texts_to(MASTER_ID)[-1]
    assert "Ждут подтверждения: <b>1</b>" in s.texts_to(MASTER_ID)[-1]
    await master.press("Неделя")
    assert "Расписание на неделю" in s.texts_to(MASTER_ID)[-1]
    await master.press("Панель мастера")
    await master.press("Ждут подтверждения")
    await master.press("#")  # кнопка подтверждения из списка заявок
    assert "подтверждена" in s.texts_to(MASTER_ID)[-1]


async def test_non_demo_panel_is_private(env, client):
    from dataclasses import replace
    env["dp"]["settings"] = replace(env["settings"], demo_mode=False)
    await client.send("/master")
    assert "только мастеру" in env["session"].texts_to(42)[-1]


async def test_premium_fallback_when_telegram_rejects_icons(env, client):
    s = env["session"]

    def reject_icons(method):
        markup = getattr(method, "reply_markup", None)
        rows = getattr(markup, "inline_keyboard", None) or []
        if any(b.icon_custom_emoji_id for row in rows for b in row):
            return TelegramBadRequest(method=method, message="Bad Request: BUTTON_ICON_INVALID")
        return None

    await env["db"].set_role(42, "client")
    s.fail = reject_icons
    try:
        await client.send("/start")
        sent = s.sent_to(42)[-1]
        buttons = [b for row in sent.reply_markup.inline_keyboard for b in row]
        assert not any(b.icon_custom_emoji_id for b in buttons)
        assert any(b.text.startswith(E.calendar.fb) for b in buttons), "иконка заменена обычным эмодзи в тексте"
        assert '<tg-emoji' in sent.text, "в тексте премиум-эмодзи остаются"
        assert runtime.buttons is False and runtime.text is True
    finally:
        s.fail = None


async def test_startup_sets_profile_and_runs_background(env):
    import asyncio
    from dataclasses import replace

    from aiogram.methods import SetMyCommands, SetMyDescription, SetMyShortDescription

    from bot.app import on_shutdown, on_startup
    from bot.i18n import LANGS, use_lang
    from bot.profile import description, short_description

    dp, s, db = env["dp"], env["session"], env["db"]
    settings = replace(env["settings"], setup_bot_profile=True, demo_seed=True)
    dp["settings"] = settings
    await on_startup(env["bot"], dp, db, settings, dp["salon"])
    await asyncio.sleep(0.2)  # фоновая задача успевает сделать первый проход
    kinds = {type(c) for c in s.calls}
    assert {SetMyCommands, SetMyDescription, SetMyShortDescription} <= kinds
    assert {c.language_code for c in s.calls if isinstance(c, SetMyCommands)} == {None, "uk", "en"}
    for lang in LANGS:   # лимиты Telegram — на каждом языке
        with use_lang(lang):
            for lobby in (False, True):
                assert len(description(lobby)) <= 512 and len(short_description(lobby)) <= 120
    assert await db.bookings_between("2000-01-01", "9999-12-31"), "демо-примеры созданы фоновой задачей"
    await on_shutdown(dp, db)
    assert dp.workflow_data["bg_task"].cancelled()
    dp.workflow_data.pop("bg_task")


async def test_multiple_services_in_one_visit(env, client, master):
    db, s = env["db"], env["session"]
    salon = env["dp"]["salon"]
    await client.send("/book")
    assert "Далее" not in [b.text.split(" ·")[0] for b in client.buttons()], "пока ничего не выбрано — кнопки «Далее» нет"

    await client.press("Маникюр + гель-лак")
    on = next(b for b in client.buttons() if b.text.startswith("Маникюр + гель-лак"))
    assert on.style == "success" and on.icon_custom_emoji_id == E.check.id
    await client.press("Коррекция и окрашивание бровей")
    await client.press("Педикюр с покрытием")
    await client.press("Педикюр с покрытием")  # передумали — сняли отметку
    text = s.texts_to(42)[-1]
    assert "Выбрано:" in text and "Педикюр" not in text
    assert "3\u00a0700\u00a0₽" in text and "3\u00a0ч" in text
    nxt = next(b for b in client.buttons() if b.text.startswith("Далее"))
    assert nxt.style == "primary" and "3\u00a0700" in nxt.text

    await client.press("Далее")
    await client.press("К услугам")  # возврат не сбрасывает выбор
    assert "Выбрано:" in s.texts_to(42)[-1]
    await client.press("Далее")
    day = next(b for b in client.buttons() if b.callback_data.startswith("d:")).callback_data[2:]
    await client.press_data(f"d:{day}")
    starts = [int(b.callback_data[2:]) for b in client.buttons() if b.callback_data.startswith("t:")]
    close = salon.schedule[datetime.fromisoformat(day).weekday()][1]
    assert max(starts) + 180 <= int(close[:2]) * 60, "время подбирается под общую длительность 3 ч"
    await client.press_data(f"t:{starts[0]}")
    await client.send("Анна")
    await client.send(contact_phone="79001234567")
    await client.press("Подтвердить запись")

    b = (await db.user_upcoming(42, "2000-01-01", 0))[0]
    assert b.service_id == "mani_gel,brows"
    assert b.service_title == "Маникюр + гель-лак + Коррекция и окрашивание бровей"
    assert (b.price, b.duration, b.end_min - b.start_min) == (3700, 180, 180)
    assert "Маникюр + гель-лак + Коррекция и окрашивание бровей" in s.texts_to(MASTER_ID)[-1]

    # мастер отклонил → «Выбрать другое время» открывает дни для тех же услуг
    await master.press("Отклонить", s.last_with_buttons(MASTER_ID))
    await client.press("Выбрать другое время")
    assert "Маникюр + гель-лак + Коррекция и окрашивание бровей" in s.texts_to(42)[-1]


async def test_too_many_services_rejected(env, client):
    s = env["session"]
    await client.send("/book")
    for title in ("Наращивание ногтей", "Маникюр + гель-лак", "Педикюр с покрытием", "Ламинирование бровей"):
        await client.press(title)  # 3 + 2 + 2 + 1.5 = 8.5 ч — помещается в 10-часовой день
    await client.press("Маникюр без покрытия")   # 9.5 ч — ещё помещается
    s.reset()
    await client.press("Коррекция и окрашивание бровей")  # 10.5 ч — уже нет
    alert = next(c for c in s.calls if type(c).__name__ == "AnswerCallbackQuery")
    assert alert.show_alert and "не поместится" in alert.text
