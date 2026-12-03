"""«Мой график»: мастер меняет часы, закрывает дни и часы — клиенты сразу видят только свободное время."""

from dataclasses import replace
from datetime import timedelta

from aiogram.methods import AnswerCallbackQuery

from bot import keyboards as K
from bot.ui import today
from tests.conftest import MASTER_ID
from tests.test_flow import start_as_client


def working_day(settings, offset=2):
    """Ближайший будний день (не воскресенье) не раньше чем через `offset` дней."""
    d = today(settings) + timedelta(days=offset)
    while d.weekday() == 6:
        d += timedelta(days=1)
    return d


async def client_starts(client, day, service="Маникюр без покрытия"):
    """Какое время начала клиент видит на этот день (None — дня нет в списке)."""
    await start_as_client(client)
    await client.press("Записаться")
    await client.press(service)
    await client.press("Далее")
    days = [b.callback_data[2:] for b in client.buttons() if b.callback_data.startswith("d:")]
    if day.isoformat() not in days:
        return None
    await client.press_data(f"d:{day.isoformat()}")
    return [int(b.callback_data[2:]) for b in client.buttons() if b.callback_data.startswith("t:")]


async def open_schedule(user):
    await user.send("/master")
    await user.press("Мой график")


async def test_master_changes_weekday_hours(env, client, master):
    s, settings = env["session"], env["settings"]
    d = working_day(settings)
    assert (await client_starts(client, d))[0] == (10 * 60 if d.weekday() < 5 else 11 * 60)

    await open_schedule(master)
    assert "Часы работы" in s.texts_to(MASTER_ID)[-1]
    assert "Вернуть исходный график" not in [b.text for b in master.buttons()]  # настоящий мастер — без песочницы
    await master.press("Часы по дням недели")
    await master.press_data(K.Sch(action="wd", wd=d.weekday()).pack())
    assert "Во сколько начинаете" in s.texts_to(MASTER_ID)[-1]
    await master.press("12:00")
    assert "До скольки работаете" in s.texts_to(MASTER_ID)[-1]
    labels = [b.text for b in master.buttons()]
    assert "13:00" not in labels and "14:00" in labels   # минимум 2 часа работы
    await master.press("15:00")
    assert "12:00–15:00 — сохранено" in s.texts_to(MASTER_ID)[-1]

    starts = await client_starts(client, d)
    assert starts == [12 * 60, 12 * 60 + 30, 13 * 60, 13 * 60 + 30, 14 * 60]

    # выходной по дням недели — день пропадает из записи
    await master.press_data(K.Sch(action="wd", wd=d.weekday()).pack())
    await master.press("Сделать выходным")
    assert "теперь выходной" in s.texts_to(MASTER_ID)[-1]
    assert await client_starts(client, d) is None


async def test_close_hour_and_day(env, client, master):
    s, settings = env["session"], env["settings"]
    d = working_day(settings)
    day = d.isoformat()
    noon = 12 * 60

    await open_schedule(master)
    await master.press("Закрыть день или часы")
    await master.press_data(K.Sch(action="day", day=day).pack())
    assert "Нажмите на час" in s.texts_to(MASTER_ID)[-1]
    await master.press("12:00")
    hour_btn = next(b for b in master.buttons() if b.text == "12:00")
    assert hour_btn.style == "danger"

    starts = await client_starts(client, d)
    assert starts and all(t + 60 <= noon or t >= noon + 60 for t in starts), "закрытый час должен быть скрыт"
    assert noon - 60 in starts and noon + 60 in starts

    # меню графика показывает, что закрыто
    await master.press_data(K.Sch(action="menu").pack())
    assert "12:00–13:00" in s.texts_to(MASTER_ID)[-1]

    # повторное нажатие открывает час обратно
    await master.press("Закрыть день или часы")
    await master.press_data(K.Sch(action="day", day=day).pack())
    await master.press("12:00")
    assert noon in await client_starts(client, d)

    # весь день — отпуск
    await master.press_data(K.Sch(action="day", day=day).pack(), s.last_with_buttons(MASTER_ID))
    await master.press("Закрыть весь день")
    assert "День закрыт" in s.texts_to(MASTER_ID)[-1]
    assert await client_starts(client, d) is None
    await master.press_data(K.Sch(action="day", day=day).pack(), s.last_with_buttons(MASTER_ID))
    await master.press("Открыть день для записи")
    assert await client_starts(client, d)


async def test_demo_schedule_is_personal_sandbox(env, client):
    s, settings = env["session"], env["settings"]
    other = type(client)(env["dp"], env["bot"], env["session"], user_id=77, name="Олег", username=None)
    d = working_day(settings)
    noon = 12 * 60

    await open_schedule(client)                       # обычный пользователь в демо — своя копия графика
    assert "ваша копия графика" in s.texts_to(42)[-1]
    await client.press("Закрыть день или часы")
    await client.press_data(K.Sch(action="day", day=d.isoformat()).pack())
    await client.press("12:00")

    assert noon not in await client_starts(client, d)
    assert noon in await client_starts(other, d), "другие тестеры не должны видеть чужие изменения"

    await open_schedule(client)
    await client.press("Вернуть исходный график")
    assert "Вернул исходный график" in s.texts_to(42)[-1]
    assert noon in await client_starts(client, d)


async def test_schedule_editor_private_without_demo(env, client):
    env["dp"]["settings"] = replace(env["settings"], demo_mode=False)
    await client.send("/start")
    await client.press_data(K.Sch(action="menu").pack(), env["session"].last_with_buttons(42))
    answer = [c for c in env["session"].calls if isinstance(c, AnswerCallbackQuery)][-1]
    assert "только мастеру" in answer.text and answer.show_alert
