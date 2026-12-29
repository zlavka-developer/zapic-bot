"""Запись: услуги (можно несколько) → день → время → имя и телефон → подтверждение."""

from __future__ import annotations

from datetime import date

from aiogram import F, Router
from aiogram.filters import Command, or_f
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from .. import keyboards as K
from .. import prepay
from .. import texts as T
from ..actions import Closed, TooMany, book_as_client
from ..config import Settings
from ..db import Database, SlotTaken
from ..places import follow
from ..paws import discount_for, with_discount
from ..salon import Combo, Salon
from ..schedule import schedule_for
from ..slots import available_days, available_starts
from ..ui import remove_reply_keyboard, show, today
from ..utils import clean_name, fmt_price, normalize_phone
from ..i18n import _, variants
from .common import client_screen
from .states import BookingForm

router = Router(name="booking")


# ── экраны ───────────────────────────────────────────────────────────────


async def show_services(event, state: FSMContext, settings: Settings, salon: Salon) -> None:
    await state.set_state(None)
    if not salon.is_open:
        return await show(event, T.booking_closed(salon), K.contacts_kb(settings, salon))
    selected = (await state.get_data()).get("service_ids", [])
    combo = salon.combo(selected)
    await show(event, T.step_service(combo), K.services_kb(salon, combo.ids if combo else []))


async def show_days(event, state: FSMContext, db: Database, settings: Settings, salon: Salon, combo: Combo) -> None:
    await state.set_state(None)
    await state.update_data(service_ids=combo.ids)
    days = await available_days(db, settings, salon, combo, event.from_user.id)
    await show(event, T.step_day(combo, bool(days)), K.days_kb(days, today(settings)))


async def show_times(event, state: FSMContext, db: Database, settings: Settings, salon: Salon,
                     combo: Combo, d: date, prefix: str = "") -> None:
    await state.set_state(None)
    await state.update_data(service_ids=combo.ids, day=d.isoformat())
    starts = await available_starts(db, settings, salon, combo, d, event.from_user.id)
    text = T.step_time(combo, d, today(settings), starts)
    await show(event, (prefix + "\n\n" + text) if prefix else text, K.times_kb(starts))


async def show_summary(event, state: FSMContext, db: Database, settings: Settings, salon: Salon) -> None:
    data = await state.get_data()
    combo = salon.combo(data.get("service_ids", []))
    percent = await discount_for(db, settings, event.from_user.id)
    price = with_discount(combo.price, percent)
    details = T.booking_details(
        combo.title, price, combo.duration, data["day"], data["start"],
        today(settings), data["name"], data["phone"], combo.currency, percent,
    )
    ask = await prepay.amount_for(db, settings, event.from_user.id, data["phone"], price)
    await show(event, T.summary(details, fmt_price(ask, combo.currency) if ask else ""), K.summary_kb())


async def expired(cb: CallbackQuery, state: FSMContext, salon: Salon) -> None:
    await state.clear()
    await show(cb, T.session_expired() + "\n\n" + T.step_service(), K.services_kb(salon))
    await cb.answer()


async def _context(state: FSMContext, salon: Salon, *keys: str) -> tuple[dict, Combo | None]:
    data = await state.get_data()
    combo = salon.combo(data.get("service_ids", []))
    if combo is None or any(k not in data for k in keys):
        return data, None
    return data, combo


# ── есть мини-приложение: в чате не записываем, зовём туда ─────────────────


def in_app(_event, settings: Settings) -> bool:
    return bool(settings.webapp_url)


@router.message(Command("book"), in_app)
async def cmd_book_in_app(message: Message, state: FSMContext, settings: Settings, salon: Salon) -> None:
    await state.clear()
    text, markup = client_screen(settings, salon, message.from_user.id)
    await message.answer(text, reply_markup=markup)


@router.callback_query(K.Rebook.filter(), in_app)
async def on_rebook_in_app(cb: CallbackQuery, callback_data: K.Rebook, db: Database, settings: Settings, salon: Salon) -> None:
    """Кнопка из старого сообщения: приложение откроется у того же мастера, с теми же услугами."""
    booking = await db.get_booking(callback_data.id)
    mine = booking is not None and booking.user_id == cb.from_user.id
    if mine:
        settings, salon = await follow(db, settings, salon, booking)
    text, markup = client_screen(settings, salon, cb.from_user.id)
    if mine and salon.is_open:
        markup = K.kb([K.book_btn(settings, booking_id=booking.id)])
    await show(cb, text, markup)
    await cb.answer()


@router.callback_query(or_f(K.Menu.filter(F.action == "book"), K.Svc.filter(), K.Day.filter(), K.Slot.filter(),
                            K.Flow.filter()), in_app)
async def on_step_in_app(cb: CallbackQuery, state: FSMContext, settings: Settings, salon: Salon) -> None:
    """Кнопки записи из старых сообщений."""
    await state.clear()
    if settings.lobby:
        return await cb.answer(_("Кнопка устарела — откройте меню заново: /start"), show_alert=True)
    await show(cb, *client_screen(settings, salon, cb.from_user.id))
    await cb.answer()


