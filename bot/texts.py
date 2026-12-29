"""Тексты сообщений (HTML) с премиум-эмодзи."""

from __future__ import annotations

from datetime import date, timedelta

from .db import Account, Booking, Copy, Review, Wait
from .emoji import E, by_name
from .i18n import DEFAULT_LANG, LANG_NAMES, _, get_lang, plural, tr_title
from .paws import Paws
from .prepay import split_number
from .salon import Combo, Salon, Service
from .utils import (
    esc,
    fmt_date,
    fmt_date_long,
    fmt_date_short,
    fmt_duration,
    fmt_price,
    hm,
)

def status_line(b: Booking, missed: bool = False) -> str:
    if missed:
        return f"{E.clock} " + _("Без ответа · время визита прошло")
    if b.no_show:
        return f"{E.cross} " + _("Клиент не пришёл")
    if b.status == "confirmed" and b.client_answer == "coming":
        return f"{E.verified} " + _("Подтверждена · клиент придёт")
    if b.status == "cancelled" and b.cancelled_by == "client":
        return f"{E.trash} " + _("Отменена клиентом")
    if b.status == "cancelled" and b.cancelled_by == "master":
        return f"{E.trash} " + _("Отменена мастером")
    if b.status == "cancelled" and b.cancelled_by == "unpaid":
        return f"{E.trash} " + _("Отменена: нет предоплаты")
    return {
        "pending": f"{E.pending} " + _("Ожидает подтверждения мастера"),
        "confirmed": f"{E.verified} " + _("Подтверждена"),
        "declined": f"{E.cross} " + _("Отклонена мастером"),
        "cancelled": f"{E.trash} " + _("Отменена"),
    }.get(b.status, b.status)


def hello(first_name: str) -> str:
    return f"{E.clap} <b>" + _("Здравствуйте, {name}!", name=esc(first_name)) + "</b>"


def welcome(salon: Salon, first_name: str, demo: bool) -> str:
    if salon.id:   # аккаунт мастера: название может быть просто именем, поэтому без склонений
        intro = f"{E.home} <b>{esc(_(salon.name))}</b>"
        if salon.tagline:
            intro += f"\n{esc(_(salon.tagline))}"
        if not salon.can_book:
            return hello(first_name) + f"\n\n{intro}\n\n" + booking_closed(salon)
        intro += "\n\n" + _("Здесь можно записаться онлайн за минуту, без переписки в директе.")
        return hello(first_name) + f"\n\n{intro}\n\n" + _welcome_steps()
    text = (
        hello(first_name) + "\n\n"
        + _("Это онлайн-запись в <b>{salon}</b> — {tagline}.", salon=esc(_(salon.name)), tagline=esc(_(salon.tagline)))
        + "\n" + _("Запишу вас к мастеру за минуту, без переписки в директе.") + "\n\n"
        + _welcome_steps()
    )
    return text + _demo_hint(demo)


def _demo_hint(demo: bool) -> str:
    if not demo:
        return ""
    return (
        f"\n\n{E.robot} <b>" + _("Это демо-бот, вы в режиме клиента.") + "</b> "
        + _("Запишитесь, а потом нажмите «Перейти в режим мастера» — увидите, как ваша заявка выглядит у мастера.")
    )


def invite(salon: Salon, first_name: str = "", demo: bool = False) -> str:
    """Записываются в мини-приложении: сообщение короткое, под ним зелёная кнопка."""
    text = hello(first_name) + "\n\n" if first_name else ""
    text += f"{E.home} <b>{esc(_(salon.name))}</b>"
    if salon.tagline:
        text += f"\n{esc(_(salon.tagline))}"
    if not salon.can_book:
        return f"{text}\n\n" + booking_closed(salon)
    return f"{text}\n\n" + _("Нажмите на кнопку, выберите услугу и время.") + _demo_hint(demo)


def _welcome_steps() -> str:
    return (
        f"{E.calendar} " + _("Выберите услугу, день и свободное время") + "\n"
        + f"{E.check} " + _("Мастер подтвердит запись — я пришлю уведомление") + "\n"
        + f"{E.remind} " + _("Напомню о визите за 24 часа")
    )


def closed_alert(salon: Salon) -> str:
    """Почему сейчас не записаться — одной строкой."""
    return _("Мастер не принимает ваши записи") if salon.refused else _("Сейчас мастер не принимает онлайн-запись")


def booking_closed(salon: Salon) -> str:
    """Подписка мастера закончилась: записаться нельзя, но связаться можно. Заблокированному — только коротко."""
    if salon.refused:
        return f"{E.pending} " + closed_alert(salon)
    text = f"{E.pending} " + _("Сейчас мастер не принимает онлайн-запись. Свяжитесь с мастером напрямую.")
    if salon.phone:
        text += f"\n{E.phone} {esc(salon.phone)}"
    if salon.telegram:
        text += f"\n{E.plane} @{esc(salon.telegram)}"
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


