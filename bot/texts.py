"""Тексты сообщений (HTML) с премиум-эмодзи."""

from __future__ import annotations

from datetime import date

from .db import Booking
from .emoji import E, by_name
from .i18n import _, tr_title
from .salon import Combo, Salon, Service
from .utils import (
    esc,
    fmt_date,
    fmt_duration,
    fmt_price,
    hm,
)

def status_line(b: Booking) -> str:
    if b.status == "confirmed" and b.client_answer == "coming":
        return f"{E.verified} " + _("Подтверждена · клиент придёт")
    if b.status == "cancelled" and b.cancelled_by == "client":
        return f"{E.trash} " + _("Отменена клиентом")
    if b.status == "cancelled" and b.cancelled_by == "master":
        return f"{E.trash} " + _("Отменена мастером")
    return {
        "pending": f"{E.pending} " + _("Ожидает подтверждения мастера"),
        "confirmed": f"{E.verified} " + _("Подтверждена"),
        "declined": f"{E.cross} " + _("Отклонена мастером"),
        "cancelled": f"{E.trash} " + _("Отменена"),
    }.get(b.status, b.status)


def hello(first_name: str) -> str:
    return f"{E.clap} <b>" + _("Здравствуйте, {name}!", name=esc(first_name)) + "</b>"


def welcome(salon: Salon, first_name: str, demo: bool) -> str:
    text = (
        hello(first_name) + "\n\n"
        + _("Это онлайн-запись в <b>{salon}</b> — {tagline}.", salon=esc(_(salon.name)), tagline=esc(_(salon.tagline)))
        + "\n" + _("Запишу вас к мастеру за минуту, без переписки в директе.") + "\n\n"
        + f"{E.calendar} " + _("Выберите услугу, день и свободное время") + "\n"
        + f"{E.check} " + _("Мастер подтвердит запись — я пришлю уведомление") + "\n"
        + f"{E.remind} " + _("Напомню о визите за 24 часа")
    )
    if demo:
        text += (
            f"\n\n{E.robot} <b>" + _("Это демо-бот, вы в режиме клиента.") + "</b> "
            + _("Запишитесь, а потом нажмите «Перейти в режим мастера» — увидите, как ваша заявка выглядит у мастера.")
        )
    return text


def role_choice(salon: Salon, first_name: str, demo: bool) -> str:
    if demo:
        intro = _("Это демо-бот онлайн-записи в <b>{salon}</b>. Его можно попробовать с двух сторон — "
                  "как клиент и как мастер. Кто вы?", salon=esc(_(salon.name)))
    else:
        intro = _("Выберите, в каком режиме открыть бота:")
    return (
        hello(first_name) + f"\n\n{intro}\n\n"
        + f"{E.person} <b>" + _("Я клиент") + "</b>\n"
        + _("Записаться на одну или несколько услуг, выбрать день и свободное время, "
            "посмотреть и отменить свои записи, узнать цены и адрес.") + "\n\n"
        + f"{E.briefcase} <b>" + _("Я мастер") + "</b>\n"
        + _("Получать заявки и подтверждать их одной кнопкой, смотреть расписание на сегодня и неделю, "
            "настраивать свой график и вести клиентов в кабинете мастера.") + "\n\n"
        + f"{E.refresh} " + _("Роль можно сменить в любой момент: кнопкой в меню или командой /role.") + "\n"
        + f"{E.gear} " + _("Язык и часовой пояс — в /settings.")
    )


def master_only() -> str:
    return f"{E.lock} " + _("Режим мастера доступен только мастеру. Вы пользуетесь ботом как клиент.")


def menu(salon: Salon) -> str:
    return f"{E.home} <b>{esc(_(salon.name))}</b>\n\n" + _("Чем могу помочь?")


