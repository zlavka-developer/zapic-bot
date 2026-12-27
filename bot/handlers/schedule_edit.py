"""«Мой график»: мастер сам задаёт часы работы и перерывы, закрывает дни и отдельные часы."""

from __future__ import annotations

from datetime import date, timedelta

from aiogram import F, Router
from aiogram.types import CallbackQuery

from .. import keyboards as K
from ..config import Settings
from ..db import Database
from ..emoji import E
from ..salon import Salon
from ..schedule import (BREAK_STEP, Schedule, ScheduleError, add_break, is_sandbox, load_schedule, owner_for,
                        remove_break, set_hours)
from ..ui import show, today
from ..i18n import _
from ..utils import cap, esc, fmt_date, fmt_ranges, hm, overlaps, wd_full, wd_short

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
    lines = [f"{E.gear} <b>" + _("Мой график") + "</b>"]
    if sandbox:
        lines.append(
            f"\n{E.robot} <i>" + _("Демо: это ваша копия графика. Изменения видите только вы — "
                                    "запишитесь как клиент и проверьте, что закрытое время пропало.") + "</i>"
        )
    lines.append(f"\n{E.clock} <b>" + _("Часы работы") + "</b>")
    lines += [esc(x) for x in schedule.lines()]

    closed = []
    for i in range(days_ahead):
        d = d0 + timedelta(days=i)
        day = d.isoformat()
        if day in schedule.days_off:
            closed.append(f"{cap(fmt_date(d, d0))} — " + _("весь день"))
        elif schedule.blocks.get(day) and schedule.weekly.get(d.weekday()):
            closed.append(f"{cap(fmt_date(d, d0))} — {_ranges(schedule.blocks[day])}")
    lines.append(f"\n{E.lock} <b>" + _("Закрыто для записи") + "</b>")
    lines += closed or [_("Ничего не закрыто — клиенты видят всё рабочее время.")]
    lines.append("\n" + _("Клиенты видят изменения сразу."))
    return "\n".join(lines)


# ── доступ ───────────────────────────────────────────────────────────────


def _no_access(cb: CallbackQuery, settings: Settings) -> bool:
    return not settings.can_open_panel(cb.from_user.id)


@router.callback_query(K.Sch.filter(), _no_access)
async def on_no_access(cb: CallbackQuery) -> None:
    await cb.answer(_("Раздел доступен только мастеру"), show_alert=True)


async def _context(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon) -> tuple[int, Schedule]:
    """Чей график редактируем: настоящий мастер — общий, тестер в демо — свою копию."""
    owner = owner_for(settings, cb.from_user.id)
    return owner, await load_schedule(db, salon, owner)


async def render_menu(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon, prefix: str = "") -> None:
    owner, schedule = await _context(cb, db, settings, salon)
    text = menu_text(schedule, today(settings), settings.booking_days, sandbox=is_sandbox(owner))
    await show(cb, (prefix + "\n\n" + text) if prefix else text, K.schedule_menu_kb(sandbox=is_sandbox(owner)))


# ── главное меню графика ─────────────────────────────────────────────────


@router.callback_query(K.Sch.filter(F.action == "menu"))
async def on_menu(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon) -> None:
    await render_menu(cb, db, settings, salon)
    await cb.answer()


@router.callback_query(K.Sch.filter(F.action == "reset"))
async def on_reset(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon) -> None:
    owner = owner_for(settings, cb.from_user.id)
    if not is_sandbox(owner):      # общий график мастера так не сбрасываем — только демо-копию
        return await cb.answer()
    await db.reset_schedule(owner)
    await render_menu(cb, db, settings, salon, prefix=f"{E.refresh} " + _("Вернул исходный график."))
    await cb.answer()


# ── часы и перерывы по дням недели ───────────────────────────────────────