def lobby(first_name: str, trial_days: int) -> str:
    """Старт без ссылки мастера в боте, где есть только аккаунты мастеров."""
    return (
        hello(first_name) + "\n\n" + _("Это бот онлайн-записи к мастерам.") + "\n\n"
        + f"{E.person} <b>" + _("Вы клиент?") + "</b>\n"
        + _("Откройте ссылку, которую дал вам мастер, — запись к нему откроется сразу.") + "\n\n"
        + f"{E.briefcase} <b>" + _("Вы мастер?") + "</b>\n"
        + _("Создайте свой кабинет: услуги, график и личная ссылка для клиентов. Заявки приходят сюда, "
            "напоминания клиентам бот отправляет сам. Первые {days} бесплатно.",
            days=plural(trial_days, "день", "дня", "дней"))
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
        + _("мастера маникюра, барберы, массажисты, тату-мастера, автосервисы, тренеры и все, кто сейчас записывает "
            "клиентов вручную.")
        + "\n\n<b>" + _("Возможности:") + "</b>\n"
        + f"{E.calendar} " + _("Клиент сам выбирает одну или несколько услуг, день и свободное время, "
                               "оставляет имя и телефон.") + "\n"
        + f"{E.megaphone} " + _("Мастеру сразу приходит готовая запись с кнопками «Подтвердить» и «Отклонить».") + "\n"
        + f"{E.chat_ok} " + _("Клиент получает уведомление о том, что запись подтверждена или отклонена.") + "\n"
        + f"{E.remind} " + _("За 24 часа до визита бот напоминает клиенту, и тот отвечает «Приду» или «Отменить».") + "\n"
        + f"{E.remind_hour} " + _("За 2 часа — ещё одно короткое напоминание с адресом.") + "\n"
        + f"{E.star_filled} " + _("После визита бот просит оценить работу мастера и оставить отзыв: хорошие видят "
                                  "другие клиенты, а о плохой оценке мастер узнаёт сразу.") + "\n"
        + f"{E.calendar} " + _("Через 3–6 недель (у каждой услуги свой срок) бот сам напоминает: "
                               "«Пора снова к мастеру» — и записывает на те же услуги в пару касаний.") + "\n"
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
            f"{fmt_price(s.price, s.currency)} · {fmt_duration(s.duration)}"
        )
        if s.description:
            line += f"\n<i>{esc(_(s.description))}</i>"
        parts.append(line)
    return "\n\n".join(parts)


def contacts(salon: Salon, schedule_lines: list[str]) -> str:
    lines = [
        f"{E.pin} <b>" + _("Как нас найти") + "</b>\n",
        f"<b>{esc(_(salon.name))}</b>",
    ]
    lines.append(f"{E.home} " + (esc(_(salon.address)) if salon.address else _("Адрес мастер пришлёт после записи.")))
    if salon.directions:
        lines.append(f"{E.forward} {esc(_(salon.directions))}")
    lines.append(f"\n{E.clock} <b>" + _("График работы") + "</b>")
    lines += [esc(x) for x in schedule_lines]
    lines.append("")
    if salon.phone:
        lines.append(f"{E.phone} {esc(salon.phone)}")
    if salon.telegram:
        lines.append(f"{E.plane} @{esc(salon.telegram)}")
    if salon.instagram:
        lines.append(f'{E.camera} <a href="https://instagram.com/{esc(salon.instagram)}">Instagram</a>')
    return "\n".join(lines).rstrip()


# ── запись ───────────────────────────────────────────────────────────────


def step_head(n: int, title: str) -> str:
    return "<b>" + _("Шаг {n} из 4 · {title}", n=n, title=title) + "</b>"


def step_service(combo: Combo | None = None) -> str:
    text = f"{E.tag} " + step_head(1, _("Услуги")) + "\n\n" + _("Отметьте одну или несколько услуг:")
    if combo:
        text += (
            f"\n\n{E.check} <b>" + _("Выбрано:") + "</b> "
            + esc(", ".join(_(s.title) for s in combo.services)) + "\n"
            + f"{E.wallet} {fmt_price(combo.price, combo.currency)} · {E.stopwatch} {fmt_duration(combo.duration)}\n\n"
            + _("Нажмите «Далее», чтобы выбрать день.")
        )
    return text


def too_long_visit() -> str:
    return _("Столько услуг не поместится в один визит — уберите что-нибудь")


def service_head(s: Service | Combo) -> str:
    return f"{by_name(s.icon)} <b>{esc(tr_title(s.title))}</b> · {fmt_price(s.price, s.currency)} · {fmt_duration(s.duration)}"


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
                    today: date, name: str | None = None, phone: str | None = None, currency: str = "RUB",
                    discount: int = 0) -> str:
    """price — уже со скидкой discount (проценты, карта с лапками)."""
    lines = [
        f"{E.tag} {esc(tr_title(s_title))}",
        f"{E.wallet} {fmt_price(price, currency)} · {E.stopwatch} {fmt_duration(duration)}",
        *(["🐾 " + _("Скидка {percent}% по карте с лапками", percent=discount)] if discount else []),
        f"{E.calendar} {fmt_date(day, today)}",
        f"{E.clock} {hm(start_min)}–{hm(start_min + duration)}",
    ]
    if name:
        lines.append(f"{E.person_circle} {esc(name)}")
    if phone:
        lines.append(f"{E.phone} {esc(phone)}")
    return "\n".join(lines)


def details_of(b: Booking, today: date, contacts: bool = True) -> str:
    return booking_details(b.service_title, b.price, b.duration, b.day, b.start_min, today,
                           b.client_name if contacts else None, b.phone if contacts else None, b.currency, b.discount)


def summary(details: str, prepay: str = "") -> str:
    """prepay — сумма предоплаты, если она понадобится."""
    if prepay:
        details += "\n💳 " + _("Предоплата {money}: куда перевести, пришлю сразу после записи", money=prepay)
    return f"{E.note} <b>" + _("Проверьте запись") + f"</b>\n\n{details}\n\n" + _("Всё верно?")


def booking_sent(b: Booking, today: date, pay_to: str = "") -> str:
    """pay_to — куда переводить предоплату, если мастер её просит."""
    return (
        f"{E.clap} <b>" + _("Заявка отправлена!") + f"</b>\n\n{details_of(b, today)}\n\n"
        + (prepay_ask(b, today, pay_to) if b.prepay_state == "asked" else
           f"{E.pending} " + _("Мастер подтвердит запись в ближайшее время — я сразу пришлю уведомление."))
    )


