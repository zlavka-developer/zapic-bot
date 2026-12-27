"""Часовой пояс салона: в нём заданы часы работы, «сегодня» и время напоминаний.

Его меняет мастер в настройках. В демо у каждого тестера свой (как и копия графика),
по умолчанию — пояс мастера, а если мастер его не менял — TIMEZONE из окружения.
"""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .config import Settings
from .db import Database
from .i18n import _
from .schedule import MASTER, is_sandbox

# (IANA-идентификатор, город) — список для выбора; города переводятся через каталоги
TIMEZONES: tuple[tuple[str, str], ...] = (
    ("America/Los_Angeles", "Лос-Анджелес"),
    ("America/New_York", "Нью-Йорк"),
    ("Europe/London", "Лондон"),
    ("Europe/Berlin", "Берлин"),
    ("Europe/Warsaw", "Варшава"),
    ("Europe/Kaliningrad", "Калининград"),
    ("Europe/Kyiv", "Киев"),
    ("Europe/Chisinau", "Кишинёв"),
    ("Asia/Nicosia", "Никосия"),
    ("Asia/Jerusalem", "Тель-Авив"),
    ("Europe/Minsk", "Минск"),
    ("Europe/Moscow", "Москва"),
    ("Europe/Istanbul", "Стамбул"),
    ("Europe/Samara", "Самара"),
    ("Asia/Tbilisi", "Тбилиси"),
    ("Asia/Yerevan", "Ереван"),
    ("Asia/Baku", "Баку"),
    ("Asia/Dubai", "Дубай"),
    ("Asia/Yekaterinburg", "Екатеринбург"),
    ("Asia/Tashkent", "Ташкент"),
    ("Asia/Almaty", "Алматы"),
    ("Asia/Omsk", "Омск"),
    ("Asia/Novosibirsk", "Новосибирск"),
    ("Asia/Krasnoyarsk", "Красноярск"),
    ("Asia/Irkutsk", "Иркутск"),
    ("Asia/Yakutsk", "Якутск"),
    ("Asia/Vladivostok", "Владивосток"),
    ("Asia/Magadan", "Магадан"),
    ("Asia/Kamchatka", "Камчатка"),
)
CITY = dict(TIMEZONES)
ALIASES = {"Europe/Kiev": "Europe/Kyiv"}


def zone(tz_id: str | None) -> ZoneInfo | None:
    if not tz_id:
        return None
    try:
        return ZoneInfo(tz_id)
    except (ZoneInfoNotFoundError, ValueError):
        return None


def utc_offset_minutes(tz: ZoneInfo, at: datetime | None = None) -> int:
    at = at or datetime.now(timezone.utc)
    return int(at.astimezone(tz).utcoffset().total_seconds() // 60)


def utc_offset_text(tz: ZoneInfo, at: datetime | None = None) -> str:
    """'UTC+3', 'UTC+5:30', 'UTC−5', 'UTC'."""
    m = utc_offset_minutes(tz, at)
    if not m:
        return "UTC"
    sign = "+" if m > 0 else "−"
    h, rest = divmod(abs(m), 60)
    return f"UTC{sign}{h}" + (f":{rest:02d}" if rest else "")


def city(tz_id: str) -> str:
    key = ALIASES.get(tz_id, tz_id)
    return _(CITY[key]) if key in CITY else key.split("/")[-1].replace("_", " ")


def tz_label(tz: ZoneInfo, at: datetime | None = None) -> str:
    """'Москва · UTC+3'."""
    return f"{city(tz.key)} · {utc_offset_text(tz, at)}"


def options(at: datetime | None = None) -> list[tuple[str, str]]:
    """Пояса для выбора, от запада к востоку: [(id, 'Москва · UTC+3'), ...]."""
    zones = [(tz_id, z) for tz_id, _city in TIMEZONES if (z := zone(tz_id))]
    zones.sort(key=lambda x: (utc_offset_minutes(x[1], at), city(x[0])))
    return [(tz_id, tz_label(z, at)) for tz_id, z in zones]


async def resolve_tz(db: Database, settings: Settings, owner: int) -> ZoneInfo:
    """Пояс владельца графика: его выбор → (для демо-копии) выбор мастера → TIMEZONE из окружения."""
    for o in ([owner, MASTER] if is_sandbox(owner) else [owner]):
        if z := zone(await db.get_tz(o)):
            return z
    return settings.tz