async def render_week(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon, prefix: str = "") -> None:
    _owner, schedule = await _context(cb, db, settings, salon)
    text = (f"{E.clock} <b>" + _("Часы по дням недели") + "</b>\n\n"
            + _("Нажмите на день, чтобы изменить часы работы, добавить перерывы или сделать его выходным."))
    await show(cb, (prefix + "\n\n" + text) if prefix else text, K.schedule_week_kb(schedule.weekly, schedule.all_breaks()))


@router.callback_query(K.Sch.filter(F.action == "week"))
async def on_week(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon) -> None:
    await render_week(cb, db, settings, salon)
    await cb.answer()


def weekday_text(schedule: Schedule, wd: int) -> str:
    hours = schedule.weekly.get(wd)
    head = f"{E.calendar} <b>{cap(wd_full(wd))}</b>"
    if not hours:
        return f"{head}\n\n{E.moon} " + _("Выходной — клиенты не могут записаться на этот день недели.")
    breaks = schedule.weekday_breaks(wd)
    lines = [head, "", f"{E.clock} " + _("Работаю {hours}", hours=f"{hm(hours[0])}–{hm(hours[1])}")]
    if breaks:
        lines.append("☕ " + (_("Перерыв: {ranges}") if len(breaks) == 1 else _("Перерывы: {ranges}"))
                     .format(ranges=fmt_ranges(breaks)))
        lines.append("\n" + _("На время перерыва клиенты не могут записаться. Перерыв повторяется каждую неделю."))
    else:
        lines.append("☕ " + _("Перерывов нет"))
        lines.append("\n" + _("Добавьте перерыв, если в какие-то часы не хотите принимать клиентов — например, обед. "
                              "Можно несколько перерывов в день."))
    lines.append(_("Закрыть время только в одну дату — в «Закрыть день или часы»."))
    return "\n".join(lines)


async def render_weekday(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon, wd: int,
                         prefix: str = "", offer_all: tuple[int, int] | None = None) -> None:
    _owner, schedule = await _context(cb, db, settings, salon)
    text = weekday_text(schedule, wd)
    if offer_all and sum(1 for d in range(7) if schedule.weekly.get(d)) < 2:
        offer_all = None
    markup = K.schedule_weekday_kb(wd, schedule.weekly.get(wd), schedule.weekday_breaks(wd), offer_all)
    await show(cb, (prefix + "\n\n" + text) if prefix else text, markup)


@router.callback_query(K.Sch.filter(F.action == "wd"))
async def on_weekday(cb: CallbackQuery, callback_data: K.Sch, db: Database, settings: Settings, salon: Salon) -> None:
    if not 0 <= callback_data.wd <= 6:
        return await cb.answer()
    await render_weekday(cb, db, settings, salon, callback_data.wd)
    await cb.answer()


@router.callback_query(K.Sch.filter(F.action == "hours"))
async def on_hours(cb: CallbackQuery, callback_data: K.Sch, db: Database, settings: Settings, salon: Salon) -> None:
    if not 0 <= callback_data.wd <= 6:
        return await cb.answer()
    _owner, schedule = await _context(cb, db, settings, salon)
    wd = callback_data.wd
    hours = schedule.weekly.get(wd)
    now = f"{hm(hours[0])}–{hm(hours[1])}" if hours else _("выходной")
    text = (
        f"{E.calendar} <b>{cap(wd_full(wd))}</b> · " + _("сейчас {hours}", hours=now) + "\n\n"
        + _("Во сколько начинаете работу?")
    )
    await show(cb, text, K.schedule_start_kb(wd))
    await cb.answer()


@router.callback_query(K.Sch.filter(F.action == "start"))
async def on_start_hour(cb: CallbackQuery, callback_data: K.Sch, db: Database, settings: Settings, salon: Salon) -> None:
    wd, start = callback_data.wd, callback_data.m
    if not (0 <= wd <= 6 and 0 <= start < 24 * 60):
        return await cb.answer()
    text = (
        f"{E.calendar} <b>{cap(wd_full(wd))}</b> · " + _("начало в {time}", time=hm(start)) + "\n\n"
        + _("До скольки работаете?")
    )
    await show(cb, text, K.schedule_end_kb(wd, start))
    await cb.answer()