# ── предоплата: деньги идут мастеру напрямую ─────────────────────────────


def prepay_money(b: Booking) -> str:
    return fmt_price(b.prepay, b.currency)


def pay_details(pay_to: str) -> str:
    before, number, after = split_number(pay_to)
    return esc(before) + (f"<code>{esc(number)}</code>" if number else "") + esc(after)


def pay_until(b: Booking, today: date) -> str:
    """До какого времени ждём перевод: «18:30» или «12:00 (завтра)». Пусто — срока нет."""
    if not b.pay_until:
        return ""
    day, time = b.pay_until.split("T")
    if day == today.isoformat():
        return time
    return f"{time} ({_('завтра') if day == (today + timedelta(days=1)).isoformat() else fmt_date_short(day)})"


def prepay_wait(b: Booking, today: date) -> str:
    """Перевода ещё нет: одной строкой, со сроком."""
    if b.pay_until:
        return "💳 " + _("Предоплата {money}: ждём перевод до {until}", money=prepay_money(b), until=pay_until(b, today))
    return "💳 " + _("Предоплата {money}: ждём перевод", money=prepay_money(b))


def prepay_ask(b: Booking, today: date, pay_to: str) -> str:
    return (
        "💳 <b>" + _("Переведите мастеру предоплату {money}", money=prepay_money(b)) + "</b>\n"
        + pay_details(pay_to) + "\n\n"
        + _("Деньги идут сразу мастеру. Перевели — нажмите кнопку ниже: мастер проверит и подтвердит запись.")
        + (f"\n\n{E.clock} <b>" + _("Успейте до {until}, иначе запись отменится.", until=pay_until(b, today)) + "</b>"
           if b.pay_until else "")
    )


def prepay_nudge(b: Booking, today: date, pay_to: str) -> str:
    return (
        f"{E.pending} <b>" + _("Запись ждёт предоплату") + "</b>\n\n" + when_line(b, today) + "\n\n" + prepay_ask(b, today, pay_to)
        + "\n\n" + _("Передумали — отмените запись в «Моих записях».")
    )


def prepay_marked(b: Booking, today: date) -> str:
    return (
        f"{E.check_circle} <b>" + _("Мастер знает, что вы перевели {money}", money=prepay_money(b)) + "</b>\n\n"
        + when_line(b, today) + "\n\n"
        + _("Мастер проверит деньги и подтвердит запись — я сразу пришлю уведомление.")
    )


def _paid_line(b: Booking) -> str:
    """Клиенту: предоплата у мастера, столько-то осталось."""
    if b.prepay_state != "got":
        return ""
    left = b.price - b.prepay
    return "💳 " + (_("Предоплата {money} получена, на месте останется {left}", money=prepay_money(b), left=fmt_price(left, b.currency))
                    if left else _("Оплачено полностью: {money}", money=prepay_money(b))) + "\n"


def refund_line(b: Booking, salon: Salon) -> str:
    """Запись не состоится, а деньги клиент уже перевёл: вернуть их может только мастер."""
    if b.prepay_state not in ("sent", "got"):
        return ""
    contact = f"@{esc(salon.telegram)}" if salon.telegram else esc(salon.phone)
    return "\n\n💳 " + _("Вы перевели предоплату {money}. О возврате договоритесь с мастером.", money=prepay_money(b)) + (
        f" {contact}" if contact else "")


def master_prepay_line(b: Booking, today: date) -> str:
    money = prepay_money(b)
    return {
        "asked": prepay_wait(b, today) + "\n",
        "sent": "💳 <b>" + _("Клиент перевёл {money}: проверьте, пришли ли деньги", money=money) + "</b>\n",
        "got": "💳 " + _("Предоплата {money} получена", money=money) + "\n",
    }.get(b.prepay_state or "", "")


def slot_taken() -> str:
    return f"{E.warning} <b>" + _("Ой, это время только что заняли.") + "</b>\n" + _("Выберите, пожалуйста, другое:")


def too_many(limit: int) -> str:
    return (
        f"{E.hand} " + _("У вас уже {n} активные записи — это максимум.", n=limit) + "\n"
        + _("Отмените одну из них в «Моих записях», чтобы записаться снова.")
    )


def too_many_alert(limit: int) -> str:
    return _("У вас уже {n} активные записи — это максимум. Отмените одну, чтобы записаться снова.", n=limit)


def booking_cancelled_by_user() -> str:
    return f"{E.cross} " + _("Запись не создана. Возвращайтесь, когда будет удобно!")


def session_expired() -> str:
    return f"{E.refresh} " + _("Эта запись уже неактуальна. Начните заново:")


# ── мои записи ───────────────────────────────────────────────────────────


def my_bookings(bookings: list[Booking], today: date, pay_to: str = "") -> str:
    """pay_to — куда переводить предоплату, если какая-то запись её ждёт."""
    head = f"{E.checkbox} <b>" + _("Мои записи") + "</b>"
    if not bookings:
        return head + "\n\n" + _("У вас пока нет предстоящих записей. Запишитесь — это займёт минуту") + f" {E.smile}"
    parts = [head]
    for b in bookings:
        parts.append(
            f"<b>{fmt_date(b.day, today)}, {hm(b.start_min)}</b>\n"
            f"{E.tag} {esc(tr_title(b.service_title))} · {fmt_price(b.price, b.currency)}\n"
            f"{status_line(b)}"
            + ("\n" + prepay_wait(b, today) + "\n" + pay_details(pay_to)
               if b.prepay_state == "asked" and b.status == "pending" else "")
        )
    return "\n\n".join(parts)


