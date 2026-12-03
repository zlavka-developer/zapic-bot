"""«Мой график»: мастер сам задаёт часы работы, закрывает дни и отдельные часы."""

from __future__ import annotations

from datetime import date, timedelta

from aiogram import F, Router
from aiogram.types import CallbackQuery

from .. import keyboards as K
from ..config import Settings
from ..db import Database
from ..emoji import E
from ..salon import Salon
from ..schedule import MASTER, Schedule, load_schedule, owner_for
from ..ui import show, today
from ..utils import WEEKDAYS_FULL, esc, fmt_date, hm, overlaps

router = Router(name="schedule_edit")


# ── тексты ───────────────────────────────────────────────────────────────


def _ranges(starts: set[int], step: int = 60) -> str:
    """{780, 840, 960} -> '13:00–15:00, 16:00–17:00'."""
    parts, run = [], []
    for s in sorted(starts):
        if run and s != run[-1] + step:
            parts.append((run[0], run[-1] + step))
            run = []
        run.append(s)
    if run:
        parts.append((run[0], run[-1] + step))
    return ", ".join(f"{hm(a)}–{hm(b)}" for a, b in parts)


def menu_text(schedule: Schedule, d0: date, days_ahead: int, sandbox: bool) -> str:
    lines = [f"{E.gear} <b>Мой график</b>"]
    if sandbox:
        lines.append(
            f"\n{E.robot} <i>Демо: это ваша копия графика. Изменения видите только вы — "
            f"запишитесь как клиент и проверьте, что закрытое время пропало.</i>"
        )
    lines.append(f"\n{E.clock} <b>Часы работы</b>")
    lines += [esc(x) for x in schedule.lines()]

    closed = []
    for i in range(days_ahead):
        d = d0 + timedelta(days=i)
        day = d.isoformat()
        if day in schedule.days_off:
            closed.append(f"{fmt_date(d, d0).capitalize()} — весь день")
        elif schedule.blocks.get(day) and schedule.weekly.get(d.weekday()):
            closed.append(f"{fmt_date(d, d0).capitalize()} — {_ranges(schedule.blocks[day])}")
    lines.append(f"\n{E.lock} <b>Закрыто для записи</b>")
    lines += closed or ["Ничего не закрыто — клиенты видят всё рабочее время."]
    lines.append("\nКлиенты видят изменения сразу.")
    return "\n".join(lines)


# ── доступ ───────────────────────────────────────────────────────────────


def _no_access(cb: CallbackQuery, settings: Settings) -> bool:
    return not settings.can_open_panel(cb.from_user.id)


@router.callback_query(K.Sch.filter(), _no_access)
async def on_no_access(cb: CallbackQuery) -> None:
    await cb.answer("Раздел доступен только мастеру", show_alert=True)


async def _context(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon) -> tuple[int, Schedule]:
    """Чей график редактируем: настоящий мастер — общий, тестер в демо — свою копию."""
    owner = owner_for(settings, cb.from_user.id)
    return owner, await load_schedule(db, salon, owner)


async def render_menu(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon, prefix: str = "") -> None:
    owner, schedule = await _context(cb, db, settings, salon)
    text = menu_text(schedule, today(settings), settings.booking_days, sandbox=owner != MASTER)
    await show(cb, (prefix + "\n\n" + text) if prefix else text, K.schedule_menu_kb(sandbox=owner != MASTER))


# ── главное меню графика ─────────────────────────────────────────────────


@router.callback_query(K.Sch.filter(F.action == "menu"))
async def on_menu(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon) -> None:
    await render_menu(cb, db, settings, salon)
    await cb.answer()


@router.callback_query(K.Sch.filter(F.action == "reset"))
async def on_reset(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon) -> None:
    owner = owner_for(settings, cb.from_user.id)
    if owner == MASTER:      # общий график мастера так не сбрасываем — только демо-копию
        return await cb.answer()
    await db.reset_schedule(owner)
    await render_menu(cb, db, settings, salon, prefix=f"{E.refresh} Вернул исходный график.")
    await cb.answer()


