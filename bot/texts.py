"""Тексты сообщений (HTML) с премиум-эмодзи."""

from __future__ import annotations

from datetime import date

from .db import Booking
from .emoji import E, by_name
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
        return f"{E.verified} Подтверждена · клиент придёт"
    if b.status == "cancelled" and b.cancelled_by == "client":
        return f"{E.trash} Отменена клиентом"
    if b.status == "cancelled" and b.cancelled_by == "master":
        return f"{E.trash} Отменена мастером"
    return {
        "pending": f"{E.pending} Ожидает подтверждения мастера",
        "confirmed": f"{E.verified} Подтверждена",
        "declined": f"{E.cross} Отклонена мастером",
        "cancelled": f"{E.trash} Отменена",
    }.get(b.status, b.status)


def welcome(salon: Salon, first_name: str, demo: bool) -> str:
    text = (
        f"{E.clap} <b>Здравствуйте, {esc(first_name)}!</b>\n\n"
        f"Это онлайн-запись в <b>{esc(salon.name)}</b> — {esc(salon.tagline)}.\n"
        f"Запишу вас к мастеру за минуту, без переписки в директе.\n\n"
        f"{E.calendar} Выберите услугу, день и свободное время\n"
        f"{E.check} Мастер подтвердит запись — я пришлю уведомление\n"
        f"{E.remind} Напомню о визите за 24 часа"
    )
    if demo:
        text += (
            f"\n\n{E.robot} <b>Это демо-бот, вы в режиме клиента.</b> Запишитесь, а потом нажмите "
            f"«Перейти в режим мастера» — увидите, как ваша заявка выглядит у мастера."
        )
    return text


def role_choice(salon: Salon, first_name: str, demo: bool) -> str:
    if demo:
        intro = (
            f"Это демо-бот онлайн-записи в <b>{esc(salon.name)}</b>. Его можно попробовать с двух сторон — "
            f"как клиент и как мастер. Кто вы?"
        )
    else:
        intro = "Выберите, в каком режиме открыть бота:"
    return (
        f"{E.clap} <b>Здравствуйте, {esc(first_name)}!</b>\n\n{intro}\n\n"
        f"{E.person} <b>Я клиент</b>\n"
        f"Записаться на одну или несколько услуг, выбрать день и свободное время, "
        f"посмотреть и отменить свои записи, узнать цены и адрес.\n\n"
        f"{E.briefcase} <b>Я мастер</b>\n"
        f"Получать заявки и подтверждать их одной кнопкой, смотреть расписание на сегодня и неделю, "
        f"настраивать свой график и вести клиентов в кабинете мастера.\n\n"
        f"{E.refresh} Роль можно сменить в любой момент: кнопкой в меню или командой /role."
    )


def master_only() -> str:
    return f"{E.lock} Режим мастера доступен только мастеру. Вы пользуетесь ботом как клиент."


def menu(salon: Salon) -> str:
    return f"{E.home} <b>{esc(salon.name)}</b>\n\nЧем могу помочь?"


def about() -> str:
    return (
        f"{E.bulb} <b>Что умеет этот бот</b>\n\n"
        f"Бот принимает онлайн-запись к мастеру в Telegram. Клиенты записываются сами, "
        f"без переписки в директе.\n\n"
        f"{E.refresh} <b>Две роли:</b> клиент и мастер — у каждой своё меню и свои функции. "
        f"Переключиться можно командой /role.\n\n"
        f"{E.users} <b>Для кого:</b> мастера маникюра, барберы, бровисты, массажисты, косметологи "
        f"и все, кто сейчас записывает клиентов вручную.\n\n"
        f"<b>Возможности:</b>\n"
        f"{E.calendar} Клиент сам выбирает одну или несколько услуг, день и свободное время, оставляет имя и телефон.\n"
        f"{E.megaphone} Мастеру сразу приходит готовая запись с кнопками «Подтвердить» и «Отклонить».\n"
        f"{E.chat_ok} Клиент получает уведомление о том, что запись подтверждена или отклонена.\n"
        f"{E.remind} За 24 часа до визита бот напоминает клиенту, и тот отвечает «Приду» или «Отменить».\n"
        f"{E.lock} Занятое время скрыто, поэтому двойных записей не бывает.\n"
        f"{E.checkbox} Клиент может посмотреть и отменить свои записи.\n"
        f"{E.pin} В разделах «Услуги и цены» и «Как нас найти» есть адрес, график и контакты.\n"
        f"{E.briefcase} У мастера есть панель с расписанием на сегодня и на неделю.\n"
        f"{E.gear} Мастер сам меняет график в боте: часы работы по дням, выходные, отпуск, "
        f"закрытые часы — клиенты видят только то время, когда можно записаться.\n"
        f"{E.diamond} Мини-приложение прямо в Telegram: клиенту — запись в пару касаний, мастеру — кабинет "
        f"с лентой записей, заявками, клиентами, графиком и записью клиента, который позвонил по телефону.\n\n"
        f"<b>Что это даёт мастеру:</b> меньше времени на переписку, меньше неявок благодаря "
        f"напоминаниям, а запись работает 24/7 {E.moon} — даже когда мастер занят клиентом или спит."
    )