def cancel_ask(b: Booking, today: date) -> str:
    return (
        f"{E.warning} <b>" + _("Отменить запись?") + "</b>\n\n"
        + details_of(b, today, contacts=False)
        + ("\n\n💳 " + _("Предоплата {money} уже у мастера. Вернуть ли её, решает мастер.", money=prepay_money(b))
           if b.prepay_state in ("sent", "got") else "")
    )


def cancelled_ok() -> str:
    return f"{E.trash} " + _("Запись отменена. Время освободилось для других клиентов.")


# ── лист ожидания ────────────────────────────────────────────────────────


def hot_offer(w: Wait, title: str, today: date) -> str:
    return (
        "🔥 <b>" + _("Освободилось время!") + "</b>\n\n"
        + f"{E.calendar} {fmt_date(w.day, today)}\n{E.tag} {esc(tr_title(title))}\n\n"
        + _("Об этом узнали все, кто ждал этот день. Кто первый нажмёт на время, тот и записан.")
    )


def hot_missed(w: Wait, today: date) -> str:
    return (
        f"{E.pending} <b>" + _("Это время уже заняли") + "</b>\n\n"
        + _("Вы по-прежнему в листе ожидания на {date}. Освободится ещё — сразу напишу.", date=fmt_date(w.day, today))
    )


def fill_offer(last: Booking, title: str, salon: Salon, d: date, today: date) -> str:
    """Мастер позвал на свободный день тех, кому пора прийти снова."""
    return (
        "📣 <b>" + _("Есть свободное время: {date}", date=fmt_date(d, today)) + "</b>\n\n"
        + _("{name}, мастер {master} приглашает вас снова:", name=esc(last.client_name), master=esc(_(salon.master))) + "\n"
        + f"{E.tag} {esc(tr_title(title))}\n\n"
        + _("Нажмите на удобное время — и заявка у мастера.")
    )


def fill_missed() -> str:
    return f"{E.pending} <b>" + _("Это время уже заняли") + "</b>\n\n" + _("Есть и другие дни — нажмите кнопку ниже.")


def hot_left() -> str:
    return f"{E.check} " + _("Хорошо, больше не буду писать про этот день.")


# ── уведомления клиенту ──────────────────────────────────────────────────


def when_line(b: Booking, today: date) -> str:
    """'пн, 8 декабря, 12:00 · Маникюр'."""
    return f"{fmt_date(b.day, today)}, {hm(b.start_min)} · {esc(tr_title(b.service_title))}"


def address_line(salon: Salon) -> str:
    """Строка с адресом; мастер мог его не указать."""
    return f"{E.pin} {esc(_(salon.address))}\n" if salon.address else ""


def client_confirmed(b: Booking, salon: Salon, today: date) -> str:
    return (
        f"{E.verified} <b>" + _("Запись подтверждена!") + "</b>\n\n"
        + details_of(b, today, contacts=False) + "\n"
        + _paid_line(b) + address_line(salon) + "\n"
        + f"{E.remind} " + _("Напомню о визите за 24 часа. До встречи!") + f" {E.heart}"
    )


def client_declined(b: Booking, today: date, salon: Salon) -> str:
    return (
        f"{E.cross} <b>" + _("Мастер не сможет принять вас в это время") + "</b>\n\n"
        + when_line(b, today) + "\n\n"
        + _("Пожалуйста, выберите другое время — свободные окна ещё есть.") + refund_line(b, salon)
    )


def client_cancelled_by_master(b: Booking, today: date, salon: Salon) -> str:
    return (
        f"{E.cross} <b>" + _("Мастер отменил вашу запись") + "</b>\n\n"
        + when_line(b, today) + "\n\n"
        + _("Извините за неудобство! Выберите, пожалуйста, другое время.") + refund_line(b, salon)
    )


def client_unpaid(b: Booking, today: date, salon: Salon) -> str:
    contact = f"@{esc(salon.telegram)}" if salon.telegram else esc(salon.phone)
    return (
        f"{E.cross} <b>" + _("Запись отменена: не дождались предоплаты") + "</b>\n\n"
        + when_line(b, today) + "\n\n"
        + _("Всё ещё хотите прийти? Запишитесь снова.") + "\n"
        + _("Если вы уже перевели деньги, напишите мастеру.") + (f" {contact}" if contact else "")
    )


def reminder(b: Booking, salon: Salon, today: date) -> str:
    return (
        f"{E.remind} <b>" + _("Напоминание о записи") + "</b>\n\n"
        + _("Ждём вас <b>{date} в {time}</b>", date=fmt_date(b.day, today), time=hm(b.start_min)) + "\n"
        + f"{E.tag} {esc(tr_title(b.service_title))}\n"
        + _paid_line(b) + address_line(salon) + "\n"
        + _("Пожалуйста, подтвердите визит:")
    )


def reminder_coming(b: Booking, today: date) -> str:
    return (
        f"{E.check_circle} <b>" + _("Отлично, ждём вас!") + "</b>\n\n"
        + _("{date} в {time}", date=fmt_date(b.day, today), time=hm(b.start_min))
        + f" · {esc(tr_title(b.service_title))}\n\n"
        + _("Если планы изменятся — отменить запись можно в «Моих записях».")
    )


def reminder_soon(b: Booking, salon: Salon, today: date) -> str:
    text = (
        f"{E.remind_hour} <b>" + _("Скоро ваш визит") + "</b>\n\n"
        + _("Ждём вас <b>{date} в {time}</b>", date=fmt_date(b.day, today), time=hm(b.start_min)) + "\n"
        + f"{E.tag} {esc(tr_title(b.service_title))}\n"
        + address_line(salon)
    )
    if salon.directions:
        text += f"{E.forward} {esc(_(salon.directions))}\n"
    if salon.phone:
        text += "\n" + _("Опаздываете — позвоните: {phone}", phone=esc(salon.phone))
    return text + (
        "\n"
        + _("Планы поменялись — нажмите «Отменить», мастер сразу узнает.")
    )