def about() -> str:
    return (
        f"{E.bulb} <b>" + _("Что умеет этот бот") + "</b>\n\n"
        + _("Бот принимает онлайн-запись к мастеру в Telegram. Клиенты записываются сами, без переписки в директе.")
        + f"\n\n{E.refresh} <b>" + _("Две роли:") + "</b> "
        + _("клиент и мастер — у каждой своё меню и свои функции. Переключиться можно командой /role.")
        + f"\n\n{E.users} <b>" + _("Для кого:") + "</b> "
        + _("мастера маникюра, барберы, бровисты, массажисты, косметологи и все, кто сейчас записывает "
            "клиентов вручную.")
        + "\n\n<b>" + _("Возможности:") + "</b>\n"
        + f"{E.calendar} " + _("Клиент сам выбирает одну или несколько услуг, день и свободное время, "
                               "оставляет имя и телефон.") + "\n"
        + f"{E.megaphone} " + _("Мастеру сразу приходит готовая запись с кнопками «Подтвердить» и «Отклонить».") + "\n"
        + f"{E.chat_ok} " + _("Клиент получает уведомление о том, что запись подтверждена или отклонена.") + "\n"
        + f"{E.remind} " + _("За 24 часа до визита бот напоминает клиенту, и тот отвечает «Приду» или «Отменить».") + "\n"
        + f"{E.lock} " + _("Занятое время скрыто, поэтому двойных записей не бывает.") + "\n"
        + f"{E.checkbox} " + _("Клиент может посмотреть и отменить свои записи.") + "\n"
        + f"{E.pin} " + _("В разделах «Услуги и цены» и «Как нас найти» есть адрес, график и контакты.") + "\n"
        + f"{E.briefcase} " + _("У мастера есть панель с расписанием на сегодня и на неделю.") + "\n"
        + f"{E.gear} " + _("Мастер сам меняет график в боте: часы работы по дням, перерывы, выходные, отпуск, "
                           "закрытые часы — клиенты видят только то время, когда можно записаться.") + "\n"
        + f"{E.diamond} " + _("Мини-приложение прямо в Telegram: клиенту — запись в пару касаний, мастеру — "
                              "кабинет с лентой записей, заявками, клиентами, графиком и записью клиента, "
                              "который позвонил по телефону.") + "\n"
        + f"{E.chat_ok} " + _("Три языка — русский, украинский и английский — и любой часовой пояс.") + "\n\n"
        + "<b>" + _("Что это даёт мастеру:") + "</b> "
        + _("меньше времени на переписку, меньше неявок благодаря напоминаниям, а запись работает 24/7 "
            "— даже когда мастер занят клиентом или спит.") + f" {E.moon}"
    )


def services_info(salon: Salon) -> str:
    parts = [f"{E.wallet} <b>" + _("Услуги и цены") + "</b>"]
    for s in salon.services:
        line = (
            f"{by_name(s.icon)} <b>{esc(_(s.title))}</b>\n"
            f"{fmt_price(s.price)} · {fmt_duration(s.duration)}"
        )
        if s.description:
            line += f"\n<i>{esc(_(s.description))}</i>"
        parts.append(line)
    return "\n\n".join(parts)


def contacts(salon: Salon, schedule_lines: list[str]) -> str:
    lines = [
        f"{E.pin} <b>" + _("Как нас найти") + "</b>\n",
        f"<b>{esc(_(salon.name))}</b>",
        f"{E.home} {esc(_(salon.address))}",
    ]
    if salon.directions:
        lines.append(f"{E.forward} {esc(_(salon.directions))}")
    lines.append(f"\n{E.clock} <b>" + _("График работы") + "</b>")
    lines += [esc(x) for x in schedule_lines]
    lines.append(f"\n{E.phone} {esc(salon.phone)}")
    if salon.telegram:
        lines.append(f"{E.plane} @{esc(salon.telegram)}")
    if salon.instagram:
        lines.append(f'{E.camera} <a href="https://instagram.com/{esc(salon.instagram)}">Instagram</a>')
    return "\n".join(lines)


# ── запись ───────────────────────────────────────────────────────────────


def step_head(n: int, title: str) -> str:
    return "<b>" + _("Шаг {n} из 4 · {title}", n=n, title=title) + "</b>"


def step_service(combo: Combo | None = None) -> str:
    text = f"{E.brush} " + step_head(1, _("Услуги")) + "\n\n" + _("Отметьте одну или несколько услуг:")
    if combo:
        text += (
            f"\n\n{E.check} <b>" + _("Выбрано:") + "</b> "
            + esc(", ".join(_(s.title) for s in combo.services)) + "\n"
            + f"{E.wallet} {fmt_price(combo.price)} · {E.stopwatch} {fmt_duration(combo.duration)}\n\n"
            + _("Нажмите «Далее», чтобы выбрать день.")
        )
    return text


def too_long_visit() -> str:
    return _("Столько услуг не поместится в один визит — уберите что-нибудь")


def service_head(s: Service | Combo) -> str:
    return f"{by_name(s.icon)} <b>{esc(tr_title(s.title))}</b> · {fmt_price(s.price)} · {fmt_duration(s.duration)}"


def step_day(s: Service | Combo, has_days: bool) -> str:
    text = f"{E.calendar} " + step_head(2, _("День")) + f"\n\n{service_head(s)}\n\n"
    if has_days:
        text += _("Выберите удобный день. Показаны только дни, где есть свободное время:")
    else:
        text += f"{E.warning} " + _("В ближайшие дни нет свободного окна такой длины. "
                                    "Уберите одну из услуг или загляните позже.")
    return text