@router.callback_query(K.Sch.filter(F.action == "end"))
async def on_end_hour(cb: CallbackQuery, callback_data: K.Sch, db: Database, settings: Settings, salon: Salon) -> None:
    wd, start, end = callback_data.wd, callback_data.s, callback_data.m
    if not (0 <= wd <= 6 and 0 <= start < end <= 24 * 60):
        return await cb.answer()
    owner, schedule = await _context(cb, db, settings, salon)
    await set_hours(db, owner, schedule, wd, (start, end))
    await render_weekday(cb, db, settings, salon, wd,
                         prefix=f"{E.check_circle} {cap(wd_full(wd))}: {hm(start)}–{hm(end)} — " + _("сохранено."))
    await cb.answer(_("Сохранено"))


@router.callback_query(K.Sch.filter(F.action == "off"))
async def on_weekday_off(cb: CallbackQuery, callback_data: K.Sch, db: Database, settings: Settings, salon: Salon) -> None:
    if not 0 <= callback_data.wd <= 6:
        return await cb.answer()
    owner, schedule = await _context(cb, db, settings, salon)
    await set_hours(db, owner, schedule, callback_data.wd, None)
    await render_week(cb, db, settings, salon,
                      prefix=f"{E.moon} " + _("{day} теперь выходной.", day=cap(wd_full(callback_data.wd))))
    await cb.answer(_("Сохранено"))


# перерыв: начало → конец → сохранить


def break_starts(schedule: Schedule, wd: int) -> list[int]:
    """Когда может начаться новый перерыв: рабочее время вне уже заданных перерывов."""
    hours = schedule.weekly.get(wd)
    if not hours:
        return []
    breaks = schedule.weekday_breaks(wd)
    return [m for m in range(hours[0], hours[1], BREAK_STEP) if not any(s <= m < e for s, e in breaks)]


def break_ends(schedule: Schedule, wd: int, start: int) -> list[int]:
    """До скольки может длиться перерыв: до следующего перерыва или до конца дня (но не весь день)."""
    hours = schedule.weekly.get(wd)
    if not hours or start not in break_starts(schedule, wd):
        return []
    limit = min([s for s, _ in schedule.weekday_breaks(wd) if s > start] + [hours[1]])
    ends = list(range(start + BREAK_STEP, limit + 1, BREAK_STEP))
    if start == hours[0]:
        ends = [m for m in ends if m < hours[1]]
    return ends


@router.callback_query(K.Sch.filter(F.action == "brk"))
async def on_break_start(cb: CallbackQuery, callback_data: K.Sch, db: Database, settings: Settings, salon: Salon) -> None:
    if not 0 <= callback_data.wd <= 6:
        return await cb.answer()
    _owner, schedule = await _context(cb, db, settings, salon)
    wd = callback_data.wd
    starts = break_starts(schedule, wd)
    if not starts:
        return await cb.answer(_("В этот день нет свободного рабочего времени для перерыва"), show_alert=True)
    hours = schedule.weekly[wd]
    text = ("☕ <b>" + _("Перерыв") + f" · {wd_full(wd)}</b> ({hm(hours[0])}–{hm(hours[1])})\n\n"
            + _("Во сколько начинается перерыв?"))
    await show(cb, text, K.schedule_break_start_kb(wd, starts))
    await cb.answer()