# ── отзыв после визита ───────────────────────────────────────────────────


def stars(rating: int) -> str:
    return "★" * rating + "☆" * (5 - rating)


def fmt_rating(avg: float) -> str:
    """4.9 -> '4,9' (en: '4.9')."""
    text = f"{avg:.1f}"
    return text if get_lang() == "en" else text.replace(".", ",")


def paw_line(paws: Paws | None) -> str:
    """Сколько лапок на карте после визита; пусто — карты нет или она только началась."""
    if paws is None or not paws.count or paws.booked:
        return ""
    if paws.ready:
        return "🐾 " + _("Карта с лапками заполнена! Следующий визит — со скидкой {percent}%.", percent=paws.percent) + "\n\n"
    return "🐾 " + _("Кошка поставила вам лапку: {n} из {goal}. На полной карте — скидка {percent}%.",
                    n=paws.count, goal=paws.goal, percent=paws.percent) + "\n\n"


def review_ask(b: Booking, today: date, paws: Paws | None = None) -> str:
    return (
        f"{E.star_filled} <b>" + _("Как прошёл визит?") + "</b>\n\n"
        + when_line(b, today) + "\n\n" + paw_line(paws)
        + _("Оцените, пожалуйста, работу мастера от 1 до 5 — это пара секунд, а мастеру очень важно.")
    )


def review_rated(rating: int) -> str:
    if rating >= 4:
        return (
            f"{stars(rating)}\n<b>" + _("Спасибо за оценку!") + "</b>\n\n"
            + f"{E.edit} " + _("Напишите пару слов о визите одним сообщением — отзыв увидят другие клиенты. "
                               "Или нажмите «Пропустить».")
        )
    return (
        f"{stars(rating)}\n<b>" + _("Спасибо за честную оценку") + "</b>\n\n"
        + f"{E.edit} " + _("Напишите, что пошло не так, — мастер прочитает и постарается исправить. "
                           "Этот отзыв увидит только мастер. Или нажмите «Пропустить».")
    )


def review_thanks() -> str:
    return f"{E.heart} <b>" + _("Спасибо за отзыв!") + "</b>\n\n" + _("Будем рады видеть вас снова.")


def review_bad_text() -> str:
    return f"{E.warning} " + _("Напишите отзыв текстом — до 1000 символов. Или нажмите «Пропустить».")


def master_review(b: Booking, rating: int, today: date) -> str:
    text = (
        f"{E.star_filled} <b>" + _("Новая оценка") + f": {stars(rating)}</b>\n\n"
        + when_line(b, today) + "\n"
        + f"{E.person_circle} {client_link(b)}"
    )
    if rating <= 3:
        text += f"\n\n{E.warning} " + _("Клиент недоволен — лучше написать ему и разобраться.")
    return text


def master_review_comment(b: Booking, rating: int, comment: str) -> str:
    return (
        f"{E.chat_ok} <b>" + _("Новый отзыв · {name}", name=esc(b.client_name)) + f"</b> {stars(rating)}\n\n"
        + f"«{esc(comment)}»"
    )


def _review_item(r: Review, today: date, for_master: bool) -> str:
    when = fmt_date(r.day, today) if r.day else ""
    head = f"{stars(r.rating)} <b>{esc(r.client_name)}</b>" + (f" · {when}" if when else "")
    lines = [head]
    if r.service_title:
        lines.append(f"<i>{esc(tr_title(r.service_title))}</i>")
    if r.text:
        body = r.text if len(r.text) <= 400 else r.text[:400].rstrip() + "…"
        lines.append(f"«{esc(body)}»")
    if for_master and not r.is_public:
        lines.append(f"{E.lock} <i>" + _("видите только вы") + "</i>")
    return "\n".join(lines)


def reviews_page(items: list[Review], count: int, avg: float, today: date, for_master: bool = False) -> str:
    head = f"{E.star_filled} <b>" + (_("Отзывы клиентов") if for_master else _("Отзывы")) + "</b>"
    if not count:
        return head + "\n\n" + _("Отзывов пока нет. После визита бот попросит клиентов оценить работу мастера.")
    parts = [head + "\n" + f"<b>{fmt_rating(avg)}</b> {stars(round(avg))} · "
             + plural(count, "оценка", "оценки", "оценок")]
    if for_master:
        parts[0] += "\n<i>" + _("Клиентам видны только оценки 4–5 с текстом.") + "</i>"
    parts += [_review_item(r, today, for_master) for r in items]
    return "\n\n".join(parts)


# ── «пора снова к мастеру» ───────────────────────────────────────────────


def return_ask(b: Booking, today: date) -> str:
    days = (today - date.fromisoformat(b.day)).days
    weeks = max(1, round(days / 7))
    return (
        f"{E.calendar} <b>" + _("Пора снова к мастеру?") + "</b>\n\n"
        + _("С прошлого визита прошло {weeks}:", weeks=plural(weeks, "неделя", "недели", "недель")) + "\n"
        + f"{E.tag} {esc(tr_title(b.service_title))}\n"
        + f"{E.clock} {fmt_date(b.day, today)}\n\n"
        + _("Запишитесь в пару касаний: услуги уже выбраны, осталось выбрать удобное время.")
    )


def return_off() -> str:
    return f"{E.check} " + _("Хорошо, больше не буду напоминать. Записаться можно в любой момент — кнопка ниже.")


