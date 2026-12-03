"""Клавиатуры и callback-данные. На кнопках — премиум-иконки (icon_custom_emoji_id)."""

from __future__ import annotations

from datetime import date

from aiogram.filters.callback_data import CallbackData
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from .db import Booking
from .emoji import PE, E, by_name, runtime
from .salon import Salon
from .utils import day_button_label, fmt_date_short, fmt_price, hm

# ── callback-данные ──────────────────────────────────────────────────────


class Menu(CallbackData, prefix="m"):
    action: str  # home | book | my | services | contacts | map | about | master


class Svc(CallbackData, prefix="s"):
    id: str  # нажатие отмечает услугу или снимает отметку


class Rebook(CallbackData, prefix="rb"):
    id: int  # запись, услуги которой нужно выбрать заново (после отказа мастера)


class Day(CallbackData, prefix="d"):
    day: str  # YYYY-MM-DD


class Slot(CallbackData, prefix="t"):
    minute: int


class Flow(CallbackData, prefix="f"):
    action: str  # services | days | times | me | other | confirm | cancel


class My(CallbackData, prefix="my"):
    action: str  # ask | yes | keep
    id: int


class Master(CallbackData, prefix="ms"):
    action: str  # panel | today | week | pending | accept | decline | remind
    id: int = 0


class Remind(CallbackData, prefix="r"):
    action: str  # yes | no
    id: int


# ── конструкторы кнопок ─────────────────────────────────────────────────


def ib(
    text: str,
    icon: PE | None = None,
    *,
    cb: CallbackData | str | None = None,
    url: str | None = None,
    style: str | None = None,
) -> InlineKeyboardButton:
    """Inline-кнопка с премиум-иконкой. Без Premium — обычный эмодзи в начале текста."""
    kwargs: dict = {}
    if icon is not None:
        if runtime.buttons:
            kwargs["icon_custom_emoji_id"] = icon.id
        else:
            text = f"{icon.fb} {text}"
    if style and runtime.styles:
        kwargs["style"] = style
    if url:
        kwargs["url"] = url
    else:
        kwargs["callback_data"] = cb.pack() if isinstance(cb, CallbackData) else cb
    return InlineKeyboardButton(text=text, **kwargs)


def kb(*rows: list[InlineKeyboardButton] | InlineKeyboardButton) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[r if isinstance(r, list) else [r] for r in rows])


def chunk(items: list, size: int) -> list[list]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def home_btn() -> InlineKeyboardButton:
    return ib("Главное меню", E.home, cb=Menu(action="home"))


# ── экраны клиента ───────────────────────────────────────────────────────


def main_menu(show_panel: bool, demo: bool) -> InlineKeyboardMarkup:
    rows: list = [
        [ib("Записаться", E.calendar, cb=Menu(action="book"), style="primary")],
        [ib("Мои записи", E.checkbox, cb=Menu(action="my")),
         ib("Услуги и цены", E.wallet, cb=Menu(action="services"))],
        [ib("Как нас найти", E.pin, cb=Menu(action="contacts"))],
    ]
    if demo:
        rows[-1].append(ib("Что умеет бот", E.bulb, cb=Menu(action="about")))
    if show_panel:
        rows.append([ib("Панель мастера" + (" · демо" if demo else ""), E.briefcase, cb=Master(action="panel"))])
    return kb(*rows)


def services_kb(salon: Salon, selected: list[str] | tuple[str, ...] = ()) -> InlineKeyboardMarkup:
    """Список услуг-переключателей: выбранные — зелёные с галочкой."""
    rows = []
    for s in salon.services:
        on = s.id in selected
        rows.append([ib(f"{s.title} — {fmt_price(s.price)}", E.check if on else by_name(s.icon),
                        cb=Svc(id=s.id), style="success" if on else None)])
    combo = salon.combo(selected)
    if combo:
        rows.append([ib(f"Далее · {fmt_price(combo.price)}", E.forward, cb=Flow(action="days"), style="primary")])
    rows.append([ib("Назад", E.back, cb=Menu(action="home"))])
    return kb(*rows)


def days_kb(days: list[date], today: date) -> InlineKeyboardMarkup:
    buttons = [ib(day_button_label(d, today), cb=Day(day=d.isoformat())) for d in days]
    rows = chunk(buttons, 3)
    rows.append([ib("К услугам", E.back, cb=Flow(action="services"))])
    return kb(*rows)


def times_kb(starts: list[int]) -> InlineKeyboardMarkup:
    buttons = [ib(hm(t), cb=Slot(minute=t)) for t in starts]
    rows = chunk(buttons, 4)
    rows.append([ib("Другой день", E.back, cb=Flow(action="days"))])
    return kb(*rows)


def known_contacts_kb() -> InlineKeyboardMarkup:
    return kb(
        [ib("Да, всё верно", E.check, cb=Flow(action="me"), style="success")],
        [ib("Указать другие данные", E.edit, cb=Flow(action="other"))],
        [ib("Другое время", E.back, cb=Flow(action="times"))],
    )


def ask_name_kb() -> InlineKeyboardMarkup:
    return kb([ib("Другое время", E.back, cb=Flow(action="times"))])