# ── часы по дням недели ──────────────────────────────────────────────────


async def render_week(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon, prefix: str = "") -> None:
    _, schedule = await _context(cb, db, settings, salon)
    text = f"{E.clock} <b>Часы по дням недели</b>\n\nНажмите на день, чтобы изменить часы работы или сделать его выходным."
    await show(cb, (prefix + "\n\n" + text) if prefix else text, K.schedule_week_kb(schedule.weekly))


@router.callback_query(K.Sch.filter(F.action == "week"))
async def on_week(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon) -> None:
    await render_week(cb, db, settings, salon)
    await cb.answer()


@router.callback_query(K.Sch.filter(F.action == "wd"))
async def on_weekday(cb: CallbackQuery, callback_data: K.Sch, db: Database, settings: Settings, salon: Salon) -> None:
    if not 0 <= callback_data.wd <= 6:
        return await cb.answer()
    _, schedule = await _context(cb, db, settings, salon)
    wd = callback_data.wd
    hours = schedule.weekly.get(wd)
    now = f"{hm(hours[0])}–{hm(hours[1])}" if hours else "выходной"
    text = (
        f"{E.calendar} <b>{WEEKDAYS_FULL[wd].capitalize()}</b> · сейчас {now}\n\n"
        f"Во сколько начинаете работу?"
    )
    await show(cb, text, K.schedule_start_kb(wd, working=hours is not None))
    await cb.answer()


@router.callback_query(K.Sch.filter(F.action == "start"))
async def on_start_hour(cb: CallbackQuery, callback_data: K.Sch, db: Database, settings: Settings, salon: Salon) -> None:
    wd, start = callback_data.wd, callback_data.m
    if not (0 <= wd <= 6 and 0 <= start < 24 * 60):
        return await cb.answer()
    text = (
        f"{E.calendar} <b>{WEEKDAYS_FULL[wd].capitalize()}</b> · начало в {hm(start)}\n\n"
        f"До скольки работаете?"
    )
    await show(cb, text, K.schedule_end_kb(wd, start))
    await cb.answer()


@router.callback_query(K.Sch.filter(F.action == "end"))
async def on_end_hour(cb: CallbackQuery, callback_data: K.Sch, db: Database, settings: Settings, salon: Salon) -> None:
    wd, start, end = callback_data.wd, callback_data.s, callback_data.m
    if not (0 <= wd <= 6 and 0 <= start < end <= 24 * 60):
        return await cb.answer()
    owner = owner_for(settings, cb.from_user.id)
    await db.set_work_hours(owner, wd, (start, end))
    await render_week(cb, db, settings, salon,
                      prefix=f"{E.check_circle} {WEEKDAYS_FULL[wd].capitalize()}: {hm(start)}–{hm(end)} — сохранено.")
    await cb.answer("Сохранено")


@router.callback_query(K.Sch.filter(F.action == "off"))
async def on_weekday_off(cb: CallbackQuery, callback_data: K.Sch, db: Database, settings: Settings, salon: Salon) -> None:
    if not 0 <= callback_data.wd <= 6:
        return await cb.answer()
    owner = owner_for(settings, cb.from_user.id)
    await db.set_work_hours(owner, callback_data.wd, None)
    await render_week(cb, db, settings, salon,
                      prefix=f"{E.moon} {WEEKDAYS_FULL[callback_data.wd].capitalize()} теперь выходной.")
    await cb.answer("Сохранено")


# ── закрыть день или часы ────────────────────────────────────────────────