def demo_when_note(when: str) -> str:
    return f"{E.robot} <i>" + _("Демо: это сообщение клиент получит {when}.", when=when) + "</i>\n\n"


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


def master_card(b: Booking, today: date, demo_copy: bool = False, missed: bool = False, no_shows: int = 0,
                fresh: bool = False) -> str:
    """no_shows — сколько раз этот клиент уже не пришёл. fresh — только что записался и подтверждён сразу."""
    if fresh or b.status == "pending" and not missed:
        head = f"{E.megaphone} <b>" + _("Новая запись #{id}", id=b.id) + "</b>"
    else:
        head = f"{E.note} <b>" + _("Запись #{id}", id=b.id) + "</b>"
    text = (
        f"{head}\n\n"
        f"{details_of(b, today, contacts=False)}\n"
        f"{E.person_circle} {client_link(b)}\n"
        f"{E.phone} {esc(b.phone)}\n"
        + ("🔥 " + _("Из листа ожидания") + "\n" if b.source == "wait" else "")
        + ("💌 " + _("Бот позвал снова, и клиент записался") + "\n" if b.source == "return" else "")
        + ("📣 " + _("Из приглашения на свободное время") + "\n" if b.source == "fill" else "")
        + (f"{E.warning} " + _("Раньше не пришёл: {times}", times=plural(no_shows, "раз", "раза", "раз")) + "\n"
           if no_shows and (fresh or b.status == "pending") else "")
        + master_prepay_line(b, today)
        + f"\n{status_line(b, missed)}"
    )
    return (demo_card_note() + text) if demo_copy and b.status == "pending" and not missed else text


def master_client_cancelled(b: Booking, today: date, told: int = 0) -> str:
    """Отменил сам или не перевёл предоплату вовремя. told — скольким из листа ожидания уже написали."""
    return (
        f"{E.trash} <b>" + (_("Запись #{id} отменена: клиент не перевёл предоплату", id=b.id) if b.cancelled_by == "unpaid"
                            else _("Клиент отменил запись #{id}", id=b.id)) + "</b>\n\n"
        + f"{fmt_date(b.day, today)}, {hm(b.start_min)}–{hm(b.end_min)} · {esc(tr_title(b.service_title))}\n"
        + f"{E.person_circle} {client_link(b)}\n\n"
        + _("Время снова доступно для записи.")
        + ("\n🔥 " + _("Уже зову тех, кто ждал этот день: {n}", n=told) if told else "")
        + ("\n💳 " + _("Клиент переводил предоплату {money}. Решите вместе, вернуть её или перенести.", money=prepay_money(b))
           if b.prepay_state in ("sent", "got") else "")
    )


def master_client_coming(b: Booking, today: date) -> str:
    return (
        f"{E.check_circle} <b>" + _("Клиент подтвердил визит") + "</b>\n\n"
        + when_line(b, today) + "\n"
        + f"{E.person_circle} {client_link(b)}"
    )


# ── свой кабинет мастера: ссылка и подписка ──────────────────────────────


def my_link(url: str) -> str:
    return (
        f"{E.plane} <b>" + _("Ваша ссылка для клиентов") + f"</b>\n\n{esc(url)}\n\n"
        + _("Отправьте её клиентам и поставьте в шапку профиля. По ней человек сразу попадает на запись к вам.")
    )


def story_ready(url: str) -> str:
    return (
        "🔥 <b>" + _("Картинка для сторис готова") + "</b>\n\n"
        + _("Сохраните её и выложите в сторис. Ссылка для наклейки — нажмите, чтобы скопировать:")
        + f"\n<code>{esc(url)}</code>"
    )


def bad_link() -> str:
    return f"{E.warning} " + _("Эта ссылка не работает. Попросите мастера прислать новую.")


def subscription_extended(until: date) -> str:
    return (
        f"{E.check_circle} <b>" + _("Подписка продлена") + "</b>\n\n"
        + _("Онлайн-запись открыта до {date}. Спасибо!", date=fmt_date_long(until))
    )


def _earned_line(money: str) -> str:
    """Сколько бот вернул мастеру за 30 дней; пока ничего — строки нет."""
    return "💰 <b>" + _("За 30 дней Zabook вернул вам {money}", money=esc(money)) + "</b>\n\n" if money else ""


def _made_line(made: dict, currency: str) -> str:
    """Итог: сколько записей и денег прошло через Zabook."""
    if not made["visits"]:
        return "🧾 " + _("Записей пока не было. Отправьте клиентам свою ссылку: она на главном экране кабинета.") + "\n\n"
    result = _("{bookings} на {money}", bookings=plural(made["visits"], "запись", "записи", "записей"),
               money=fmt_price(made["sum"], currency))
    head = _("За пробный период") if made["trial"] else _("За последние 30 дней")
    return f"🧾 {head}: <b>{result}</b>\n" + ("" if made["money"] else "\n")


def subscription_soon(state: dict, made: dict, currency: str) -> str:
    """made — итог из bot/earned.py; made["money"] — сколько вернул бот, уже строкой."""
    if state["state"] == "trial":
        head = _("Пробный период заканчивается")
    else:
        head = _("Подписка заканчивается")
    return (
        f"{E.pending} <b>{head}</b>\n\n" + _made_line(made, currency) + _earned_line(made["money"])
        + _("Онлайн-запись открыта до {date}. Чтобы клиенты и дальше записывались сами, продлите её: {price} за 30 дней.",
            date=fmt_date_long(date.fromisoformat(state["until"])), price=esc(state["price"]))
        + (" " + _("Сейчас стартовая цена, потом будет {price}.", price=esc(state["later_price"]))
           if state["later_price"] else "")
    )