def step_time(s: Service | Combo, day: date, today: date, starts: list[int]) -> str:
    text = (
        f"{E.clock} " + step_head(3, _("Время")) + "\n\n"
        + f"{service_head(s)}\n"
        + f"{E.calendar} {fmt_date(day, today)}\n\n"
    )
    if starts:
        example = starts[len(starts) // 2]
        text += (
            _("Ниже — только свободное время") + f" {E.lock} <i>" + _("занятое скрыто") + "</i>.\n"
            + _("Нажмите на время начала визита. Визит займёт {duration}: например, {example}.",
                duration=fmt_duration(s.duration), example=f"{hm(example)}–{hm(example + s.duration)}")
        )
    else:
        text += f"{E.warning} " + _("На этот день всё уже занято. Выберите другой день.")
    return text


def step_contacts_known(name: str, phone: str) -> str:
    return (
        f"{E.person} " + step_head(4, _("Контакты")) + "\n\n"
        + _("Записать вас с этими данными?") + "\n\n"
        + f"{E.person_circle} {esc(name)}\n{E.phone} {esc(phone)}"
    )


def step_name() -> str:
    return f"{E.person} " + step_head(4, _("Контакты")) + f"\n\n{E.edit} " + _("Как вас зовут? Напишите имя сообщением.")


def bad_name() -> str:
    return f"{E.warning} " + _("Напишите, пожалуйста, имя текстом — от 2 до 40 символов.")


def step_phone(name: str) -> str:
    return (
        _("Приятно познакомиться, {name}!", name=esc(name)) + f" {E.smile}\n\n"
        + f"{E.phone} " + _("Теперь номер телефона — нажмите кнопку «Отправить мой номер» внизу "
                            "или напишите номер сообщением.")
    )


def bad_phone() -> str:
    return f"{E.warning} " + _("Не похоже на номер телефона. Пример:") + " <code>+7 900 123-45-67</code>"


def booking_details(s_title: str, price: int, duration: int, day: str, start_min: int,
                    today: date, name: str | None = None, phone: str | None = None) -> str:
    lines = [
        f"{E.brush} {esc(tr_title(s_title))}",
        f"{E.wallet} {fmt_price(price)} · {E.stopwatch} {fmt_duration(duration)}",
        f"{E.calendar} {fmt_date(day, today)}",
        f"{E.clock} {hm(start_min)}–{hm(start_min + duration)}",
    ]
    if name:
        lines.append(f"{E.person_circle} {esc(name)}")
    if phone:
        lines.append(f"{E.phone} {esc(phone)}")
    return "\n".join(lines)


def summary(details: str) -> str:
    return f"{E.note} <b>" + _("Проверьте запись") + f"</b>\n\n{details}\n\n" + _("Всё верно?")


def booking_sent(details: str) -> str:
    return (
        f"{E.clap} <b>" + _("Заявка отправлена!") + f"</b>\n\n{details}\n\n"
        + f"{E.pending} " + _("Мастер подтвердит запись в ближайшее время — я сразу пришлю уведомление.")
    )


def slot_taken() -> str:
    return f"{E.warning} <b>" + _("Ой, это время только что заняли.") + "</b>\n" + _("Выберите, пожалуйста, другое:")


def too_many(limit: int) -> str:
    return (
        f"{E.hand} " + _("У вас уже {n} активные записи — это максимум.", n=limit) + "\n"
        + _("Отмените одну из них в «Моих записях», чтобы записаться снова.")
    )


def booking_cancelled_by_user() -> str:
    return f"{E.cross} " + _("Запись не создана. Возвращайтесь, когда будет удобно!")


def session_expired() -> str:
    return f"{E.refresh} " + _("Эта запись уже неактуальна. Начните заново:")


# ── мои записи ───────────────────────────────────────────────────────────


def my_bookings(bookings: list[Booking], today: date) -> str:
    head = f"{E.checkbox} <b>" + _("Мои записи") + "</b>"
    if not bookings:
        return head + "\n\n" + _("У вас пока нет предстоящих записей. Запишитесь — это займёт минуту") + f" {E.smile}"
    parts = [head]
    for b in bookings:
        parts.append(
            f"<b>{fmt_date(b.day, today)}, {hm(b.start_min)}</b>\n"
            f"{E.brush} {esc(tr_title(b.service_title))} · {fmt_price(b.price)}\n"
            f"{status_line(b)}"
        )
    return "\n\n".join(parts)


def cancel_ask(b: Booking, today: date) -> str:
    return (
        f"{E.warning} <b>" + _("Отменить запись?") + "</b>\n\n"
        + booking_details(b.service_title, b.price, b.duration, b.day, b.start_min, today)
    )


def cancelled_ok() -> str:
    return f"{E.trash} " + _("Запись отменена. Время освободилось для других клиентов.")


# ── уведомления клиенту ──────────────────────────────────────────────────


def when_line(b: Booking, today: date) -> str:
    """'пн, 8 декабря, 12:00 · Маникюр'."""
    return f"{fmt_date(b.day, today)}, {hm(b.start_min)} · {esc(tr_title(b.service_title))}"


def client_confirmed(b: Booking, salon: Salon, today: date) -> str:
    return (
        f"{E.verified} <b>" + _("Запись подтверждена!") + "</b>\n\n"
        + booking_details(b.service_title, b.price, b.duration, b.day, b.start_min, today) + "\n"
        + f"{E.pin} {esc(_(salon.address))}\n\n"
        + f"{E.remind} " + _("Напомню о визите за 24 часа. До встречи!") + f" {E.heart}"
    )


def client_declined(b: Booking, today: date) -> str:
    return (
        f"{E.cross} <b>" + _("Мастер не сможет принять вас в это время") + "</b>\n\n"
        + when_line(b, today) + "\n\n"
        + _("Пожалуйста, выберите другое время — свободные окна ещё есть.")
    )


def client_cancelled_by_master(b: Booking, today: date) -> str:
    return (
        f"{E.cross} <b>" + _("Мастер отменил вашу запись") + "</b>\n\n"
        + when_line(b, today) + "\n\n"
        + _("Извините за неудобство! Выберите, пожалуйста, другое время.")
    )


def reminder(b: Booking, salon: Salon, today: date) -> str:
    return (
        f"{E.remind} <b>" + _("Напоминание о записи") + "</b>\n\n"
        + _("Ждём вас <b>{date} в {time}</b>", date=fmt_date(b.day, today), time=hm(b.start_min)) + "\n"
        + f"{E.brush} {esc(tr_title(b.service_title))}\n"
        + f"{E.pin} {esc(_(salon.address))}\n\n"
        + _("Пожалуйста, подтвердите визит:")
    )


def reminder_coming(b: Booking, today: date) -> str:
    return (
        f"{E.check_circle} <b>" + _("Отлично, ждём вас!") + "</b>\n\n"
        + _("{date} в {time}", date=fmt_date(b.day, today), time=hm(b.start_min))
        + f" · {esc(tr_title(b.service_title))}\n\n"
        + _("Если планы изменятся — отменить запись можно в «Моих записях».")
    )


# ── мастеру ──────────────────────────────────────────────────────────────


def client_link(b: Booking) -> str:
    name = esc(b.client_name)
    if b.username:
        return f"{name} (@{esc(b.username)})"
    if b.user_id > 0:
        return f'<a href="tg://user?id={b.user_id}">{name}</a>'
    return name


def demo_card_note() -> str:
    return (
        f"{E.robot} <i>" + _("Демо: так эту заявку видит мастер. Нажмите «Подтвердить» или «Отклонить» "
                             "и посмотрите, какое уведомление придёт клиенту.") + "</i>\n\n"
    )


def demo_notice_note() -> str:
    return f"{E.robot} <i>" + _("Демо: такое уведомление получит мастер.") + "</i>\n\n"


def master_card(b: Booking, today: date, demo_copy: bool = False) -> str:
    if b.status == "pending":
        head = f"{E.megaphone} <b>" + _("Новая запись #{id}", id=b.id) + "</b>"
    else:
        head = f"{E.note} <b>" + _("Запись #{id}", id=b.id) + "</b>"
    text = (
        f"{head}\n\n"
        f"{booking_details(b.service_title, b.price, b.duration, b.day, b.start_min, today)}\n"
        f"{E.person_circle} {client_link(b)}\n"
        f"{E.phone} {esc(b.phone)}\n\n"
        f"{status_line(b)}"
    )
    return (demo_card_note() + text) if demo_copy and b.status == "pending" else text


def master_client_cancelled(b: Booking, today: date) -> str:
    return (
        f"{E.trash} <b>" + _("Клиент отменил запись #{id}", id=b.id) + "</b>\n\n"
        + f"{fmt_date(b.day, today)}, {hm(b.start_min)}–{hm(b.end_min)} · {esc(tr_title(b.service_title))}\n"
        + f"{E.person_circle} {client_link(b)}\n\n"
        + _("Время снова доступно для записи.")
    )


def master_client_coming(b: Booking, today: date) -> str:
    return (
        f"{E.check_circle} <b>" + _("Клиент подтвердил визит") + "</b>\n\n"
        + when_line(b, today) + "\n"
        + f"{E.person_circle} {client_link(b)}"
    )
