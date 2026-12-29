"""Чья запись открыта у человека: аккаунт мастера или салон из bot/salon.py.

Каждый мастер работает в одном и том же боте, но видит только своё. Для этого у аккаунта — свои
Settings и свой Salon: в настройках места admin_ids состоит из одного человека (хозяина аккаунта),
демо выключено, salon_id указывает, чьи записи читать из базы. Весь остальной код работает с ними
так же, как с ботом, сделанным для одного мастера.

Клиент попадает к мастеру по его ссылке (t.me/<бот>?startapp=<код> или ?start=<код>), выбор запоминается в users.salon_id.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone

from .config import Settings
from .db import Account, Booking, Database
from .salon import NOWHERE, SALON, Salon, Service
from .schedule import owner_for
from .timezones import resolve_tz


def is_open(base: Settings, account: Account, now: datetime | None = None) -> bool:
    """Идёт пробный период или подписка. Кабинет владельца бота открыт всегда."""
    if account.is_away:   # заявки некому увидеть
        return False
    now = now or datetime.now(timezone.utc)
    return base.is_admin(account.user_id) or datetime.fromisoformat(account.paid_until) > now


def salon_of(base: Settings, account: Account, services: list[dict]) -> Salon:
    return Salon(
        id=account.id, name=account.name, master=account.master, tagline=account.tagline,
        address=account.address, directions=account.directions, latitude=None, longitude=None,
        phone=account.phone, telegram=account.telegram, instagram=account.instagram,
        schedule={},   # часы работы аккаунта целиком лежат в базе (work_hours)
        services=tuple(
            Service(str(s["id"]), s["title"], s["price"], s["duration"], "tag", s["description"],
                    repeat_days=s["repeat_days"], currency=account.currency)
            for s in services
        ),
        currency=account.currency, is_open=is_open(base, account),
    )


async def open_account(db: Database, settings: Settings, account: Account,
                       own_salon_id: int = 0) -> tuple[Settings, Salon]:
    """Настройки и салон аккаунта мастера."""
    base = settings.root
    place = replace(
        base, base=base, salon_id=account.id, own_salon_id=own_salon_id, currency=account.currency,
        admin_ids=frozenset() if account.is_away else frozenset({account.user_id}), demo_mode=False, demo_seed=False,
    )
    place = replace(place, tz=await resolve_tz(db, base, owner_for(place, account.user_id)))
    return place, salon_of(base, account, await db.services(account.id))


async def _open_default(db: Database, settings: Settings, salon: Salon, user_id: int,
                        own_salon_id: int) -> tuple[Settings, Salon]:
    base = settings.root
    place = replace(base, base=base, own_salon_id=own_salon_id)
    if base.lobby:
        return place, NOWHERE
    return replace(place, tz=await resolve_tz(db, base, owner_for(base, user_id))), SALON if salon.id else salon


async def _for_client(db: Database, settings: Settings, salon: Salon, user_id: int) -> Salon:
    """Тот же салон глазами этого человека: если мастер его заблокировал, записаться нельзя."""
    return replace(salon, refused=not settings.is_admin(user_id) and await db.is_blocked(salon.id, user_id))


async def place_for(db: Database, settings: Settings, salon: Salon, user_id: int) -> tuple[Settings, Salon]:
    """Настройки и салон, которые сейчас открыты у этого человека."""
    base = settings.root
    own = await db.account_of(user_id) if base.accounts else None   # из нескольких — последний открытый
    own_id = own.id if own else 0
    salon_id = await db.get_place(user_id) if base.accounts else 0
    if not salon_id and base.lobby:   # своего салона у бота нет: мастеру открываем его кабинет
        salon_id = own_id
    if salon_id:
        account = own if own_id == salon_id else await db.account(salon_id)
        if account is not None:
            place, opened = await open_account(db, settings, account, account.id if account.user_id == user_id else own_id)
            return place, await _for_client(db, place, opened, user_id)
    return await _open_default(db, settings, salon, user_id, own_id)


async def place_of(db: Database, settings: Settings, salon: Salon, booking: Booking) -> tuple[Settings, Salon]:
    """Настройки и салон этой записи.

    Кнопки под старыми сообщениями работают, даже если человек уже открыл другого мастера, — поэтому
    всё, что касается конкретной записи, берём из неё, а не из того, что открыто сейчас.
    """
    if booking.salon_id == settings.salon_id:
        return settings, salon
    if not booking.salon_id:
        return await _open_default(db, settings, salon, booking.user_id, settings.own_salon_id)
    account = await db.account(booking.salon_id)
    if account is None:
        raise LookupError(f"no account {booking.salon_id} for booking {booking.id}")
    own = settings.own_salon_id
    if own and own != account.id and account.user_id == (await db.account(own)).user_id:   # другой свой кабинет
        own = account.id
    return await open_account(db, settings, account, own)


async def follow(db: Database, settings: Settings, salon: Salon, booking: Booking) -> tuple[Settings, Salon]:
    """Клиент нажал кнопку под сообщением о записи: открываем того мастера, к которому эта запись."""
    if booking.salon_id != settings.salon_id:
        await db.set_place(booking.user_id, booking.salon_id)
    place, opened = await place_of(db, settings, salon, booking)
    return place, await _for_client(db, place, opened, booking.user_id)