# ── шаг 1: услуги ────────────────────────────────────────────────────────


@router.callback_query(K.Menu.filter(F.action == "book"))
async def on_book(cb: CallbackQuery, state: FSMContext, settings: Settings, salon: Salon) -> None:
    await state.set_data({})
    await show_services(cb, state, settings, salon)
    await cb.answer()


@router.callback_query(K.Flow.filter(F.action == "services"))
async def on_back_to_services(cb: CallbackQuery, state: FSMContext, settings: Settings, salon: Salon) -> None:
    data = await state.get_data()
    await state.set_data({"service_ids": data.get("service_ids", [])})  # выбор услуг сохраняем
    await show_services(cb, state, settings, salon)
    await cb.answer()


@router.message(Command("book"))
async def cmd_book(message: Message, state: FSMContext, settings: Settings, salon: Salon) -> None:
    if await state.get_state() == BookingForm.phone.state:
        await remove_reply_keyboard(message.bot, message.from_user.id)
    await state.clear()
    await show_services(message, state, settings, salon)


@router.callback_query(K.Svc.filter())
async def on_toggle_service(cb: CallbackQuery, callback_data: K.Svc, state: FSMContext,
                            db: Database, settings: Settings, salon: Salon) -> None:
    service = salon.service(callback_data.id)
    if service is None:
        return await expired(cb, state, salon)
    data = await state.get_data()
    selected = [i for i in data.get("service_ids", []) if salon.service(i)]
    if service.id in selected:
        selected.remove(service.id)
    else:
        combo = salon.combo([*selected, service.id])
        schedule = await schedule_for(db, settings, salon, cb.from_user.id)
        if combo.duration > schedule.longest_day:
            return await cb.answer(T.too_long_visit(), show_alert=True)
        selected.append(service.id)
    await state.set_data({"service_ids": selected})
    await show_services(cb, state, settings, salon)
    await cb.answer()


@router.callback_query(K.Rebook.filter())
async def on_rebook(cb: CallbackQuery, callback_data: K.Rebook, state: FSMContext,
                    db: Database, settings: Settings, salon: Salon) -> None:
    """После отказа мастера — те же услуги, выбрать другое время."""
    booking = await db.get_booking(callback_data.id)
    if booking is None or booking.user_id != cb.from_user.id:
        booking = None
    else:
        settings, salon = await follow(db, settings, salon, booking)
    combo = salon.combo(booking.service_id.split(",")) if booking and salon.is_open else None
    await state.clear()
    if combo is None:
        await show_services(cb, state, settings, salon)
    else:
        await show_days(cb, state, db, settings, salon, combo)
    await cb.answer()


# ── шаг 2: день ──────────────────────────────────────────────────────────


@router.callback_query(K.Flow.filter(F.action == "days"))
async def on_days(cb: CallbackQuery, state: FSMContext, db: Database, settings: Settings, salon: Salon) -> None:
    _data, combo = await _context(state, salon)
    if combo is None:
        await show_services(cb, state, settings, salon)
        return await cb.answer(_("Отметьте хотя бы одну услугу"))
    await show_days(cb, state, db, settings, salon, combo)
    await cb.answer()


# ── шаг 3: время ─────────────────────────────────────────────────────────


@router.callback_query(K.Day.filter())
async def on_day(cb: CallbackQuery, callback_data: K.Day, state: FSMContext,
                 db: Database, settings: Settings, salon: Salon) -> None:
    _data, combo = await _context(state, salon)
    if combo is None:
        return await expired(cb, state, salon)
    await show_times(cb, state, db, settings, salon, combo, date.fromisoformat(callback_data.day))
    await cb.answer()


@router.callback_query(K.Flow.filter(F.action == "times"))
async def on_back_to_times(cb: CallbackQuery, state: FSMContext, db: Database, settings: Settings, salon: Salon) -> None:
    data, combo = await _context(state, salon, "day")
    if combo is None:
        return await expired(cb, state, salon)
    await show_times(cb, state, db, settings, salon, combo, date.fromisoformat(data["day"]))
    await cb.answer()


# ── шаг 4: контакты ──────────────────────────────────────────────────────


@router.callback_query(K.Slot.filter())
async def on_slot(cb: CallbackQuery, callback_data: K.Slot, state: FSMContext,
                  db: Database, settings: Settings, salon: Salon) -> None:
    data, combo = await _context(state, salon, "day")
    if combo is None:
        return await expired(cb, state, salon)
    d = date.fromisoformat(data["day"])
    if callback_data.minute not in await available_starts(db, settings, salon, combo, d, cb.from_user.id):
        await show_times(cb, state, db, settings, salon, combo, d, prefix=T.slot_taken())
        return await cb.answer()
    await state.update_data(start=callback_data.minute)

    user = await db.get_user(cb.from_user.id)
    if user and user.name and user.phone:
        await show(cb, T.step_contacts_known(user.name, user.phone), K.known_contacts_kb())
    else:
        await state.set_state(BookingForm.name)
        await show(cb, T.step_name(), K.ask_name_kb())
    await cb.answer()