def services_info(salon: Salon) -> str:
    parts = [f"{E.wallet} <b>Услуги и цены</b>"]
    for s in salon.services:
        line = (
            f"{by_name(s.icon)} <b>{esc(s.title)}</b>\n"
            f"{fmt_price(s.price)} · {fmt_duration(s.duration)}"
        )
        if s.description:
            line += f"\n<i>{esc(s.description)}</i>"
        parts.append(line)
    return "\n\n".join(parts)


def contacts(salon: Salon, schedule_lines: list[str]) -> str:
    lines = [
        f"{E.pin} <b>Как нас найти</b>\n",
        f"<b>{esc(salon.name)}</b>",
        f"{E.home} {esc(salon.address)}",
    ]
    if salon.directions:
        lines.append(f"{E.forward} {esc(salon.directions)}")
    lines.append(f"\n{E.clock} <b>График работы</b>")
    lines += [esc(x) for x in schedule_lines]
    lines.append(f"\n{E.phone} {esc(salon.phone)}")
    if salon.telegram:
        lines.append(f"{E.plane} @{esc(salon.telegram)}")
    if salon.instagram:
        lines.append(f'{E.camera} <a href="https://instagram.com/{esc(salon.instagram)}">Instagram</a>')
    return "\n".join(lines)


# ── запись ───────────────────────────────────────────────────────────────


def step_service(combo: Combo | None = None) -> str:
    text = f"{E.brush} <b>Шаг 1 из 4 · Услуги</b>\n\nОтметьте одну или несколько услуг:"
    if combo:
        text += (
            f"\n\n{E.check} <b>Выбрано:</b> {esc(', '.join(s.title for s in combo.services))}\n"
            f"{E.wallet} {fmt_price(combo.price)} · {E.stopwatch} {fmt_duration(combo.duration)}\n\n"
            f"Нажмите «Далее», чтобы выбрать день."
        )
    return text


def too_long_visit() -> str:
    return "Столько услуг не поместится в один визит — уберите что-нибудь"


def service_head(s: Service | Combo) -> str:
    return f"{by_name(s.icon)} <b>{esc(s.title)}</b> · {fmt_price(s.price)} · {fmt_duration(s.duration)}"


def step_day(s: Service | Combo, has_days: bool) -> str:
    text = f"{E.calendar} <b>Шаг 2 из 4 · День</b>\n\n{service_head(s)}\n\n"
    if has_days:
        text += "Выберите удобный день. Показаны только дни, где есть свободное время:"
    else:
        text += (f"{E.warning} В ближайшие дни нет свободного окна такой длины. "
                 f"Уберите одну из услуг или загляните позже.")
    return text


