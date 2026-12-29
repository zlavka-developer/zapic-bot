"""Предоплата: клиент переводит деньги сразу мастеру, а бот показывает, куда, и передаёт отметки.

Через бота деньги не проходят, поэтому о переводе он знает только со слов: клиент отметил «Перевод сделан»
(sent), мастер посмотрел и нажал «Деньги пришли» (got). Мастер может подтвердить запись и без предоплаты (off).
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from .config import Settings
from .db import Booking, Database, Prepay
from .i18n import _
from .paws import now_key
from .utils import client_key

WHO = ("all", "new")                # new — кто записывается впервые или в прошлый раз не пришёл
MAX_AMOUNT = 1_000_000
OPEN = ("asked", "sent")            # перевод ещё не подтверждён
NUDGE_AFTER_HOURS = 3               # срока нет, а клиент не отметил перевод — один раз напоминаем
HOURS = (3, 6, 12, 24, 0)           # сколько ждать перевод, прежде чем отменить запись; 0 — без срока, решает мастер
USUAL_HOURS = 6
DAY = range(11, 21)                 # срок заканчивается только днём: ночью клиент не увидит предупреждение
_LINK = re.compile(r"(?:https?://)?(?:[\w-]+\.)+[a-z]{2,}/\S+", re.I)
_NUMBER = re.compile(r"[A-Z]{2}\d{2}[\dA-Z ]{10,}[\dA-Z]|\+?\d[\d ()\-]{6,}\d")


async def active(db: Database, settings: Settings) -> Prepay | None:
    found = await db.prepay(settings.salon_id) if settings.salon_id else None
    return found if found and found.active else None


async def trusted(db: Database, settings: Settings, user_id: int, phone: str) -> bool:
    """Уже был у мастера, и в последний раз пришёл."""
    now = now_key(settings)
    past = [b for b in await db.visits_of(settings.salon_id, user_id, phone) if (b.day, b.start_min) <= now]
    if past:
        return not past[0].no_show
    return bool(phone) and client_key("", phone) in await db.known_clients(settings.salon_id)


async def amount_for(db: Database, settings: Settings, user_id: int, phone: str, price: int) -> int:
    """Сколько просить у этого клиента; 0 — предоплата не нужна. Больше самой услуги не просим."""
    terms = await active(db, settings)
    if terms is None or price <= 0:
        return 0
    if terms.who != "all" and await trusted(db, settings, user_id, phone):
        return 0
    return min(terms.amount, price)


def deadline(now: datetime, start: datetime, hours: int) -> str | None:
    """До какого времени ждать перевод («2026-12-29T18:30», время мастера). None — срока нет, решает мастер.

    Не раньше утра, если срок выпал на ночь, и не позже чем за час до визита (к утреннему визиту — вечером накануне).
    """
    if not hours:
        return None
    until = (now.astimezone(timezone.utc) + timedelta(hours=hours)).astimezone(now.tzinfo).replace(second=0, microsecond=0)
    until += timedelta(minutes=-until.minute % 5)
    if until.hour not in DAY:
        until = until.replace(hour=12, minute=0) + timedelta(days=until.hour >= DAY.stop)
    last = start - timedelta(hours=1)
    if last.hour not in DAY:
        last = last.replace(hour=20, minute=0) - timedelta(days=last.hour < DAY.start)
    until = min(until, last)
    return until.strftime("%Y-%m-%dT%H:%M") if until - now >= timedelta(hours=1) else None


def warn_at(booking: Booking, until: datetime) -> datetime:
    """Когда предупредить клиента: за два часа до срока, а если срок короткий — в последнюю треть."""
    return until - min(timedelta(hours=2), (until - datetime.fromisoformat(booking.created_at)) / 3)


async def details_of(db: Database, booking: Booking) -> str:
    """Куда переводить по этой записи; пусто — переводить уже нечего."""
    if booking.prepay_state not in OPEN:
        return ""
    terms = await db.prepay(booking.salon_id)
    return terms.details if terms else ""


def split_number(details: str) -> tuple[str, str, str]:
    """(до, номер карты или телефона, после): номер в чате копируется одним нажатием. Ссылку не трогаем."""
    found = None if _LINK.search(details) else _NUMBER.search(details)
    return (details[:found.start()], found[0], details[found.end():]) if found else (details, "", "")


def link_of(details: str) -> str:
    """Ссылка на перевод, если мастер дал её вместо номера."""
    found = _LINK.search(details)
    return "https://" + re.sub(r"^https?://", "", found[0], flags=re.I) if found else ""


def to_copy(details: str) -> str:
    return split_number(details)[1] or link_of(details) or details


def parse(data: dict) -> dict:
    """Условия из запроса мастера; ValueError — текст для него."""
    who, amount, on = data.get("who"), data.get("amount"), data.get("active") is True
    if who not in WHO:
        raise ValueError(_("Выберите, с кого брать предоплату"))
    raw = data.get("details") if isinstance(data.get("details"), str) else ""
    lines = ["".join(c for c in line if c.isprintable()).strip() for line in raw.splitlines()]
    details = "\n".join([line for line in lines if line][:5])[:200]
    if isinstance(amount, bool) or not isinstance(amount, int) or not 0 < amount <= MAX_AMOUNT:
        if on:
            raise ValueError(_("Впишите сумму предоплаты"))
        amount = 0
    if on and len(details) < 4:
        raise ValueError(_("Напишите, куда переводить: номер карты, телефон или ссылку"))
    hours = data.get("hours", USUAL_HOURS)
    if isinstance(hours, bool) or hours not in HOURS:
        raise ValueError(_("Выберите, сколько ждать перевод"))
    return {"who": who, "amount": amount, "details": details, "active": on, "hours": hours}