@router.callback_query(K.Flow.filter(F.action == "me"))
async def on_use_saved(cb: CallbackQuery, state: FSMContext, db: Database, settings: Settings, salon: Salon) -> None:
    _data, combo = await _context(state, salon, "day", "start")
    user = await db.get_user(cb.from_user.id)
    if combo is None or not (user and user.name and user.phone):
        return await expired(cb, state, salon)
    await state.update_data(name=user.name, phone=user.phone)
    await show_summary(cb, state, db, settings, salon)
    await cb.answer()


@router.callback_query(K.Flow.filter(F.action == "other"))
async def on_other_contacts(cb: CallbackQuery, state: FSMContext, salon: Salon) -> None:
    _data, combo = await _context(state, salon, "day", "start")
    if combo is None:
        return await expired(cb, state, salon)
    await state.set_state(BookingForm.name)
    await show(cb, T.step_name(), K.ask_name_kb())
    await cb.answer()


@router.message(BookingForm.name, F.text)
async def on_name(message: Message, state: FSMContext) -> None:
    name = clean_name(message.text)
    if name is None:
        await message.answer(T.bad_name())
        return
    await state.update_data(name=name)
    await state.set_state(BookingForm.phone)
    await message.answer(T.step_phone(name), reply_markup=K.phone_request_kb())


@router.message(BookingForm.name)
async def on_name_other(message: Message) -> None:
    await message.answer(T.bad_name())


def _is_cancel(text: str | None) -> bool:
    # кнопка на клавиатуре — на языке, который был при её показе; принимаем любой
    return bool(text) and any(text.strip().endswith(label) for label in variants("Отменить запись"))


@router.message(BookingForm.phone, F.text.func(_is_cancel))
async def on_phone_cancel(message: Message, state: FSMContext, settings: Settings) -> None:
    await state.clear()
    await remove_reply_keyboard(message.bot, message.chat.id)
    await message.answer(T.booking_cancelled_by_user(), reply_markup=K.client_menu(settings, message.from_user.id))


@router.message(BookingForm.phone, F.contact)
@router.message(BookingForm.phone, F.text)
async def on_phone(message: Message, state: FSMContext, db: Database, settings: Settings, salon: Salon) -> None:
    raw = message.contact.phone_number if message.contact else message.text
    phone = normalize_phone(raw)
    if phone is None:
        await message.answer(T.bad_phone())
        return
    data, combo = await _context(state, salon, "day", "start", "name")
    if combo is None:
        await state.clear()
        await remove_reply_keyboard(message.bot, message.chat.id)
        await message.answer(T.session_expired(), reply_markup=K.services_kb(salon))
        return
    await db.save_contacts(message.from_user.id, data["name"], phone)
    await state.update_data(phone=phone)
    await state.set_state(None)
    await remove_reply_keyboard(message.bot, message.chat.id)
    await show_summary(message, state, db, settings, salon)


@router.message(BookingForm.phone)
async def on_phone_other(message: Message) -> None:
    await message.answer(T.bad_phone())


# ── подтверждение ────────────────────────────────────────────────────────


@router.callback_query(K.Flow.filter(F.action == "confirm"))
async def on_confirm(cb: CallbackQuery, state: FSMContext, db: Database, settings: Settings, salon: Salon) -> None:
    data, combo = await _context(state, salon, "day", "start", "name", "phone")
    if combo is None:
        return await expired(cb, state, salon)

    d = date.fromisoformat(data["day"])
    try:
        booking = await book_as_client(
            cb.bot, db, settings, salon, user_id=cb.from_user.id, username=cb.from_user.username,
            combo=combo, d=d, start=data["start"], name=data["name"], phone=data["phone"],
        )
    except TooMany as e:
        await state.clear()
        await show(cb, T.too_many(settings.max_active_per_user), K.my_bookings_kb(settings, e.upcoming))
        return await cb.answer()
    except Closed:
        await state.clear()
        await show(cb, T.booking_closed(salon), K.contacts_kb(settings, salon))
        return await cb.answer()
    except SlotTaken:
        await show_times(cb, state, db, settings, salon, combo, d, prefix=T.slot_taken())
        return await cb.answer()

    await state.clear()
    await show(cb, T.booking_sent(booking, today(settings), await prepay.details_of(db, booking)), K.sent_kb(booking))
    await cb.answer(_("Заявка отправлена мастеру"))


@router.callback_query(K.Flow.filter(F.action == "cancel"))
async def on_cancel(cb: CallbackQuery, state: FSMContext, settings: Settings) -> None:
    await state.clear()
    await show(cb, T.booking_cancelled_by_user(), K.client_menu(settings, cb.from_user.id))
    await cb.answer()