@router.callback_query(K.Sch.filter(F.action == "dates"))
async def on_dates(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon) -> None:
    _, schedule = await _context(cb, db, settings, salon)
    d0 = today(settings)
    days = []
    for i in range(settings.booking_days):
        d = d0 + timedelta(days=i)
        if d.isoformat() in schedule.days_off:
            kind = "closed"
        elif schedule.weekly.get(d.weekday()) is None:
            kind = "weekend"
        elif schedule.blocks.get(d.isoformat()):
            kind = "partly"
        else:
            kind = "open"
        days.append((d, kind))
    text = (
        f"{E.lock} <b>Закрыть день или часы</b>\n\n"
        f"Выберите дату: в ней можно закрыть весь день (отпуск, больничный) или отдельные часы.\n"
        f"{E.lock} — день закрыт, {E.pushpin} — закрыты некоторые часы, {E.moon} — выходной по графику."
    )
    await show(cb, text, K.schedule_dates_kb(days, d0))
    await cb.answer()


async def render_day(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon, day: str) -> None:
    _, schedule = await _context(cb, db, settings, salon)
    d = date.fromisoformat(day)
    d0 = today(settings)
    hours = schedule.weekly.get(d.weekday())
    closed = day in schedule.days_off
    bookings = await db.bookings_between(day, day)
    head = f"{E.calendar} <b>{fmt_date(d, d0).capitalize()}</b>"

    if closed:
        text = f"{head}\n\n{E.lock} День закрыт для записи — клиенты его не видят."
    elif hours is None:
        text = (f"{head}\n\n{E.moon} По графику выходной.\n"
                f"Чтобы работать в этот день недели, поменяйте часы в разделе «Часы по дням недели».")
    else:
        text = (
            f"{head} · {hm(hours[0])}–{hm(hours[1])}\n\n"
            f"Нажмите на час, чтобы закрыть его для записи — он станет красным. Нажмите ещё раз, чтобы открыть."
        )
    if bookings:
        text += (f"\n\n{E.users} Записей на этот день: {len(bookings)}. Часы с записями отмечены {E.person}. "
                 f"Закрытие не отменяет уже сделанные записи.")

    chunks = schedule.hour_chunks(d)
    booked = {c for c in chunks for b in bookings if overlaps(c, c + 60, b.start_min, b.end_min)}
    markup = K.schedule_day_kb(day, chunks, schedule.blocks.get(day, set()), booked,
                               closed=closed, weekend=hours is None)
    await show(cb, text, markup)


def _valid_day(settings: Settings, day: str) -> bool:
    try:
        d = date.fromisoformat(day)
    except ValueError:
        return False
    d0 = today(settings)
    return d0 <= d < d0 + timedelta(days=settings.booking_days + 60)


@router.callback_query(K.Sch.filter(F.action == "day"))
async def on_day(cb: CallbackQuery, callback_data: K.Sch, db: Database, settings: Settings, salon: Salon) -> None:
    if not _valid_day(settings, callback_data.day):
        return await cb.answer("Эта дата уже прошла", show_alert=True)
    await render_day(cb, db, settings, salon, callback_data.day)
    await cb.answer()


@router.callback_query(K.Sch.filter(F.action == "hour"))
async def on_toggle_hour(cb: CallbackQuery, callback_data: K.Sch, db: Database, settings: Settings, salon: Salon) -> None:
    if not _valid_day(settings, callback_data.day):
        return await cb.answer()
    owner, schedule = await _context(cb, db, settings, salon)
    if callback_data.m not in schedule.hour_chunks(date.fromisoformat(callback_data.day)):
        return await cb.answer()
    now_closed = await db.toggle_blocked_hour(owner, callback_data.day, callback_data.m)
    await render_day(cb, db, settings, salon, callback_data.day)
    await cb.answer(f"{hm(callback_data.m)} закрыто" if now_closed else f"{hm(callback_data.m)} открыто")


@router.callback_query(K.Sch.filter(F.action.in_({"close", "open"})))
async def on_close_day(cb: CallbackQuery, callback_data: K.Sch, db: Database, settings: Settings, salon: Salon) -> None:
    if not _valid_day(settings, callback_data.day):
        return await cb.answer()
    owner = owner_for(settings, cb.from_user.id)
    close = callback_data.action == "close"
    await db.set_day_off(owner, callback_data.day, close)
    await render_day(cb, db, settings, salon, callback_data.day)
    await cb.answer("День закрыт" if close else "День открыт")