def phone_request_kb() -> ReplyKeyboardMarkup:
    button = KeyboardButton(text="Отправить мой номер", request_contact=True)
    if runtime.buttons:
        button.icon_custom_emoji_id = E.phone.id
    else:
        button.text = f"{E.phone.fb} {button.text}"
    return ReplyKeyboardMarkup(
        keyboard=[[button], [KeyboardButton(text="Отменить запись")]],
        resize_keyboard=True,
        one_time_keyboard=True,
        input_field_placeholder="+7 900 123-45-67",
    )


def summary_kb() -> InlineKeyboardMarkup:
    return kb(
        [ib("Подтвердить запись", E.check, cb=Flow(action="confirm"), style="success")],
        [ib("Изменить время", E.clock, cb=Flow(action="times")),
         ib("Изменить данные", E.edit, cb=Flow(action="other"))],
        [ib("Отменить", E.cross, cb=Flow(action="cancel"), style="danger")],
    )


def after_booking_kb() -> InlineKeyboardMarkup:
    return kb(
        [ib("Мои записи", E.checkbox, cb=Menu(action="my")), home_btn()],
    )


def my_bookings_kb(bookings: list[Booking]) -> InlineKeyboardMarkup:
    rows: list = [
        [ib(f"Отменить {fmt_date_short(b.day)}, {hm(b.start_min)}", E.trash, cb=My(action="ask", id=b.id))]
        for b in bookings
    ]
    rows.append([ib("Записаться ещё", E.plus_circle, cb=Menu(action="book")), home_btn()])
    return kb(*rows)


def cancel_confirm_kb(booking_id: int) -> InlineKeyboardMarkup:
    return kb(
        [ib("Да, отменить", E.trash, cb=My(action="yes", id=booking_id), style="danger")],
        [ib("Нет, оставить", E.back, cb=My(action="keep", id=booking_id))],
    )


def empty_my_kb() -> InlineKeyboardMarkup:
    return kb([ib("Записаться", E.calendar, cb=Menu(action="book"), style="primary")], [home_btn()])


def services_info_kb() -> InlineKeyboardMarkup:
    return kb([ib("Записаться", E.calendar, cb=Menu(action="book"), style="primary")], [home_btn()])


def contacts_kb(salon: Salon) -> InlineKeyboardMarkup:
    rows: list = [[ib("Показать на карте", E.pin, cb=Menu(action="map"))]]
    links = []
    if salon.telegram:
        links.append(ib("Написать мастеру", E.plane, url=f"https://t.me/{salon.telegram}"))
    if salon.instagram:
        links.append(ib("Instagram", E.camera, url=f"https://instagram.com/{salon.instagram}"))
    if links:
        rows.append(links)
    rows.append([ib("Записаться", E.calendar, cb=Menu(action="book"), style="primary")])
    rows.append([home_btn()])
    return kb(*rows)


def about_kb(show_panel: bool) -> InlineKeyboardMarkup:
    rows: list = [[ib("Попробовать записаться", E.calendar, cb=Menu(action="book"), style="primary")]]
    if show_panel:
        rows.append([ib("Открыть панель мастера", E.briefcase, cb=Master(action="panel"))])
    rows.append([home_btn()])
    return kb(*rows)


def declined_kb(booking_id: int) -> InlineKeyboardMarkup:
    return kb(
        [ib("Выбрать другое время", E.calendar, cb=Rebook(id=booking_id), style="primary")],
        [home_btn()],
    )


def confirmed_kb() -> InlineKeyboardMarkup:
    return kb(
        [ib("Как нас найти", E.pin, cb=Menu(action="contacts")),
         ib("Мои записи", E.checkbox, cb=Menu(action="my"))],
    )


def reminder_kb(booking_id: int) -> InlineKeyboardMarkup:
    return kb(
        [ib("Приду", E.check, cb=Remind(action="yes", id=booking_id), style="success"),
         ib("Отменить", E.cross, cb=Remind(action="no", id=booking_id), style="danger")],
    )


# ── мастер ───────────────────────────────────────────────────────────────


def master_card_kb(booking_id: int) -> InlineKeyboardMarkup:
    return kb(
        [ib("Подтвердить", E.check, cb=Master(action="accept", id=booking_id), style="success"),
         ib("Отклонить", E.cross, cb=Master(action="decline", id=booking_id), style="danger")],
    )


def master_panel_kb(pending_count: int, demo: bool) -> InlineKeyboardMarkup:
    rows: list = [
        [ib("Сегодня", E.sun, cb=Master(action="today")),
         ib("Неделя", E.calendar, cb=Master(action="week"))],
        [ib(f"Ждут подтверждения · {pending_count}", E.pending, cb=Master(action="pending"))],
    ]
    if demo:
        rows.append([ib("Прислать тестовое напоминание", E.remind, cb=Master(action="remind"))])
    rows.append([ib("Обновить", E.refresh, cb=Master(action="panel")), home_btn()])
    return kb(*rows)


def master_back_kb() -> InlineKeyboardMarkup:
    return kb([ib("Панель мастера", E.back, cb=Master(action="panel")), home_btn()])


def master_pending_kb(bookings: list[Booking]) -> InlineKeyboardMarkup:
    rows: list = []
    for b in bookings:
        rows.append([
            ib(f"#{b.id} {fmt_date_short(b.day)} {hm(b.start_min)}", E.check,
               cb=Master(action="accept", id=b.id), style="success"),
            ib("Отклонить", E.cross, cb=Master(action="decline", id=b.id), style="danger"),
        ])
    rows.append([ib("Панель мастера", E.back, cb=Master(action="panel"))])
    return kb(*rows)