@router.callback_query(K.Sch.filter(F.action == "brke"))
async def on_break_end(cb: CallbackQuery, callback_data: K.Sch, db: Database, settings: Settings, salon: Salon) -> None:
    if not 0 <= callback_data.wd <= 6:
        return await cb.answer()
    _owner, schedule = await _context(cb, db, settings, salon)
    wd, start = callback_data.wd, callback_data.s
    ends = break_ends(schedule, wd, start)
    if not ends:
        return await cb.answer(_("Перерыв не может начаться в это время"), show_alert=True)
    text = ("☕ <b>" + _("Перерыв") + f" · {wd_full(wd)}</b> · " + _("с {time}", time=hm(start)) + "\n\n"
            + _("До скольки перерыв?"))
    await show(cb, text, K.schedule_break_end_kb(wd, start, ends))
    await cb.answer()


@router.callback_query(K.Sch.filter(F.action == "brks"))
async def on_break_save(cb: CallbackQuery, callback_data: K.Sch, db: Database, settings: Settings, salon: Salon) -> None:
    wd, start, end = callback_data.wd, callback_data.s, callback_data.m
    if not 0 <= wd <= 6:
        return await cb.answer()
    owner, schedule = await _context(cb, db, settings, salon)
    if end not in break_ends(schedule, wd, start):
        return await cb.answer(_("Это время уже занято другим перерывом"), show_alert=True)
    try:
        await add_break(db, owner, schedule, wd, start, end)
    except ScheduleError as e:
        return await cb.answer(str(e), show_alert=True)
    await render_weekday(
        cb, db, settings, salon, wd,
        prefix=f"{E.check_circle} " + _("Перерыв {range} добавлен: клиенты больше не видят это время ({day}). "
                                        "Уже сделанные записи остаются в силе.",
                                        range=f"{hm(start)}–{hm(end)}", day=wd_short(wd)),
        offer_all=(start, end),
    )
    await cb.answer(_("Перерыв добавлен"))


@router.callback_query(K.Sch.filter(F.action == "brkall"))
async def on_break_everywhere(cb: CallbackQuery, callback_data: K.Sch, db: Database, settings: Settings,
                              salon: Salon) -> None:
    wd, start, end = callback_data.wd, callback_data.s, callback_data.m
    if not 0 <= wd <= 6:
        return await cb.answer()
    owner, schedule = await _context(cb, db, settings, salon)
    try:
        days = await add_break(db, owner, schedule, wd, start, end, everywhere=True)
    except ScheduleError as e:
        return await cb.answer(str(e), show_alert=True)
    names = ", ".join(cap(wd_short(d)) for d in days)
    await render_week(cb, db, settings, salon,
                      prefix=f"{E.check_circle} " + _("Перерыв {range} теперь каждый рабочий день: {days}.",
                                                      range=f"{hm(start)}–{hm(end)}", days=names))
    await cb.answer(_("Готово"))


@router.callback_query(K.Sch.filter(F.action == "brkdel"))
async def on_break_delete(cb: CallbackQuery, callback_data: K.Sch, db: Database, settings: Settings,
                          salon: Salon) -> None:
    wd, start, end = callback_data.wd, callback_data.s, callback_data.m
    owner, schedule = await _context(cb, db, settings, salon)
    try:
        await remove_break(db, owner, schedule, wd, start, end)
    except ScheduleError:
        return await cb.answer()
    await render_weekday(cb, db, settings, salon, wd,
                         prefix=f"{E.check_circle} " + _("Перерыв {range} убран — это время снова открыто для записи.",
                                                         range=f"{hm(start)}–{hm(end)}"))
    await cb.answer(_("Перерыв убран"))


# ── закрыть день или часы ────────────────────────────────────────────────


@router.callback_query(K.Sch.filter(F.action == "dates"))
async def on_dates(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon) -> None:
    _owner, schedule = await _context(cb, db, settings, salon)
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
        f"{E.lock} <b>" + _("Закрыть день или часы") + "</b>\n\n"
        + _("Выберите дату: в ней можно закрыть весь день (отпуск, больничный) или отдельные часы.") + "\n"
        + f"{E.lock} — " + _("день закрыт") + f", {E.pushpin} — " + _("закрыты некоторые часы")
        + f", {E.moon} — " + _("выходной по графику") + "."
    )
    await show(cb, text, K.schedule_dates_kb(days, d0))
    await cb.answer()


