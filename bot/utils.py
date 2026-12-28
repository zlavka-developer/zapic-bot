"""Время, слоты и форматирование."""

from __future__ import annotations

import html
import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo


from .i18n import _, get_lang, plural  # noqa: F401 — plural здесь для старых импортов

# Дни и месяцы — по языкам: порядок слов в датах разный, поэтому не через общий каталог
WEEKDAYS_SHORT = {
    "ru": ("пн", "вт", "ср", "чт", "пт", "сб", "вс"),
    "uk": ("пн", "вт", "ср", "чт", "пт", "сб", "нд"),
    "en": ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
}
WEEKDAYS_FULL = {
    "ru": ("понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"),
    "uk": ("понеділок", "вівторок", "середа", "четвер", "пʼятниця", "субота", "неділя"),
    "en": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
}
MONTHS_GEN = {
    "ru": ("января", "февраля", "марта", "апреля", "мая", "июня", "июля",
           "августа", "сентября", "октября", "ноября", "декабря"),
    "uk": ("січня", "лютого", "березня", "квітня", "травня", "червня", "липня",
           "серпня", "вересня", "жовтня", "листопада", "грудня"),
    "en": ("January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December"),
}
MONTHS_SHORT = {
    "ru": ("янв", "фев", "мар", "апр", "мая", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"),
    "uk": ("січ", "лют", "бер", "кві", "тра", "чер", "лип", "сер", "вер", "жов", "лис", "гру"),
    "en": ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
}

NBSP = "\u00a0"


def wd_short(wd: int) -> str:
    return WEEKDAYS_SHORT[get_lang()][wd]


def wd_full(wd: int) -> str:
    return WEEKDAYS_FULL[get_lang()][wd]


def cap(text: str) -> str:
    """Первая буква — заглавная, остальное как есть (str.capitalize испортил бы «December»)."""
    return text[:1].upper() + text[1:]


def _day_month(d: date, short: bool = False) -> str:
    lang = get_lang()
    month = (MONTHS_SHORT if short else MONTHS_GEN)[lang][d.month - 1]
    return f"{month}{NBSP}{d.day}" if lang == "en" else f"{d.day}{NBSP}{month}"


# ── время ────────────────────────────────────────────────────────────────

def now_local(tz: ZoneInfo) -> datetime:
    return datetime.now(tz)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def utc_ago_iso(ago: timedelta) -> str:
    return (datetime.now(timezone.utc) - ago).isoformat(timespec="seconds")


def parse_hm(value: str) -> int:
    h, m = value.split(":")
    return int(h) * 60 + int(m)


def hm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def minutes_of(dt: datetime) -> int:
    return dt.hour * 60 + dt.minute


def start_dt(day: str | date, start_min: int, tz: ZoneInfo) -> datetime:
    d = date.fromisoformat(day) if isinstance(day, str) else day
    return datetime(d.year, d.month, d.day, tzinfo=tz) + timedelta(minutes=start_min)


def unanswered(booking, tz: ZoneInfo) -> bool:
    """Заявка, на которую мастер не ответил до начала визита: решать по ней уже нечего."""
    return booking.status == "pending" and start_dt(booking.day, booking.start_min, tz) <= now_local(tz)


# ── слоты ────────────────────────────────────────────────────────────────

def overlaps(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
    return a_start < b_end and b_start < a_end


def free_starts(
    hours: tuple[int, int] | None,
    d: date,
    duration: int,
    busy: list[tuple[int, int]],
    now: datetime,
    step: int = 30,
    lead_minutes: int = 60,
) -> list[int]:
    """Свободные времена начала для услуги длительностью `duration` минут.

    hours — рабочие часы этого дня в минутах (None — выходной). Учитывает занятые интервалы
    и минимальный запас времени до визита.
    """
    if hours is None:
        return []
    open_m, close_m = hours
    today = now.date()
    if d < today:
        return []
    earliest = minutes_of(now) + lead_minutes if d == today else -1
    result: list[int] = []
    t = open_m
    while t + duration <= close_m:
        if t >= earliest and not any(overlaps(t, t + duration, s, e) for s, e in busy):
            result.append(t)
        t += step
    return result


def free_windows(hours: tuple[int, int] | None, busy: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Свободные промежутки рабочего дня (для расписания мастера)."""
    if hours is None:
        return []
    open_m, close_m = hours
    windows: list[tuple[int, int]] = []
    cursor = open_m
    for s, e in sorted(busy):
        if s > cursor:
            windows.append((cursor, min(s, close_m)))
        cursor = max(cursor, e)
    if cursor < close_m:
        windows.append((cursor, close_m))
    return [(s, e) for s, e in windows if e - s > 0]


def merge_ranges(ranges) -> list[tuple[int, int]]:
    """Сортирует промежутки и склеивает пересекающиеся и соседние: [(13:00,14:00),(14:00,15:00)] -> [(13:00,15:00)]."""
    out: list[tuple[int, int]] = []
    for s, e in sorted((s, e) for s, e in ranges if e > s):
        if out and s <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return out


def clip_ranges(ranges, hours: tuple[int, int] | None) -> list[tuple[int, int]]:
    """Обрезает промежутки по рабочим часам дня; то, что целиком вне часов, пропадает."""
    if not hours:
        return []
    return merge_ranges((max(s, hours[0]), min(e, hours[1])) for s, e in ranges)


def subtract_range(ranges, cut_start: int, cut_end: int) -> list[tuple[int, int]]:
    """Вырезает из промежутков отрезок [cut_start, cut_end)."""
    out: list[tuple[int, int]] = []
    for s, e in merge_ranges(ranges):
        if s < cut_start:
            out.append((s, min(e, cut_start)))
        if e > cut_end:
            out.append((max(s, cut_end), e))
    return merge_ranges(out)


def fmt_ranges(ranges) -> str:
    """[(780, 840), (960, 990)] -> '13:00–14:00, 16:00–16:30'."""
    return ", ".join(f"{hm(s)}–{hm(e)}" for s, e in ranges)


# ── форматирование ───────────────────────────────────────────────────────

def esc(value: object) -> str:
    return html.escape(str(value), quote=False)


# валюта прайса: код -> как показываем после суммы
CURRENCIES = {
    "RUB": "₽", "UAH": "₴", "EUR": "€", "USD": "$", "GBP": "£", "BYN": "Br", "KZT": "₸", "PLN": "zł", "CZK": "Kč",
    "MDL": "lei", "GEL": "₾", "AMD": "֏", "TRY": "₺", "AED": "AED", "UZS": "UZS", "ILS": "₪",
}


def currency_sign(code: str) -> str:
    return CURRENCIES.get(code, code)


def fmt_price(value: int, currency: str = "RUB") -> str:
    return f"{value:,}".replace(",", NBSP) + f"{NBSP}{currency_sign(currency)}"


def fmt_duration(minutes: int) -> str:
    h, m = divmod(minutes, 60)
    hours, mins = _("ч"), _("мин")
    if h and m:
        return f"{h}{NBSP}{hours} {m}{NBSP}{mins}"
    if h:
        return f"{h}{NBSP}{hours}"
    return f"{m}{NBSP}{mins}"


def fmt_date(d: date | str, today: date | None = None) -> str:
    """'пн, 8 декабря' или 'сегодня, 8 декабря' (en: 'Mon, December 8', 'today, December 8')."""
    d = date.fromisoformat(d) if isinstance(d, str) else d
    prefix = wd_short(d.weekday())
    if today is not None:
        if d == today:
            prefix = _("сегодня")
        elif d == today + timedelta(days=1):
            prefix = _("завтра")
    return f"{prefix}, {_day_month(d)}"


def fmt_date_short(d: date | str) -> str:
    """'8 дек' / 'Dec 8'."""
    d = date.fromisoformat(d) if isinstance(d, str) else d
    return _day_month(d, short=True)


def fmt_date_long(d: date) -> str:
    """'8 декабря' (en: 'December 8')."""
    return _day_month(d)


def day_button_label(d: date, today: date) -> str:
    if d == today:
        prefix = _("Сегодня")
    elif d == today + timedelta(days=1):
        prefix = _("Завтра")
    else:
        prefix = cap(wd_short(d.weekday()))
    return f"{prefix}, {_day_month(d, short=True)}"


def breaks_text(breaks) -> str:
    """'перерыв 13:00–14:00' / 'перерывы 13:00–14:00, 16:00–16:30'."""
    if len(breaks) == 1:
        return _("перерыв {ranges}", ranges=fmt_ranges(breaks))
    return _("перерывы {ranges}", ranges=fmt_ranges(breaks))


def day_hours_text(hours: tuple[int, int] | None, breaks=()) -> str:
    """'10:00–20:00, перерыв 13:00–14:00' / 'выходной'."""
    if not hours:
        return _("выходной")
    text = f"{hm(hours[0])}–{hm(hours[1])}"
    if breaks:
        text += ", " + breaks_text(breaks)
    return text


def schedule_rows(weekly: dict[int, tuple[int, int] | None],
                  breaks: dict[int, list[tuple[int, int]]] | None = None) -> list[dict]:
    """График, сжатый по одинаковым дням: [{'days': 'Пн–Пт', 'hours': '10:00–20:00', 'note': 'Перерыв …'}]."""
    breaks = breaks or {}

    def key(wd: int):
        h = weekly.get(wd)
        return (h, tuple(breaks.get(wd, ())) if h else ())

    rows: list[dict] = []
    i = 0
    while i < 7:
        j = i
        while j + 1 < 7 and key(j + 1) == key(i):
            j += 1
        label = cap(wd_short(i)) + ("–" + cap(wd_short(j)) if j > i else "")
        hours = weekly.get(i)
        day_breaks = breaks.get(i, ()) if hours else ()
        rows.append({
            "days": label,
            "hours": f"{hm(hours[0])}–{hm(hours[1])}" if hours else _("выходной"),
            "off": not hours,
            "note": cap(breaks_text(day_breaks)) if day_breaks else None,
        })
        i = j + 1
    return rows


def schedule_lines(weekly: dict[int, tuple[int, int] | None],
                   breaks: dict[int, list[tuple[int, int]]] | None = None) -> list[str]:
    """Сжимает график: 'Пн–Пт: 10:00–20:00, перерыв 13:00–14:00', 'Сб: 11:00–18:00', 'Вс: выходной'."""
    lines = []
    for row in schedule_rows(weekly, breaks):
        text = row["hours"]
        if row["note"]:
            text += ", " + row["note"][:1].lower() + row["note"][1:]
        lines.append(f"{row['days']}: {text}")
    return lines


# ── телефон и имя ────────────────────────────────────────────────────────

def normalize_phone(raw: str) -> str | None:
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 11 and digits[0] == "8":
        digits = "7" + digits[1:]
    elif len(digits) == 10 and digits[0] == "9":
        digits = "7" + digits
    if not 10 <= len(digits) <= 15:
        return None
    if len(digits) == 11 and digits[0] == "7":
        return f"+7 {digits[1:4]} {digits[4:7]}-{digits[7:9]}-{digits[9:11]}"
    return "+" + digits


def client_key(name: str, phone: str) -> str:
    """Один человек в списке клиентов: по телефону, а если его нет — по имени."""
    digits = re.sub(r"\D", "", phone)
    return f"p{digits}" if digits else f"n{name.lower()}"


def clean_name(raw: str) -> str | None:
    name = " ".join((raw or "").split())
    if not 2 <= len(name) <= 40 or name.startswith("/"):
        return None
    if not re.search(r"[A-Za-zА-Яа-яЁё]", name):
        return None
    return name
