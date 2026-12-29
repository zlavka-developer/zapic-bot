"""Панель мастера: расписание, заявки, подтверждение и отклонение."""

from __future__ import annotations

from datetime import date, timedelta

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from .. import accounts
from .. import keyboards as K
from .. import reviews as R
from .. import texts as T
from ..actions import can_manage, decide, open_requests, scope_for
from ..config import Settings
from ..db import Booking, Database
from ..emoji import E
from ..places import open_account, place_for, place_of
from ..roles import MASTER, switch_role
from ..salon import Salon
from ..timezones import tz_label
from ..schedule import Schedule, schedule_for
from ..ui import remove_reply_keyboard, safe_send, show, today
from ..i18n import _, plural, tr_title
from ..utils import cap, esc, fmt_date, fmt_price, fmt_ranges, free_windows, hm, now_local, start_dt, unanswered
from .states import BookingForm

router = Router(name="master")


def _status_icon(b: Booking) -> str:
    return str(E.cross if b.no_show else E.verified if b.status == "confirmed" else E.pending)


def _booking_line(b: Booking, compact: bool = False) -> str:
    sample = " <i>(" + _("пример") + ")</i>" if b.is_demo_sample else ""
    title = esc(tr_title(b.service_title))
    if compact:  # неделя: одна строка на запись, чтобы влезть в лимит сообщения
        return f"{_status_icon(b)} <b>{hm(b.start_min)}</b> {title} — {esc(b.shown_name)}{sample}"
    phone = f" · {esc(b.phone)}" if not b.is_demo_sample else ""
    return (
        f"{_status_icon(b)} <b>{hm(b.start_min)}–{hm(b.end_min)}</b> {title}\n"
        f"      {esc(b.shown_name)}{sample}{phone}"
    )


# ── панель ───────────────────────────────────────────────────────────────


async def render_panel(event: CallbackQuery | Message, db: Database, settings: Settings) -> None:
    uid = event.from_user.id
    scope = scope_for(settings, uid)
    d0 = today(settings)
    week = [b for b in await db.bookings_between(d0.isoformat(), (d0 + timedelta(days=6)).isoformat(), scope,
                                                    salon_id=settings.salon_id)
            if not unanswered(b, settings.tz) and not b.no_show]
    today_list = [b for b in week if b.day == d0.isoformat()]
    pending = await open_requests(db, settings, scope)
    revenue = sum(b.price for b in week)

    others, own = [], await db.accounts_of(uid) if settings.salon_id else []
    for a in own:
        if a.id != settings.salon_id:
            place, _salon = await open_account(db, settings, a)
            others.append((a.id, a.name, len(await open_requests(db, place, None))))

    text = f"{E.briefcase} <b>" + _("Панель мастера") + "</b>\n"
    if others:
        text += _("Открыт кабинет «{name}»", name=esc(next(a.name for a in own if a.id == settings.salon_id))) + "\n"
    if settings.demo_mode and scope is not None:
        text += (
            f"\n{E.robot} <i>" + _("Демо, вы в режиме мастера: здесь ваши тестовые записи и несколько примеров. "
                                    "Настоящий мастер видит всех клиентов. Чтобы записаться самому — "
                                    "«Режим клиента».") + "</i>\n"
        )
    if settings.webapp_url:
        text += f"\n{E.diamond} " + _("Всё то же самое — удобнее в <b>кабинете мастера</b>: кнопка ниже.") + "\n"
    text += (
        f"\n{E.sun} " + _("Сегодня:") + f" <b>{plural(len(today_list), 'запись', 'записи', 'записей')}</b>"
        + f"\n{E.calendar} " + _("На 7 дней:") + f" <b>{plural(len(week), 'запись', 'записи', 'записей')}</b>"
        + f"\n{E.pending} " + _("Ждут подтверждения:") + f" <b>{len(pending)}</b>"
        + f"\n{E.growth} " + _("Ожидаемая выручка за 7 дней:") + f" <b>{fmt_price(revenue, settings.currency)}</b>"
        + f"\n{E.clock} " + _("Часовой пояс:") + f" {tz_label(settings.tz)}"
    )
    await show(event, text, K.master_panel_kb(settings, len(pending), others))


async def _guard(cb: CallbackQuery, settings: Settings) -> bool:
    if settings.can_open_panel(cb.from_user.id):
        return True
    await cb.answer(_("Раздел доступен только мастеру"), show_alert=True)
    return False


@router.message(Command("master"))
async def cmd_master(message: Message, state: FSMContext, db: Database, settings: Settings, salon: Salon) -> None:
    uid = message.from_user.id
    if not settings.can_open_panel(uid) and settings.own_salon_id:   # открыт чужой мастер — ведём в свой кабинет
        await db.set_place(uid, settings.own_salon_id)
        settings, _salon = await place_for(db, settings, salon, uid)
    if not settings.can_open_panel(uid):
        rows = K.signup_rows(settings) if settings.root.lobby else []
        await message.answer(f"{E.lock} " + _("Панель доступна только мастеру."), reply_markup=K.kb(*rows) if rows else None)
        return
    if await state.get_state() == BookingForm.phone.state:
        await remove_reply_keyboard(message.bot, message.chat.id)
    await state.clear()
    await switch_role(db, settings, uid, MASTER)
    await render_panel(message, db, settings)