async def render_day(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon, day: str) -> None:
    _owner, schedule = await _context(cb, db, settings, salon)
    d = date.fromisoformat(day)
    d0 = today(settings)
    hours = schedule.weekly.get(d.weekday())
    closed = day in schedule.days_off
    bookings = await db.bookings_between(day, day, salon_id=settings.salon_id)
    head = f"{E.calendar} <b>{cap(fmt_date(d, d0))}</b>"

    if closed:
        text = f"{head}\n\n{E.lock} " + _("День закрыт для записи — клиенты его не видят.")
    elif hours is None:
        text = (f"{head}\n\n{E.moon} " + _("По графику выходной.") + "\n"
                + _("Чтобы работать в этот день недели, поменяйте часы в разделе «Часы по дням недели»."))
    else:
        text = (
            f"{head} · {hm(hours[0])}–{hm(hours[1])}\n\n"
            + _("Нажмите на час, чтобы закрыть его для записи — он станет красным. Нажмите ещё раз, чтобы открыть.")
        )
        if breaks := schedule.weekday_breaks(d.weekday()):
            text += "\n☕ " + (_("Перерыв по графику: {ranges} — меняется в «Часы по дням недели».")
                               if len(breaks) == 1 else
                               _("Перерывы по графику: {ranges} — меняются в «Часы по дням недели».")
                               ).format(ranges=fmt_ranges(breaks))
    if bookings:
        text += (f"\n\n{E.users} " + _("Записей на этот день: {n}.", n=len(bookings)) + " "
                 + _("Часы с записями отмечены {icon}.", icon=E.person) + " "
                 + _("Закрытие не отменяет уже сделанные записи."))

    chunks = schedule.hour_chunks(d)
    booked = {c for c in chunks for b in bookings if overlaps(c, c + 60, b.start_min, b.end_min)}
    markup = K.schedule_day_kb(day, chunks, schedule.blocks.get(day, set()), booked,
                               closed=closed, weekend=hours is None, on_break=schedule.break_chunks(d))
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
        return await cb.answer(_("Эта дата уже прошла"), show_alert=True)
    await render_day(cb, db, settings, salon, callback_data.day)
    await cb.answer()


@router.callback_query(K.Sch.filter(F.action == "hour"))
async def on_toggle_hour(cb: CallbackQuery, callback_data: K.Sch, db: Database, settings: Settings, salon: Salon) -> None:
    if not _valid_day(settings, callback_data.day):
        return await cb.answer()
    owner, schedule = await _context(cb, db, settings, salon)
    d = date.fromisoformat(callback_data.day)
    if callback_data.m not in schedule.hour_chunks(d):
        return await cb.answer()
    if callback_data.m in schedule.break_chunks(d):
        return await cb.answer(_("{time} — перерыв по графику. Его можно поменять в «Часы по дням недели».",
                                 time=hm(callback_data.m)), show_alert=True)
    now_closed = await db.toggle_blocked_hour(owner, callback_data.day, callback_data.m)
    await render_day(cb, db, settings, salon, callback_data.day)
    t = hm(callback_data.m)
    await cb.answer(_("{time} закрыто", time=t) if now_closed else _("{time} открыто", time=t))


@router.callback_query(K.Sch.filter(F.action.in_({"close", "open"})))
async def on_close_day(cb: CallbackQuery, callback_data: K.Sch, db: Database, settings: Settings, salon: Salon) -> None:
    if not _valid_day(settings, callback_data.day):
        return await cb.answer()
    owner = owner_for(settings, cb.from_user.id)
    close = callback_data.action == "close"
    await db.set_day_off(owner, callback_data.day, close)
    await render_day(cb, db, settings, salon, callback_data.day)
    await cb.answer(_("День закрыт") if close else _("День открыт"))
