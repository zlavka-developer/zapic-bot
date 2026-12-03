"""Время, слоты и форматирование."""

from __future__ import annotations

import html
import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .salon import Salon

WEEKDAYS_SHORT = ("пн", "вт", "ср", "чт", "пт", "сб", "вс")
WEEKDAYS_FULL = ("понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье")
MONTHS_GEN = ("января", "февраля", "марта", "апреля", "мая", "июня", "июля",
              "августа", "сентября", "октября", "ноября", "декабря")
MONTHS_SHORT = ("янв", "фев", "мар", "апр", "мая", "июн", "июл", "авг", "сен", "окт", "ноя", "дек")

NBSP = " "


# ── время ────────────────────────────────────────────────────────────────

def now_local(tz: ZoneInfo) -> datetime:
    return datetime.now(tz)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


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


# ── слоты ────────────────────────────────────────────────────────────────

def working_hours(salon: Salon, d: date) -> tuple[int, int] | None:
    hours = salon.schedule.get(d.weekday())
    if not hours:
        return None
    return parse_hm(hours[0]), parse_hm(hours[1])


def overlaps(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
    return a_start < b_end and b_start < a_end


def free_starts(
    salon: Salon,
    d: date,
    duration: int,
    busy: list[tuple[int, int]],
    now: datetime,
    step: int = 30,
    lead_minutes: int = 60,
) -> list[int]:
    """Свободные времена начала для услуги длительностью `duration` минут.

    Учитывает график, занятые интервалы и минимальный запас времени до визита.
    """
    hours = working_hours(salon, d)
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


def free_windows(salon: Salon, d: date, busy: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Свободные промежутки рабочего дня (для расписания мастера)."""
    hours = working_hours(salon, d)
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


# ── форматирование ───────────────────────────────────────────────────────

def esc(value: object) -> str:
    return html.escape(str(value), quote=False)


def fmt_price(value: int) -> str:
    return f"{value:,}".replace(",", NBSP) + f"{NBSP}₽"


def fmt_duration(minutes: int) -> str:
    h, m = divmod(minutes, 60)
    if h and m:
        return f"{h}{NBSP}ч {m}{NBSP}мин"
    if h:
        return f"{h}{NBSP}ч"
    return f"{m}{NBSP}мин"


def fmt_date(d: date | str, today: date | None = None) -> str:
    """'пн, 8 декабря' или 'сегодня, 8 декабря'."""
    d = date.fromisoformat(d) if isinstance(d, str) else d
    prefix = WEEKDAYS_SHORT[d.weekday()]
    if today is not None:
        if d == today:
            prefix = "сегодня"
        elif d == today + timedelta(days=1):
            prefix = "завтра"
    return f"{prefix}, {d.day}{NBSP}{MONTHS_GEN[d.month - 1]}"


def fmt_date_short(d: date | str) -> str:
    """'8 дек'."""
    d = date.fromisoformat(d) if isinstance(d, str) else d
    return f"{d.day}{NBSP}{MONTHS_SHORT[d.month - 1]}"


def day_button_label(d: date, today: date) -> str:
    if d == today:
        return f"Сегодня, {d.day} {MONTHS_SHORT[d.month - 1]}"
    if d == today + timedelta(days=1):
        return f"Завтра, {d.day} {MONTHS_SHORT[d.month - 1]}"
    return f"{WEEKDAYS_SHORT[d.weekday()].capitalize()}, {d.day} {MONTHS_SHORT[d.month - 1]}"


def plural(n: int, one: str, few: str, many: str) -> str:
    n100 = abs(n) % 100
    n10 = n100 % 10
    if 10 < n100 < 20:
        word = many
    elif n10 == 1:
        word = one
    elif 2 <= n10 <= 4:
        word = few
    else:
        word = many
    return f"{n} {word}"


def schedule_lines(salon: Salon) -> list[str]:
    """Сжимает график: 'Пн–Пт: 10:00–20:00', 'Сб: 11:00–18:00', 'Вс: выходной'."""
    lines: list[str] = []
    days = list(range(7))
    i = 0
    while i < 7:
        j = i
        while j + 1 < 7 and salon.schedule.get(days[j + 1]) == salon.schedule.get(days[i]):
            j += 1
        label = WEEKDAYS_SHORT[i].capitalize()
        if j > i:
            label += "–" + WEEKDAYS_SHORT[j].capitalize()
        hours = salon.schedule.get(i)
        lines.append(f"{label}: {hours[0]}–{hours[1]}" if hours else f"{label}: выходной")
        i = j + 1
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


def clean_name(raw: str) -> str | None:
    name = " ".join((raw or "").split())
    if not 2 <= len(name) <= 40 or name.startswith("/"):
        return None
    if not re.search(r"[A-Za-zА-Яа-яЁё]", name):
        return None
    return name