def subscription_over(state: dict, made: dict, currency: str) -> str:
    return (
        f"{E.lock} <b>" + _("Подписка закончилась") + "</b>\n\n"
        + (_made_line(made, currency) if made["visits"] else "") + _earned_line(made["money"])
        + _("Новые клиенты пока не могут записаться. Ваши записи, клиенты и график на месте, напоминания о "
            "сделанных записях приходят. Продлите подписку в кабинете: {price} за 30 дней.", price=esc(state["price"]))
    )


def _account_line(a: Account) -> str:
    who = f'<b><a href="tg://user?id={a.user_id}">{esc(a.name)}</a></b>' + (f" · {esc(a.master)}" if a.master != a.name else "")
    return who + (f"\n{esc(a.tagline)}" if a.tagline else "") + (f"\n@{esc(a.telegram)}" if a.telegram else "")


def subscription_state(state: dict) -> str:
    until = fmt_date_long(date.fromisoformat(state["until"]))
    return {
        "free": _("бесплатно, без срока"),
        "trial": _("пробный период до {date}", date=until),
        "active": _("подписка до {date}", date=until),
        "over": _("закончилась {date}", date=until),
    }[state["state"]]


def cabinet_line(name: str) -> str:
    """Первая строка сообщения мастеру, у которого несколько кабинетов: о каком из них речь."""
    return f"{E.briefcase} <b>{esc(name)}</b>\n\n" if name else ""


def chat_note(who: str, texts: list[str], more: int = 0) -> str:
    """Новые сообщения в переписке. more — сколько ещё непрочитанных не поместилось."""
    lines = [esc(x if len(x) <= 300 else x[:297] + "…") for x in texts]
    return (f"{E.chat_ok} <b>{esc(who)}</b>\n\n" + (_("Ещё сообщений: {n}", n=more) + "\n\n" if more else "")
            + "\n\n".join(lines))


def admin_new_account(a: Account, state: dict, more: bool = False) -> str:
    head = _("Мастер открыл ещё один кабинет") if more else _("Новый мастер в боте")
    return (f"{E.megaphone} <b>{head}</b>\n\n{_account_line(a)}\n"
            + subscription_state(state))


def admin_wants_subscription(a: Account, state: dict) -> str:
    return (
        f"{E.wallet} <b>" + _("Мастер хочет продлить подписку") + f"</b>\n\n{_account_line(a)}\n"
        + subscription_state(state) + "\n\n"
        + _("Когда получите оплату ({price}), нажмите кнопку — запись у мастера откроется ещё на 30 дней.",
            price=esc(state["price"]))
    )


def admin_accounts(rows: list[tuple[Account, dict]], total: int) -> str:
    head = f"{E.users} <b>" + _("Мастера: {n}", n=total) + "</b>"
    if not rows:
        return head + "\n\n" + _("Пока никто не создал свой кабинет.")
    counts = {k: sum(1 for _a, st in rows if st["state"] == k) for k in ("trial", "active", "over")}
    head += "\n" + _("на пробном: {trial}, с подпиской: {active}, закончилась: {over}", **counts)
    head += "\n" + _("Мастер потерял ключ — сделайте новый: /key и номер кабинета.")
    return "\n\n".join([head] + [f"№{a.id} {_account_line(a)}\n{subscription_state(st)}" for a, st in rows[:20]])


def cabinet_moved(gone: list[Account]) -> str:
    """Прежнему аккаунту: в кабинет (или сразу в несколько) вошли по ключу с другого."""
    if len(gone) > 1:
        head = _("В ваши кабинеты вошли с другого Telegram: {names}", names=esc(", ".join(a.name for a in gone)))
        where = _("Теперь они открываются там, а здесь — нет. Если это вы, всё в порядке.")
    else:
        head = _("В кабинет «{name}» вошли с другого Telegram", name=esc(gone[0].name))
        where = _("Теперь он открывается там, а здесь — нет. Если это вы, всё в порядке.")
    return (
        f"{E.warning} <b>{head}</b>\n\n{where}\n\n"
        + _("Если не вы — откройте приложение, нажмите «Войти по ключу», впишите свой ключ и сразу сделайте новый.")
    )


def admin_new_key(a: Account, key: str) -> str:
    return (
        f"{E.lock} <b>" + _("Новый ключ для кабинета №{id}", id=a.id) + f"</b>\n\n{_account_line(a)}\n\n<code>{key}</code>\n\n"
        + _("Прежний ключ больше не работает. Отдайте новый только самому мастеру: с ним можно войти в кабинет.")
    )


def _copy_line(info: Copy) -> str:
    return _("мастеров: {masters}, записей: {bookings}", masters=info.masters, bookings=info.bookings)


def backup_caption(info: Copy, day: date) -> str:
    return (
        "🗄 <b>" + _("Копия данных за {date}", date=fmt_date_long(day)) + "</b>\n" + _copy_line(info) + "\n\n"
        + _("Файл заперт паролем. Если данные на сервере пропадут, ответьте на него командой /restore.")
    )