@router.callback_query(K.Master.filter(F.action == "panel"))
async def on_panel(cb: CallbackQuery, state: FSMContext, db: Database, settings: Settings) -> None:
    if not await _guard(cb, settings):
        return
    await state.clear()
    await switch_role(db, settings, cb.from_user.id, MASTER)
    await render_panel(cb, db, settings)
    await cb.answer()


# ── расписание ───────────────────────────────────────────────────────────


def _day_block(schedule: Schedule, d: date, bookings: list[Booking], d0: date, compact: bool = False) -> str:
    head = f"<b>{cap(fmt_date(d, d0))}</b>"
    if schedule.hours(d) is None and not bookings:
        return f"{head} — " + _("выходной")
    if not bookings:
        return f"{head} — " + _("записей нет")
    lines = [f"{head} — {plural(len(bookings), 'запись', 'записи', 'записей')}"]
    lines += [_booking_line(b, compact) for b in bookings]
    return "\n".join(lines)


@router.callback_query(K.Master.filter(F.action == "today"))
async def on_today(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon) -> None:
    if not await _guard(cb, settings):
        return
    d0 = today(settings)
    scope = scope_for(settings, cb.from_user.id)
    bookings = await db.bookings_between(d0.isoformat(), d0.isoformat(), scope, salon_id=settings.salon_id)
    # «Свободно» считаем по всем активным записям дня, а не только видимым в демо
    schedule = await schedule_for(db, settings, salon, cb.from_user.id)
    all_busy = await db.busy_intervals(d0.isoformat(), settings.salon_id) + schedule.closed(d0)
    text = f"{E.sun} <b>" + _("Расписание на сегодня") + "</b>\n\n" + _day_block(schedule, d0, bookings, d0)
    if breaks := schedule.breaks_on(d0):
        text += "\n☕ " + (_("Перерыв: {ranges}") if len(breaks) == 1 else _("Перерывы: {ranges}")
                           ).format(ranges=fmt_ranges(breaks))
    if schedule.hours(d0) is not None:
        windows = free_windows(schedule.hours(d0), all_busy)
        text += "\n\n" + (f"{E.eye} " + _("Свободно:") + " " + ", ".join(f"{hm(s)}–{hm(e)}" for s, e in windows)
                          if windows else f"{E.lock} " + _("Свободных окон нет"))
    await show(cb, text, K.master_back_kb())
    await cb.answer()


@router.callback_query(K.Master.filter(F.action == "week"))
async def on_week(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon) -> None:
    if not await _guard(cb, settings):
        return
    d0 = today(settings)
    scope = scope_for(settings, cb.from_user.id)
    bookings = await db.bookings_between(d0.isoformat(), (d0 + timedelta(days=6)).isoformat(), scope,
                                         salon_id=settings.salon_id)
    schedule = await schedule_for(db, settings, salon, cb.from_user.id)
    blocks = []
    for i in range(7):
        d = d0 + timedelta(days=i)
        blocks.append(_day_block(schedule, d, [b for b in bookings if b.day == d.isoformat()], d0, compact=True))
    text = f"{E.calendar} <b>" + _("Расписание на неделю") + "</b>\n\n" + "\n\n".join(blocks)
    await show(cb, text, K.master_back_kb())
    await cb.answer()


# ── заявки ───────────────────────────────────────────────────────────────


async def render_pending(cb: CallbackQuery, db: Database, settings: Settings, prefix: str = "") -> None:
    d0 = today(settings)
    pending = await open_requests(db, settings, scope_for(settings, cb.from_user.id))
    if not pending:
        text = f"{E.pending} <b>" + _("Ждут подтверждения") + "</b>\n\n" + _("Новых заявок нет") + f" {E.check_circle}"
    else:
        parts = [f"{E.pending} <b>" + _("Ждут подтверждения") + "</b>"]
        for b in pending:
            parts.append(
                f"<b>#{b.id} · {fmt_date(b.day, d0)}, {hm(b.start_min)}–{hm(b.end_min)}</b>\n"
                f"{E.brush} {esc(tr_title(b.service_title))} · {fmt_price(b.price, b.currency)}\n"
                f"{E.person_circle} {T.client_link(b)} · {esc(b.phone)}\n" + T.master_prepay_line(b, d0)
            )
        text = "\n\n".join(p.rstrip() for p in parts)
    if prefix:
        text = prefix + "\n\n" + text
    await show(cb, text, K.master_pending_kb(pending))


@router.callback_query(K.Master.filter(F.action == "pending"))
async def on_pending(cb: CallbackQuery, db: Database, settings: Settings) -> None:
    if not await _guard(cb, settings):
        return
    await render_pending(cb, db, settings)
    await cb.answer()


