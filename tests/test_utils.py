from datetime import date, datetime
from zoneinfo import ZoneInfo

from bot.salon import SALON
from bot.schedule import default_weekly
from bot.utils import (
    clean_name,
    fmt_duration,
    fmt_price,
    free_starts,
    free_windows,
    normalize_phone,
    plural,
    schedule_lines,
)

TZ = ZoneInfo("Europe/Moscow")
MONDAY = date(2026, 12, 7)
SUNDAY = date(2026, 12, 13)
WEEKLY = default_weekly(SALON)
MON_HOURS = WEEKLY[0]


def test_free_starts_respects_hours_and_busy():
    now = datetime(2026, 12, 6, 12, 0, tzinfo=TZ)
    starts = free_starts(MON_HOURS, MONDAY, 120, busy=[(12 * 60, 14 * 60)], now=now)
    assert starts[0] == 10 * 60
    assert starts[-1] == 18 * 60                      # 18:00 + 2 ч = закрытие 20:00
    for t in starts:                                  # ни один слот не пересекается с 12:00–14:00
        assert t + 120 <= 12 * 60 or t >= 14 * 60
    assert 11 * 60 not in starts and 13 * 60 not in starts


def test_free_starts_day_off_and_past():
    now = datetime(2026, 12, 6, 12, 0, tzinfo=TZ)
    assert free_starts(WEEKLY[6], SUNDAY, 60, [], now) == []
    assert free_starts(WEEKLY[1], date(2026, 12, 1), 60, [], now) == []


def test_free_starts_today_lead_time():
    now = datetime(2026, 12, 7, 13, 10, tzinfo=TZ)   # понедельник, 13:10
    starts = free_starts(MON_HOURS, MONDAY, 60, [], now, lead_minutes=60)
    assert starts[0] == 14 * 60 + 30                  # раньше 14:10 нельзя, шаг 30 мин


def test_free_windows():
    windows = free_windows(MON_HOURS, [(10 * 60, 12 * 60), (15 * 60, 16 * 60)])
    assert windows == [(12 * 60, 15 * 60), (16 * 60, 20 * 60)]


def test_formatting():
    assert fmt_price(2200) == "2 200 ₽"
    assert fmt_duration(90) == "1 ч 30 мин"
    assert fmt_duration(45) == "45 мин"
    assert plural(1, "запись", "записи", "записей") == "1 запись"
    assert plural(3, "запись", "записи", "записей") == "3 записи"
    assert plural(11, "запись", "записи", "записей") == "11 записей"
    assert schedule_lines(WEEKLY) == ["Пн–Пт: 10:00–20:00", "Сб: 11:00–18:00", "Вс: выходной"]


def test_phone_and_name():
    assert normalize_phone("89001234567") == "+7 900 123-45-67"
    assert normalize_phone("+7 (900) 123-45-67") == "+7 900 123-45-67"
    assert normalize_phone("9001234567") == "+7 900 123-45-67"
    assert normalize_phone("+375291234567") == "+375291234567"
    assert normalize_phone("123") is None
    assert clean_name("  Анна  ") == "Анна"
    assert clean_name("/start") is None
    assert clean_name("1") is None
