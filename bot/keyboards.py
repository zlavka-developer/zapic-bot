"""Клавиатуры и callback-данные. На кнопках — премиум-иконки (icon_custom_emoji_id)."""

from __future__ import annotations

from datetime import date
from urllib.parse import quote

from aiogram.filters.callback_data import CallbackData
from aiogram.types import (
    ForceReply,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

from .config import Settings
from .db import Booking
from .emoji import PE, E, by_name, runtime
from .salon import Salon
from .i18n import LANG_NAMES, LANGS, _, get_lang, plural
from .utils import cap, day_button_label, fmt_date_short, fmt_price, hm, wd_short

# ── callback-данные ──────────────────────────────────────────────────────


class Role(CallbackData, prefix="role"):
    role: str  # client | master


class Menu(CallbackData, prefix="m"):
    # home | book | my | services | contacts | map | about | reviews
    # | mine — свой кабинет мастера | demo — салон из bot/salon.py
    action: str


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


class Cabinet(CallbackData, prefix="cab"):
    """Перейти в другой свой кабинет."""
    id: int


class Master(CallbackData, prefix="ms"):
    # panel | today | week | pending | accept | free (без предоплаты) | decline | reviews | link | remind | after
    action: str
    id: int = 0


class Sch(CallbackData, prefix="sc"):
    """Редактор графика мастера."""

    # menu | week | wd | hours | start | end | off | brk | brke | brks | brkdel | brkall
    # | dates | day | hour | close | open | reset
    action: str
    wd: int = -1     # день недели
    day: str = ""    # дата YYYY-MM-DD
    m: int = -1      # минуты: начало/конец рабочего дня, начало часа или конец перерыва
    s: int = -1      # выбранное начало (на шаге выбора конца)


class Remind(CallbackData, prefix="r"):
    action: str  # yes | no
    id: int


class Where(CallbackData, prefix="wh"):
    """«Как нас найти» под сообщением о записи: адрес именно этого мастера."""

    id: int


class Hot(CallbackData, prefix="hot"):
    """«Освободилось время»: лист ожидания."""

    action: str  # take | leave
    id: int
    m: int = -1  # выбранное время, минуты


class Fill(CallbackData, prefix="fl"):
    """«Есть свободное время»: мастер позвал на этот день, клиент выбрал время."""

    id: int      # прошлый визит: из него услуги, имя и телефон
    day: str
    m: int


class Rate(CallbackData, prefix="rv"):
    """Отзыв после визита."""

    action: str  # rate | skip
    id: int
    n: int = 0   # оценка 1–5


class Pay(CallbackData, prefix="pay"):
    """Предоплата: клиент отметил, что перевёл деньги мастеру."""

    id: int


class Again(CallbackData, prefix="ag"):
    """«Пора снова к мастеру»."""

    action: str  # off — больше не напоминать
    id: int = 0


class Adm(CallbackData, prefix="adm"):
    """Владелец бота: продлить подписку мастеру, вернуть данные из копии."""

    action: str  # extend / restore
    id: int = 0


class Sup(CallbackData, prefix="sup"):
    """Поддержка: ответить на вопрос."""

    id: int


class Forget(CallbackData, prefix="fgt"):
    """Владелец бота: стереть данные человека по его просьбе."""

    id: int


class Cfg(CallbackData, prefix="cfg"):
    """Настройки: язык и часовой пояс."""

    action: str  # menu | lang | tz | tzset
    value: str = ""


# ── конструкторы кнопок ─────────────────────────────────────────────────


def ib(
    text: str,
    icon: PE | None = None,
    *,
    cb: CallbackData | str | None = None,
    url: str | None = None,
    web_app: str | None = None,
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
    if web_app:
        kwargs["web_app"] = WebAppInfo(url=web_app)
    elif url:
        kwargs["url"] = url
    else:
        kwargs["callback_data"] = cb.pack() if isinstance(cb, CallbackData) else cb
    return InlineKeyboardButton(text=text, **kwargs)


def kb(*rows: list[InlineKeyboardButton] | InlineKeyboardButton) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[r if isinstance(r, list) else [r] for r in rows])


def chunk(items: list, size: int) -> list[list]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def home_btn() -> InlineKeyboardButton:
    return ib(_("Главное меню"), E.home, cb=Menu(action="home"))


# ── выбор роли ───────────────────────────────────────────────────────────


def role_kb(settings: Settings, current: str | None = None) -> InlineKeyboardMarkup:
    mark = {current: " · " + _("сейчас")} if current else {}
    return kb(
        [ib(_("Я клиент") + mark.get("client", ""), E.person, cb=Role(role="client"), style="primary")],
        [ib(_("Я мастер") + mark.get("master", ""), E.briefcase, cb=Role(role="master"), style="success")],
        *_own_cabinet_rows(settings),
        [settings_btn()],
    )


def lobby_kb(settings: Settings) -> InlineKeyboardMarkup:
    """Не открыт ни один мастер: можно создать свой кабинет, войти в него по ключу или сменить язык."""
    enter = [] if settings.own_salon_id else enter_kb(settings)
    return kb(*signup_rows(settings), *(enter.inline_keyboard if enter else []), [settings_btn()])


def signup_rows(settings: Settings) -> list[list[InlineKeyboardButton]]:
    url = None if settings.own_salon_id else settings.signup_link()
    return [[ib(_("Создать свой кабинет"), E.diamond, web_app=url, style="success")]] if url else []


def not_master_kb(settings: Settings, user_id: int) -> InlineKeyboardMarkup:
    """Клиент попросил режим мастера: меню клиента, а в боте для мастеров — ещё и «Создать свой кабинет»."""
    menu = client_menu(settings, user_id)
    if settings.root.lobby:
        menu.inline_keyboard = signup_rows(settings) + menu.inline_keyboard
    return menu


def _own_cabinet_rows(settings: Settings) -> list[list[InlineKeyboardButton]]:
    """«Мой кабинет», если человек сейчас смотрит на чужой салон или демо; в демо без аккаунта — «Создать»."""
    if settings.own_salon_id:
        if settings.salon_id == settings.own_salon_id:
            return []
        return [[ib(_("Мой кабинет"), E.briefcase, cb=Menu(action="mine"), style="success")]]
    return [] if settings.salon_id else signup_rows(settings)


def my_cabinet_kb(settings: Settings) -> InlineKeyboardMarkup:
    """Под сообщениями о подписке: сразу в свой кабинет."""
    return kb([ib(_("Мой кабинет"), E.briefcase, cb=Menu(action="mine"), style="primary")])


def extend_kb(settings: Settings) -> InlineKeyboardMarkup:
    """Под итогом перед концом подписки: сразу на «Продлить»."""
    url = settings.subscription_link()
    return kb([ib(_("Продлить"), E.check, web_app=url, style="success")]) if url else my_cabinet_kb(settings)


def restore_kb() -> InlineKeyboardMarkup:
    return kb([ib(_("Вернуть эти данные"), E.check, cb=Adm(action="restore"), style="danger")])


def enter_kb(settings: Settings) -> InlineKeyboardMarkup | None:
    """Приложение сразу на вводе ключа от кабинета."""
    url = settings.enter_link()
    return kb([ib(_("Войти по ключу"), E.lock, web_app=url)]) if url else None


def chat_kb(settings: Settings, role: str, chat_id: int) -> InlineKeyboardMarkup | None:
    """Под новым сообщением: приложение сразу на этой переписке."""
    url = settings.chat_link(role, chat_id)
    return kb([ib(_("Ответить"), E.chat_ok, web_app=url, style="primary")]) if url else None


def support_card_kb(ticket_id: int, answered: bool = False) -> InlineKeyboardMarkup:
    """Под вопросом в группе поддержки."""
    if answered:
        return kb([ib(_("Отвечено · написать ещё"), E.check, cb=Sup(id=ticket_id))])
    return kb([ib(_("Ответить"), E.edit, cb=Sup(id=ticket_id), style="primary")])


def support_force_reply() -> ForceReply:
    return ForceReply(selective=True, input_field_placeholder=_("Ваш ответ"))


def support_kb(settings: Settings) -> InlineKeyboardMarkup | None:
    url = settings.root.support_link()
    return kb([ib(_("Открыть переписку"), E.chat_ok, web_app=url)]) if url else None


def terms_kb(settings: Settings) -> InlineKeyboardMarkup | None:
    url = settings.root.terms_link()
    return kb([ib(_("Прочитать"), E.book, web_app=f"{url}?lang={get_lang()}")]) if url else None


def forget_kb(user_id: int) -> InlineKeyboardMarkup:
    return kb([ib(_("Удалить навсегда"), E.trash, cb=Forget(id=user_id), style="danger")])


def admin_account_kb(salon_id: int) -> InlineKeyboardMarkup:
    return kb([ib(_("Продлить на 30 дней"), E.check, cb=Adm(action="extend", id=salon_id), style="success")])


def admin_accounts_kb(accounts: list[tuple[int, str]]) -> InlineKeyboardMarkup:
    return kb(*[[ib(_("+30 дней · {name}", name=f"№{i} {name}"), E.check, cb=Adm(action="extend", id=i))]
                for i, name in accounts], [home_btn()])


def to_master_btn() -> InlineKeyboardButton:
    return ib(_("Перейти в режим мастера"), E.briefcase, cb=Role(role="master"))


def to_client_btn() -> InlineKeyboardButton:
    return ib(_("Режим клиента"), E.person, cb=Role(role="client"))


# ── экраны клиента ───────────────────────────────────────────────────────


def book_btn(settings: Settings, text: str = "", booking_id: int = 0) -> InlineKeyboardButton:
    """Запись идёт в мини-приложении, кнопка сразу его открывает. Без адреса приложения записываем в чате."""
    text = text or _("Записаться")
    if link := settings.booking_link(booking_id):
        return ib(text, E.calendar, web_app=link, style="success")
    return ib(text, E.calendar, cb=Rebook(id=booking_id) if booking_id else Menu(action="book"), style="primary")


def app_kb(settings: Settings, user_id: int, is_open: bool = True) -> InlineKeyboardMarkup:
    """Одна зелёная кнопка: запись, свои записи, цены и адрес — всё в мини-приложении."""
    rows: list = [[book_btn(settings) if is_open else ib(_("Открыть приложение"), E.diamond, web_app=settings.booking_link())]]
    if settings.demo_mode:
        rows.append([ib(_("Что умеет бот"), E.bulb, cb=Menu(action="about"))])
    if settings.can_open_panel(user_id):
        rows.append([to_master_btn()])
    return kb(*rows, *_own_cabinet_rows(settings))


def client_menu(settings: Settings, user_id: int, is_open: bool = True) -> InlineKeyboardMarkup:
    """Меню клиента."""
    if settings.webapp_url:
        return app_kb(settings, user_id, is_open)
    rows: list = [
        [ib(_("Записаться"), E.calendar, cb=Menu(action="book"), style="primary")],
        [ib(_("Мои записи"), E.checkbox, cb=Menu(action="my")),
         ib(_("Услуги и цены"), E.wallet, cb=Menu(action="services"))],
        [ib(_("Как нас найти"), E.pin, cb=Menu(action="contacts")),
         ib(_("Отзывы"), E.star_filled, cb=Menu(action="reviews"))],
    ]
    if settings.demo_mode:
        rows.append([ib(_("Что умеет бот"), E.bulb, cb=Menu(action="about"))])
    if settings.can_open_panel(user_id):
        rows.append([to_master_btn()])
    rows += _own_cabinet_rows(settings)
    rows.append([settings_btn()])
    return kb(*rows)


def services_kb(salon: Salon, selected: list[str] | tuple[str, ...] = ()) -> InlineKeyboardMarkup:
    """Список услуг-переключателей: выбранные — зелёные с галочкой."""
    rows = []
    for s in salon.services:
        on = s.id in selected
        rows.append([ib(f"{_(s.title)} — {fmt_price(s.price, s.currency)}", E.check if on else by_name(s.icon),
                        cb=Svc(id=s.id), style="success" if on else None)])
    combo = salon.combo(selected)
    if combo:
        rows.append([ib(_("Далее") + f" · {fmt_price(combo.price, combo.currency)}", E.forward, cb=Flow(action="days"), style="primary")])
    rows.append([ib(_("Назад"), E.back, cb=Menu(action="home"))])
    return kb(*rows)


def days_kb(days: list[date], today: date) -> InlineKeyboardMarkup:
    buttons = [ib(day_button_label(d, today), cb=Day(day=d.isoformat())) for d in days]
    rows = chunk(buttons, 3)
    rows.append([ib(_("К услугам"), E.back, cb=Flow(action="services"))])
    return kb(*rows)


def times_kb(starts: list[int]) -> InlineKeyboardMarkup:
    buttons = [ib(hm(t), cb=Slot(minute=t)) for t in starts]
    rows = chunk(buttons, 4)
    rows.append([ib(_("Другой день"), E.back, cb=Flow(action="days"))])
    return kb(*rows)


def known_contacts_kb() -> InlineKeyboardMarkup:
    return kb(
        [ib(_("Да, всё верно"), E.check, cb=Flow(action="me"), style="success")],
        [ib(_("Указать другие данные"), E.edit, cb=Flow(action="other"))],
        [ib(_("Другое время"), E.back, cb=Flow(action="times"))],
    )


def ask_name_kb() -> InlineKeyboardMarkup:
    return kb([ib(_("Другое время"), E.back, cb=Flow(action="times"))])


def phone_request_kb() -> ReplyKeyboardMarkup:
    button = KeyboardButton(text=_("Отправить мой номер"), request_contact=True)
    if runtime.buttons:
        button.icon_custom_emoji_id = E.phone.id
    else:
        button.text = f"{E.phone.fb} {button.text}"
    return ReplyKeyboardMarkup(
        keyboard=[[button], [KeyboardButton(text=_("Отменить запись"))]],
        resize_keyboard=True,
        one_time_keyboard=True,
        input_field_placeholder="+7 900 123-45-67",
    )


def summary_kb() -> InlineKeyboardMarkup:
    return kb(
        [ib(_("Подтвердить запись"), E.check, cb=Flow(action="confirm"), style="success")],
        [ib(_("Изменить время"), E.clock, cb=Flow(action="times")),
         ib(_("Изменить данные"), E.edit, cb=Flow(action="other"))],
        [ib(_("Отменить"), E.cross, cb=Flow(action="cancel"), style="danger")],
    )


def paid_btn(b: Booking, when: str = "") -> list[list[InlineKeyboardButton]]:
    """«Перевод сделан» — пока мастер ждёт предоплату."""
    if b.prepay_state != "asked" or b.status != "pending":
        return []
    return [[ib(_("Перевод сделан") + (f" · {when}" if when else ""), E.check, cb=Pay(id=b.id), style="success")]]


def sent_kb(b: Booking) -> InlineKeyboardMarkup:
    """Под «Заявка отправлена»."""
    return kb(*paid_btn(b), *after_booking_kb().inline_keyboard)


def after_booking_kb() -> InlineKeyboardMarkup:
    return kb(
        [ib(_("Мои записи"), E.checkbox, cb=Menu(action="my")), home_btn()],
    )


def my_bookings_kb(settings: Settings, bookings: list[Booking]) -> InlineKeyboardMarkup:
    rows: list = []
    for b in bookings:
        when = f"{fmt_date_short(b.day)}, {hm(b.start_min)}"
        rows += paid_btn(b, when)
        rows.append([ib(_("Отменить {when}", when=when), E.trash, cb=My(action="ask", id=b.id))])
    rows.append([book_btn(settings, _("Записаться ещё")), home_btn()])
    return kb(*rows)


def cancel_confirm_kb(booking_id: int) -> InlineKeyboardMarkup:
    return kb(
        [ib(_("Да, отменить"), E.trash, cb=My(action="yes", id=booking_id), style="danger")],
        [ib(_("Нет, оставить"), E.back, cb=My(action="keep", id=booking_id))],
    )


def empty_my_kb(settings: Settings) -> InlineKeyboardMarkup:
    return kb([book_btn(settings)], [home_btn()])


def services_info_kb(settings: Settings) -> InlineKeyboardMarkup:
    return kb([book_btn(settings)], [home_btn()])


def contacts_kb(settings: Settings, salon: Salon) -> InlineKeyboardMarkup:
    rows: list = []
    if salon.latitude is not None:
        rows.append([ib(_("Показать на карте"), E.pin, cb=Menu(action="map"))])
    elif salon.address:   # координат у аккаунтов нет — ищем по адресу
        rows.append([ib(_("Показать на карте"), E.pin,
                        url="https://www.google.com/maps/search/?api=1&query=" + quote(salon.address))])
    links = []
    if salon.telegram:
        links.append(ib(_("Написать мастеру"), E.plane, url=f"https://t.me/{salon.telegram}"))
    if salon.instagram:
        links.append(ib("Instagram", E.camera, url=f"https://instagram.com/{salon.instagram}"))
    if links:
        rows.append(links)
    rows.append([book_btn(settings)])
    rows.append([home_btn()])
    return kb(*rows)


def about_kb(settings: Settings, show_panel: bool) -> InlineKeyboardMarkup:
    rows: list = [[book_btn(settings, _("Попробовать записаться"))]]
    if show_panel:
        rows.append([ib(_("Попробовать как мастер"), E.briefcase, cb=Role(role="master"))])
    rows.append([home_btn()])
    return kb(*rows)


def declined_kb(settings: Settings, booking_id: int) -> InlineKeyboardMarkup:
    return kb(
        [book_btn(settings, _("Выбрать другое время"), booking_id)],
        [home_btn()],
    )


def unpaid_kb(settings: Settings, booking_id: int) -> InlineKeyboardMarkup:
    """Запись отменилась без предоплаты."""
    return kb([book_btn(settings, _("Записаться снова"), booking_id)], [home_btn()])


def confirmed_kb(booking_id: int) -> InlineKeyboardMarkup:
    return kb(
        [ib(_("Как нас найти"), E.pin, cb=Where(id=booking_id)),
         ib(_("Мои записи"), E.checkbox, cb=Menu(action="my"))],
    )


def reminder_kb(booking_id: int) -> InlineKeyboardMarkup:
    return kb(
        [ib(_("Приду"), E.check, cb=Remind(action="yes", id=booking_id), style="success"),
         ib(_("Отменить"), E.cross, cb=Remind(action="no", id=booking_id), style="danger")],
    )


def reminder_soon_kb(booking_id: int) -> InlineKeyboardMarkup:
    return kb(
        [ib(_("Как нас найти"), E.pin, cb=Where(id=booking_id)),
         ib(_("Отменить"), E.cross, cb=Remind(action="no", id=booking_id), style="danger")],
    )


def hot_kb(wait_id: int, starts: list[int]) -> InlineKeyboardMarkup:
    rows: list = chunk([ib(hm(m), cb=Hot(action="take", id=wait_id, m=m), style="success") for m in starts], 3)
    rows.append([ib(_("Больше не ждать"), E.cross, cb=Hot(action="leave", id=wait_id))])
    return kb(*rows)


def fill_kb(settings: Settings, booking_id: int, d: date, starts: list[int]) -> InlineKeyboardMarkup:
    rows: list = chunk([ib(hm(m), cb=Fill(id=booking_id, day=d.isoformat(), m=m), style="success") for m in starts], 3)
    link = settings.booking_link(booking_id)   # время этого дня зелёное, другой день — обычная кнопка
    rows.append([ib(_("Другой день"), E.calendar, web_app=link) if link else ib(_("Другой день"), E.calendar, cb=Rebook(id=booking_id)),
                 ib(_("Не напоминать"), E.cross, cb=Again(action="off", id=booking_id))])
    return kb(*rows)


def review_kb(booking_id: int) -> InlineKeyboardMarkup:
    return kb([ib(str(n), E.star_filled, cb=Rate(action="rate", id=booking_id, n=n),
                  style="success" if n == 5 else None) for n in range(1, 6)])


def review_skip_kb(booking_id: int) -> InlineKeyboardMarkup:
    return kb([ib(_("Пропустить"), E.forward, cb=Rate(action="skip", id=booking_id))])


def again_kb(settings: Settings, booking_id: int) -> InlineKeyboardMarkup:
    """После отзыва: записаться на те же услуги или в меню."""
    return kb(
        [book_btn(settings, _("Записаться снова"), booking_id)],
        [home_btn()],
    )


def return_kb(settings: Settings, booking_id: int) -> InlineKeyboardMarkup:
    return kb(
        [book_btn(settings, _("Записаться снова"), booking_id)],
        [ib(_("Не напоминать"), E.cross, cb=Again(action="off", id=booking_id))],
    )


def reviews_kb(settings: Settings) -> InlineKeyboardMarkup:
    return kb([book_btn(settings)], [home_btn()])


# ── мастер ───────────────────────────────────────────────────────────────


def master_card_kb(b: Booking) -> InlineKeyboardMarkup:
    booking_id = b.id
    if b.prepay_state in ("asked", "sent"):
        return kb(
            [ib(_("Деньги пришли, подтвердить"), E.check, cb=Master(action="accept", id=booking_id), style="success")],
            [ib(_("Без предоплаты"), E.forward, cb=Master(action="free", id=booking_id)),
             ib(_("Отклонить"), E.cross, cb=Master(action="decline", id=booking_id), style="danger")],
        )
    return kb(
        [ib(_("Подтвердить"), E.check, cb=Master(action="accept", id=booking_id), style="success"),
         ib(_("Отклонить"), E.cross, cb=Master(action="decline", id=booking_id), style="danger")],
    )


def master_panel_kb(settings: Settings, pending_count: int, others: list[tuple[int, str, int]] = ()) -> InlineKeyboardMarkup:
    """others — остальные кабинеты этого мастера: номер, название и сколько заявок там ждёт."""
    webapp_url = settings.webapp_link("master")
    rows: list = [[ib(_("Открыть кабинет мастера"), E.diamond, web_app=webapp_url, style="primary")]] if webapp_url else []
    rows += [
        [ib(_("Сегодня"), E.sun, cb=Master(action="today")),
         ib(_("Неделя"), E.calendar, cb=Master(action="week"))],
        [ib(_("Ждут подтверждения") + f" · {pending_count}", E.pending, cb=Master(action="pending"))],
        [ib(_("Мой график"), E.calendar, cb=Sch(action="menu")),
         ib(_("Отзывы"), E.star_filled, cb=Master(action="reviews"))],
        [ib(_("Язык и пояс"), E.gear, cb=Cfg(action="menu"))],
    ]
    if settings.salon_id:
        rows.append([ib(_("Моя ссылка для клиентов"), E.plane, cb=Master(action="link"))])
    if settings.demo_mode:
        rows.append([ib(_("Тест: напоминания"), E.remind, cb=Master(action="remind")),
                     ib(_("Тест: после визита"), E.star_filled, cb=Master(action="after"))])
    rows += [[ib(name + (f" · {n}" if n else ""), E.briefcase, cb=Cabinet(id=i))] for i, name, n in others]
    rows.append([ib(_("Обновить"), E.refresh, cb=Master(action="panel")), to_client_btn()])
    rows += _own_cabinet_rows(settings)
    return kb(*rows)


def master_home_kb() -> InlineKeyboardMarkup:
    return kb([ib(_("Панель мастера"), E.briefcase, cb=Master(action="panel"), style="primary")], [to_client_btn()])


def master_reviews_kb() -> InlineKeyboardMarkup:
    return kb([ib(_("Панель мастера"), E.back, cb=Master(action="panel"))])


def master_back_kb() -> InlineKeyboardMarkup:
    return kb([ib(_("Панель мастера"), E.back, cb=Master(action="panel"))])


def master_pending_kb(bookings: list[Booking]) -> InlineKeyboardMarkup:
    rows: list = []
    for b in bookings:
        rows.append([
            ib(f"#{b.id} " + (_("деньги пришли") if b.prepay_state in ("asked", "sent")
                              else f"{fmt_date_short(b.day)} {hm(b.start_min)}"), E.check,
               cb=Master(action="accept", id=b.id), style="success"),
            ib(_("Отклонить"), E.cross, cb=Master(action="decline", id=b.id), style="danger"),
        ])
    rows.append([ib(_("Панель мастера"), E.back, cb=Master(action="panel"))])
    return kb(*rows)


# ── график мастера ───────────────────────────────────────────────────────


def schedule_menu_kb(sandbox: bool) -> InlineKeyboardMarkup:
    rows: list = [
        [ib(_("Часы по дням недели"), E.clock, cb=Sch(action="week"))],
        [ib(_("Закрыть день или часы"), E.lock, cb=Sch(action="dates"))],
    ]
    if sandbox:
        rows.append([ib(_("Вернуть исходный график"), E.refresh, cb=Sch(action="reset"))])
    rows.append([ib(_("Панель мастера"), E.back, cb=Master(action="panel"))])
    return kb(*rows)


def schedule_week_kb(weekly: dict[int, tuple[int, int] | None],
                     breaks: dict[int, list[tuple[int, int]]]) -> InlineKeyboardMarkup:
    rows: list = []
    for wd in range(7):
        hours = weekly.get(wd)
        label = cap(wd_short(wd)) + " · " + (f"{hm(hours[0])}–{hm(hours[1])}" if hours else _("выходной"))
        day_breaks = breaks.get(wd) if hours else None
        if day_breaks:
            label += (f" · ☕ {hm(day_breaks[0][0])}–{hm(day_breaks[0][1])}" if len(day_breaks) == 1
                      else " · ☕ " + plural(len(day_breaks), "перерыв", "перерыва", "перерывов"))
        rows.append([ib(label, E.calendar if hours else E.moon, cb=Sch(action="wd", wd=wd))])
    rows.append([ib(_("Мой график"), E.back, cb=Sch(action="menu"))])
    return kb(*rows)


def schedule_weekday_kb(wd: int, hours: tuple[int, int] | None, breaks: list[tuple[int, int]],
                        offer_all: tuple[int, int] | None = None) -> InlineKeyboardMarkup:
    rows: list = []
    if offer_all:
        s, e = offer_all
        rows.append([ib(f"☕ {hm(s)}–{hm(e)} — " + _("во все рабочие дни"), cb=Sch(action="brkall", wd=wd, s=s, m=e),
                        style="primary")])
    if hours:
        rows.append([ib(_("Изменить часы работы"), E.clock, cb=Sch(action="hours", wd=wd))])
        rows.append([ib("☕ " + _("Добавить перерыв"), cb=Sch(action="brk", wd=wd), style="success")])
        rows += [[ib(_("Убрать перерыв {range}", range=f"{hm(s)}–{hm(e)}"), E.cross, cb=Sch(action="brkdel", wd=wd, s=s, m=e))]
                 for s, e in breaks]
        rows.append([ib(_("Сделать выходным"), E.moon, cb=Sch(action="off", wd=wd), style="danger")])
    else:
        rows.append([ib(_("Сделать рабочим днём"), E.check, cb=Sch(action="hours", wd=wd), style="success")])
    rows.append([ib(_("К дням недели"), E.back, cb=Sch(action="week"))])
    return kb(*rows)


def schedule_start_kb(wd: int) -> InlineKeyboardMarkup:
    starts = [ib(hm(h * 60), cb=Sch(action="start", wd=wd, m=h * 60)) for h in range(6, 17)]
    rows: list = chunk(starts, 4)
    rows.append([ib(_("Назад"), E.back, cb=Sch(action="wd", wd=wd))])
    return kb(*rows)


def schedule_end_kb(wd: int, start: int) -> InlineKeyboardMarkup:
    ends = [ib(hm(h * 60), cb=Sch(action="end", wd=wd, s=start, m=h * 60))
            for h in range(start // 60 + 2, 24)]
    rows: list = chunk(ends, 4)
    rows.append([ib(_("Другое начало"), E.back, cb=Sch(action="hours", wd=wd))])
    return kb(*rows)


def schedule_break_start_kb(wd: int, starts: list[int]) -> InlineKeyboardMarkup:
    rows: list = chunk([ib(hm(m), cb=Sch(action="brke", wd=wd, s=m)) for m in starts], 4)
    rows.append([ib(_("Назад"), E.back, cb=Sch(action="wd", wd=wd))])
    return kb(*rows)


def schedule_break_end_kb(wd: int, start: int, ends: list[int]) -> InlineKeyboardMarkup:
    rows: list = chunk([ib(hm(m), cb=Sch(action="brks", wd=wd, s=start, m=m)) for m in ends], 4)
    rows.append([ib(_("Другое начало"), E.back, cb=Sch(action="brk", wd=wd))])
    return kb(*rows)


def schedule_dates_kb(days: list[tuple[date, str]], today: date) -> InlineKeyboardMarkup:
    """days: (дата, состояние) — 'open' | 'closed' | 'partly' | 'weekend'."""
    icons = {"closed": E.lock, "partly": E.pushpin, "weekend": E.moon}
    buttons = [
        ib(day_button_label(d, today), icons.get(kind), cb=Sch(action="day", day=d.isoformat()),
           style="danger" if kind == "closed" else None)
        for d, kind in days
    ]
    rows: list = chunk(buttons, 2)
    rows.append([ib(_("Мой график"), E.back, cb=Sch(action="menu"))])
    return kb(*rows)


def schedule_day_kb(day: str, chunks: list[int], blocked: set[int], booked: set[int],
                    closed: bool, weekend: bool, on_break: set[int] = frozenset()) -> InlineKeyboardMarkup:
    rows: list = []
    if closed:
        rows.append([ib(_("Открыть день для записи"), E.check, cb=Sch(action="open", day=day), style="success")])
    elif not weekend:
        hours = []
        for start in chunks:
            if start in on_break:
                hours.append(ib(f"☕ {hm(start)}", cb=Sch(action="hour", day=day, m=start)))
            elif start in blocked:
                hours.append(ib(hm(start), E.lock, cb=Sch(action="hour", day=day, m=start), style="danger"))
            else:
                hours.append(ib(hm(start), E.person if start in booked else None,
                                cb=Sch(action="hour", day=day, m=start)))
        rows += chunk(hours, 4)
        rows.append([ib(_("Закрыть весь день"), E.lock, cb=Sch(action="close", day=day), style="danger")])
    rows.append([ib(_("К выбору дня"), E.back, cb=Sch(action="dates"))])
    return kb(*rows)


# ── настройки ────────────────────────────────────────────────────────────


# подпись на трёх языках — чтобы найти кнопку, даже если язык выбран случайно
SETTINGS_LABEL = "Язык · Мова · Language"


def settings_btn() -> InlineKeyboardButton:
    return ib(SETTINGS_LABEL, E.gear, cb=Cfg(action="menu"))


def settings_kb(lang: str, tz_text: str | None, back: InlineKeyboardButton) -> InlineKeyboardMarkup:
    rows: list = [[
        ib(("✓ " if code == lang else "") + LANG_NAMES[code], cb=Cfg(action="lang", value=code),
           style="success" if code == lang else None)
        for code in LANGS
    ]]
    if tz_text:
        rows.append([ib(_("Часовой пояс: {tz}", tz=tz_text), E.clock, cb=Cfg(action="tz"))])
    rows.append([back])
    return kb(*rows)


def timezones_kb(options: list[tuple[str, str]], current: str) -> InlineKeyboardMarkup:
    buttons = [
        ib(("✓ " if tz_id == current else "") + label, cb=Cfg(action="tzset", value=tz_id),
           style="success" if tz_id == current else None)
        for tz_id, label in options
    ]
    rows: list = chunk(buttons, 2)
    rows.append([ib(_("Назад"), E.back, cb=Cfg(action="menu"))])
    return kb(*rows)
