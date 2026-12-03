"""Время, слоты и форматирование."""

from __future__ import annotations

import html
import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo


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


def day_hours_text(hours: tuple[int, int] | None, breaks=()) -> str:
    """'10:00–20:00, перерыв 13:00–14:00' / 'выходной'."""
    if not hours:
        return "выходной"
    text = f"{hm(hours[0])}–{hm(hours[1])}"
    if breaks:
        text += (", перерыв " if len(breaks) == 1 else ", перерывы ") + fmt_ranges(breaks)
    return text


def schedule_lines(weekly: dict[int, tuple[int, int] | None],
                   breaks: dict[int, list[tuple[int, int]]] | None = None) -> list[str]:
    """Сжимает график: 'Пн–Пт: 10:00–20:00, перерыв 13:00–14:00', 'Сб: 11:00–18:00', 'Вс: выходной'."""
    breaks = breaks or {}
    texts = [day_hours_text(weekly.get(wd), breaks.get(wd, ())) for wd in range(7)]
    lines: list[str] = []
    i = 0
    while i < 7:
        j = i
        while j + 1 < 7 and texts[j + 1] == texts[i]:
            j += 1
        label = WEEKDAYS_SHORT[i].capitalize()
        if j > i:
            label += "–" + WEEKDAYS_SHORT[j].capitalize()
        lines.append(f"{label}: {texts[i]}")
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