def step_time(s: Service | Combo, day: date, today: date, starts: list[int]) -> str:
    text = (
        f"{E.clock} <b>Шаг 3 из 4 · Время</b>\n\n"
        f"{service_head(s)}\n"
        f"{E.calendar} {fmt_date(day, today)}\n\n"
    )
    if starts:
        example = starts[len(starts) // 2]
        text += (
            f"Ниже — только свободное время {E.lock} <i>занятое скрыто</i>.\n"
            f"Нажмите на время начала визита. Визит займёт {fmt_duration(s.duration)}: "
            f"например, {hm(example)}–{hm(example + s.duration)}."
        )
    else:
        text += f"{E.warning} На этот день всё уже занято. Выберите другой день."
    return text


def step_contacts_known(name: str, phone: str) -> str:
    return (
        f"{E.person} <b>Шаг 4 из 4 · Контакты</b>\n\n"
        f"Записать вас с этими данными?\n\n"
        f"{E.person_circle} {esc(name)}\n{E.phone} {esc(phone)}"
    )


def step_name() -> str:
    return f"{E.person} <b>Шаг 4 из 4 · Контакты</b>\n\n{E.edit} Как вас зовут? Напишите имя сообщением."


def bad_name() -> str:
    return f"{E.warning} Напишите, пожалуйста, имя текстом — от 2 до 40 символов."


def step_phone(name: str) -> str:
    return (
        f"Приятно познакомиться, {esc(name)}! {E.smile}\n\n"
        f"{E.phone} Теперь номер телефона — нажмите кнопку «Отправить мой номер» внизу "
        f"или напишите номер сообщением."
    )


def bad_phone() -> str:
    return f"{E.warning} Не похоже на номер телефона. Пример: <code>+7 900 123-45-67</code>"


def booking_details(s_title: str, price: int, duration: int, day: str, start_min: int,
                    today: date, name: str | None = None, phone: str | None = None) -> str:
    lines = [
        f"{E.brush} {esc(s_title)}",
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
    return f"{E.note} <b>Проверьте запись</b>\n\n{details}\n\nВсё верно?"


def booking_sent(details: str) -> str:
    return (
        f"{E.clap} <b>Заявка отправлена!</b>\n\n{details}\n\n"
        f"{E.pending} Мастер подтвердит запись в ближайшее время — я сразу пришлю уведомление."
    )


def slot_taken() -> str:
    return f"{E.warning} <b>Ой, это время только что заняли.</b>\nВыберите, пожалуйста, другое:"


def too_many(limit: int) -> str:
    return (
        f"{E.hand} У вас уже {limit} активные записи — это максимум.\n"
        f"Отмените одну из них в «Моих записях», чтобы записаться снова."
    )


def booking_cancelled_by_user() -> str:
    return f"{E.cross} Запись не создана. Возвращайтесь, когда будет удобно!"


def session_expired() -> str:
    return f"{E.refresh} Эта запись уже неактуальна. Начните заново:"


# ── мои записи ───────────────────────────────────────────────────────────


def my_bookings(bookings: list[Booking], today: date) -> str:
    if not bookings:
        return (
            f"{E.checkbox} <b>Мои записи</b>\n\n"
            f"У вас пока нет предстоящих записей. Запишитесь — это займёт минуту {E.smile}"
        )
    parts = [f"{E.checkbox} <b>Мои записи</b>"]
    for b in bookings:
        parts.append(
            f"<b>{fmt_date(b.day, today)}, {hm(b.start_min)}</b>\n"
            f"{E.brush} {esc(b.service_title)} · {fmt_price(b.price)}\n"
            f"{status_line(b)}"
        )
    return "\n\n".join(parts)


def cancel_ask(b: Booking, today: date) -> str:
    return (
        f"{E.warning} <b>Отменить запись?</b>\n\n"
        f"{booking_details(b.service_title, b.price, b.duration, b.day, b.start_min, today)}"
    )


def cancelled_ok() -> str:
    return f"{E.trash} Запись отменена. Время освободилось для других клиентов."


# ── уведомления клиенту ──────────────────────────────────────────────────


def client_confirmed(b: Booking, salon: Salon, today: date) -> str:
    return (
        f"{E.verified} <b>Запись подтверждена!</b>\n\n"
        f"{booking_details(b.service_title, b.price, b.duration, b.day, b.start_min, today)}\n"
        f"{E.pin} {esc(salon.address)}\n\n"
        f"{E.remind} Напомню о визите за 24 часа. До встречи! {E.heart}"
    )


def client_declined(b: Booking, today: date) -> str:
    return (
        f"{E.cross} <b>Мастер не сможет принять вас в это время</b>\n\n"
        f"{fmt_date(b.day, today)}, {hm(b.start_min)} · {esc(b.service_title)}\n\n"
        f"Пожалуйста, выберите другое время — свободные окна ещё есть."
    )


def client_cancelled_by_master(b: Booking, today: date) -> str:
    return (
        f"{E.cross} <b>Мастер отменил вашу запись</b>\n\n"
        f"{fmt_date(b.day, today)}, {hm(b.start_min)} · {esc(b.service_title)}\n\n"
        f"Извините за неудобство! Выберите, пожалуйста, другое время."
    )


def reminder(b: Booking, salon: Salon, today: date) -> str:
    return (
        f"{E.remind} <b>Напоминание о записи</b>\n\n"
        f"Ждём вас <b>{fmt_date(b.day, today)} в {hm(b.start_min)}</b>\n"
        f"{E.brush} {esc(b.service_title)}\n"
        f"{E.pin} {esc(salon.address)}\n\n"
        f"Пожалуйста, подтвердите визит:"
    )


def reminder_coming(b: Booking, today: date) -> str:
    return (
        f"{E.check_circle} <b>Отлично, ждём вас!</b>\n\n"
        f"{fmt_date(b.day, today)} в {hm(b.start_min)} · {esc(b.service_title)}\n\n"
        f"Если планы изменятся — отменить запись можно в «Моих записях»."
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
        f"{E.robot} <i>Демо: так эту заявку видит мастер. Нажмите «Подтвердить» или «Отклонить» "
        f"и посмотрите, какое уведомление придёт клиенту.</i>\n\n"
    )


def master_card(b: Booking, today: date, demo_copy: bool = False) -> str:
    head = f"{E.megaphone} <b>Новая запись #{b.id}</b>" if b.status == "pending" else f"{E.note} <b>Запись #{b.id}</b>"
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
        f"{E.trash} <b>Клиент отменил запись #{b.id}</b>\n\n"
        f"{fmt_date(b.day, today)}, {hm(b.start_min)}–{hm(b.end_min)} · {esc(b.service_title)}\n"
        f"{E.person_circle} {client_link(b)}\n\n"
        f"Время снова доступно для записи."
    )


def master_client_coming(b: Booking, today: date) -> str:
    return (
        f"{E.check_circle} <b>Клиент подтвердил визит</b>\n\n"
        f"{fmt_date(b.day, today)}, {hm(b.start_min)} · {esc(b.service_title)}\n"
        f"{E.person_circle} {client_link(b)}"
    )