def backup_too_big(size: int) -> str:
    return f"{E.warning} " + _("Копия данных стала слишком большой для Telegram ({mb} МБ). Нужен другой способ её хранить.",
                               mb=size // 1_000_000)


def restore_ask(info: Copy, now: Copy) -> str:
    return (
        f"{E.warning} <b>" + _("Вернуть данные из этой копии?") + "</b>\n\n"
        + _("В копии") + f" — {_copy_line(info)}\n" + _("Сейчас") + f" — {_copy_line(now)}\n\n"
        + _("Всё, что появилось после копии, пропадёт. Нынешние данные я сначала пришлю вам файлом.")
    )


def restored(info: Copy) -> str:
    return f"{E.check_circle} <b>" + _("Данные вернулись") + f"</b>\n\n" + _copy_line(info)


# ── поддержка ────────────────────────────────────────────────────────────


def _person_link(user_id: int, name: str) -> str:
    return f'<a href="tg://user?id={user_id}">{esc(name) or user_id}</a>'


def support_start() -> str:
    return (
        f"{E.chat_ok} <b>" + _("Поддержка Zabook") + "</b>\n\n"
        + _("Напишите, что случилось, следующим сообщением. Можно с фото или скриншотом. Ответ придёт сюда.") + "\n\n"
        + _("Передумали: /cancel")
    )


def support_sent(ticket_id: int) -> str:
    return (
        f"{E.check_circle} " + _("Вопрос №{id} отправлен. Ответ придёт сюда.", id=ticket_id) + "\n\n"
        + _("Хотите что-то добавить? Ответьте на это сообщение.")
    )


def support_answer(ticket_id: int, answer: str) -> str:
    """answer — уже готовый HTML; пусто, если следом придёт файл."""
    return (
        f"{E.chat_ok} <b>" + _("Ответ поддержки") + "</b> · " + _("вопрос №{id}", id=ticket_id) + "\n\n"
        + (answer + "\n\n" if answer else "") + "<i>" + _("Есть ещё вопрос? Ответьте на это сообщение.") + "</i>"
    )


def support_cancelled() -> str:
    return _("Хорошо, ничего не отправляю.")


def support_often() -> str:
    return f"{E.pending} " + _("Слишком много сообщений подряд. Подождите несколько минут.")


def support_nowhere() -> str:
    return f"{E.warning} " + _("Сейчас отправить не получилось. Попробуйте чуть позже.")


def support_too_long(limit: int) -> str:
    return f"{E.warning} " + _("Слишком длинно: в одном сообщении помещается {n} знаков. Разделите на два.", n=limit)


def support_card(ticket_id: int, is_new: bool, user, lang: str, own: list[Account], place: Account | None, text: str) -> str:
    """Вопрос в группе поддержки. own — кабинеты человека, place — мастер, которого он открыл как клиент."""
    head = _("Вопрос №{id}", id=ticket_id) if is_new else _("Вопрос №{id} — дополнение", id=ticket_id)
    if own:
        who = f"{E.briefcase} " + _("Мастер") + ": " + ", ".join(f"{esc(a.name)} (№{a.id})" for a in own)
    else:
        who = f"{E.smile} " + _("Клиент") + (" · " + _("открыт мастер {name}", name=esc(place.name)) if place else "")
    return (
        f"{E.chat_ok} <b>{head}</b>\n"
        f"{E.person} {_person_link(user.id, user.full_name)}" + (f" @{esc(user.username)}" if user.username else "")
        + f" (<code>{user.id}</code>)" + (f" · {LANG_NAMES[lang]}" if lang != DEFAULT_LANG else "") + f"\n{who}\n\n"
        f"<blockquote>{esc(text)}</blockquote>"
    )


def support_prompt(ticket_id: int, user) -> str:
    return (
        f"{E.edit} " + _("{name}, напишите ответ на вопрос №{id} следующим сообщением здесь. Он сразу уйдёт человеку, можно с фото.",
                         name=_person_link(user.id, user.first_name), id=ticket_id) + "\n"
        + _("Передумали: /cancel")
    )


def support_answered(ticket_id: int, delivered: bool) -> str:
    if delivered:
        return f"{E.check_circle} " + _("Ответ на вопрос №{id} отправлен.", id=ticket_id)
    return f"{E.warning} " + _("Бот не может написать этому человеку. Ответ на вопрос №{id} он увидит в приложении: «Настройки» → «Поддержка».",
                               id=ticket_id)


def support_connected() -> str:
    return f"{E.check_circle} " + _("Поддержка подключена. Вопросы из @ZabookBot будут приходить сюда.")


def terms_intro() -> str:
    return (
        f"{E.book} <b>" + _("Условия и конфиденциальность") + "</b>\n\n"
        + _("Какие данные хранит Zabook, кто их видит и как их удалить.")
    )


# ── удаление данных по просьбе ───────────────────────────────────────────


def forget_usage() -> str:
    return _("Напишите ID человека, например: /forget 123456789. ID есть в каждом вопросе в поддержку.")


def forget_unknown() -> str:
    return _("О таком человеке в боте ничего нет.")


def forget_wait(ahead: int) -> str:
    return f"{E.warning} " + _("Сначала пусть отменит свои будущие записи: {n}. Иначе мастер будет ждать.", n=ahead)


def forget_ask(user_id: int, name: str, info: dict) -> str:
    lines = [_("Записей: {n}. Они останутся у мастеров без имени и телефона.", n=info["visits"])] if info["visits"] else []
    if info["cabinets"]:
        lines.append(_("Кабинеты удалятся целиком: {names}.", names=", ".join(f"{esc(a.name)} (№{a.id})" for a in info["cabinets"])))
    if info["clients_ahead"]:
        lines.append(f"{E.warning} " + _("В них ещё есть будущие записи: {n}. Клиентов бот не предупредит.", n=info["clients_ahead"]))
    return (
        f"{E.trash} <b>" + _("Удалить всё о человеке?") + f"</b>\n\n{_person_link(user_id, name)} (<code>{user_id}</code>)\n"
        + "\n".join(lines) + "\n\n" + _("Вернуть будет нельзя, только из ночной копии.")
    )


def forgotten(user_id: int) -> str:
    return (
        f"{E.check_circle} " + _("Данные {id} удалены.", id=f"<code>{user_id}</code>") + "\n\n"
        + _("В старых ночных копиях они ещё есть. Лишние файлы с копиями сотрите в этом чате сами.")
    )