@router.callback_query(K.Master.filter(F.action.in_({"accept", "free", "decline"})))
async def on_decide(cb: CallbackQuery, callback_data: K.Master, db: Database, settings: Settings, salon: Salon) -> None:
    booking = await db.get_booking(callback_data.id)
    here = settings.salon_id
    if booking is not None:   # карточка в чате — от записи своего кабинета, даже если сейчас открыт другой
        settings, salon = await place_of(db, settings, salon, booking)
    if booking is None or not can_manage(settings, cb.from_user.id, booking):
        return await cb.answer(_("Недостаточно прав для этой заявки"), show_alert=True)

    accept = callback_data.action != "decline"
    cards = await db.master_cards(booking.id)
    is_card = any(chat == cb.message.chat.id and mid == cb.message.message_id for chat, mid, _kind in cards) \
        if cb.message else False
    changed = await decide(cb.bot, db, settings, salon, booking, accept, prepaid=callback_data.action == "accept")

    if not changed:
        await cb.answer(_("Время этой записи уже прошло") if unanswered(booking, settings.tz)
                        else _("Заявка уже обработана"), show_alert=True)
    else:
        await cb.answer(_("Запись подтверждена") if accept else _("Запись отклонена"))
    if not is_card and settings.salon_id == here:
        prefix = ""
        if changed:
            prefix = (f"{E.verified} " + _("Запись #{id} подтверждена", id=booking.id) if accept
                      else f"{E.cross} " + _("Запись #{id} отклонена", id=booking.id))
        await render_pending(cb, db, settings, prefix=prefix)


# ── отзывы ───────────────────────────────────────────────────────────────


@router.callback_query(K.Master.filter(F.action == "reviews"))
async def on_master_reviews(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon) -> None:
    if not await _guard(cb, settings):
        return
    d0 = today(settings)
    found = await R.for_master(db, settings, salon, cb.from_user.id, d0)
    await show(cb, T.reviews_page(found.items, found.count, found.avg, d0, for_master=True), K.master_reviews_kb())
    await cb.answer()


# ── ссылка для клиентов ──────────────────────────────────────────────────


@router.callback_query(K.Master.filter(F.action == "link"))
async def on_link(cb: CallbackQuery, db: Database, settings: Settings) -> None:
    account = await db.account(settings.salon_id) if settings.can_open_panel(cb.from_user.id) else None
    if account is None:
        return await cb.answer(_("Раздел доступен только мастеру"), show_alert=True)
    await show(cb, T.my_link(await accounts.link(cb.bot, account)), K.master_back_kb())
    await cb.answer()


# ── демо: напоминания и сообщения после визита прямо сейчас ───────────────


async def _own_confirmed(cb: CallbackQuery, db: Database, settings: Settings, upcoming_only: bool) -> Booking | None:
    d0 = today(settings)
    since = d0.isoformat() if upcoming_only else "0000-01-01"
    found = await db.bookings_between(since, "9999-12-31", cb.from_user.id, statuses=("confirmed",))
    now = now_local(settings.tz)
    own = [b for b in found if b.user_id == cb.from_user.id
           and (not upcoming_only or start_dt(b.day, b.start_min, settings.tz) > now)]
    return own[0] if own else None


@router.callback_query(K.Master.filter(F.action == "remind"))
async def on_test_reminder(cb: CallbackQuery, db: Database, settings: Settings, salon: Salon) -> None:
    if settings.salon_id or not await _guard(cb, settings):   # только в демо
        return
    b = await _own_confirmed(cb, db, settings, upcoming_only=True)
    if b is None:
        return await cb.answer(
            _("Сначала запишитесь и подтвердите заявку в панели — потом пришлю напоминание."), show_alert=True
        )
    d0 = today(settings)
    await cb.answer(_("Отправляю напоминание"))
    await safe_send(cb.bot, cb.from_user.id, T.reminder(b, salon, d0), K.reminder_kb(b.id))
    if settings.remind_soon_minutes > 0:
        note = T.demo_when_note(_("за 2 часа до визита"))
        await safe_send(cb.bot, cb.from_user.id, note + T.reminder_soon(b, salon, d0), K.reminder_soon_kb(b.id))


@router.callback_query(K.Master.filter(F.action == "after"))
async def on_test_after_visit(cb: CallbackQuery, db: Database, settings: Settings) -> None:
    if settings.salon_id or not await _guard(cb, settings):   # только в демо
        return
    b = await _own_confirmed(cb, db, settings, upcoming_only=False)
    if b is None:
        return await cb.answer(
            _("Сначала запишитесь и подтвердите заявку в панели — потом пришлю напоминание."), show_alert=True
        )
    d0 = today(settings)
    await cb.answer(_("Отправляю сообщения после визита"))
    await safe_send(cb.bot, cb.from_user.id, T.demo_when_note(_("через пару часов после визита")) + T.review_ask(b, d0),
                    K.review_kb(b.id))
    await safe_send(cb.bot, cb.from_user.id,
                    T.demo_when_note(_("через несколько недель, когда пора обновить")) + T.return_ask(b, d0),
                    K.return_kb(settings, b.id))
