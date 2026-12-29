"""Лист ожидания и «горящее окошко».

Клиент ждёт время в занятый день. Кто-то отменил — бот сразу пишет всем, кто ждал этот день;
кто первый нажал на время, тот и записан. Отметка offered не даёт написать об одном и том же дважды:
она снимается, когда день снова полностью занят, и тогда о следующей отмене бот напишет опять.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date

from aiogram import Bot

from . import keyboards as K
from . import texts as T
from .config import Settings
from .db import Database, Wait
from .salon import Combo, Salon
from .schedule import schedule_for
from .slots import available_starts, can_free_up
from .ui import safe_send, speaking_to, today
from .utils import now_local

MAX_WAITS = 3        # столько дней сразу ждёт один клиент у одного мастера
MAX_TIMES = 6        # столько кнопок со временем в сообщении
LOUD = range(9, 22)  # ночью сообщение приходит без звука: ждать до утра нельзя, время займут


class CannotWait(Exception):
    """reason: free — свободное время есть, closed — ждать нечего, many — уже ждёт слишком много дней."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


async def join(db: Database, settings: Settings, salon: Salon, *, user_id: int, username: str | None,
               combo: Combo, d: date, name: str, phone: str) -> None:
    if not salon.can_book:
        raise CannotWait("closed")
    if await available_starts(db, settings, salon, combo, d, user_id):
        raise CannotWait("free")
    if not can_free_up(settings, await schedule_for(db, settings, salon, user_id), combo, d):
        raise CannotWait("closed")
    others = [w for w in await db.waits_of_user(user_id, settings.salon_id, today(settings).isoformat())
              if w.day != d.isoformat()]
    if len(others) >= MAX_WAITS:
        raise CannotWait("many")
    await db.add_wait(salon_id=settings.salon_id, user_id=user_id, username=username, name=name, phone=phone,
                      day=d.isoformat(), services=combo.id)


async def options(db: Database, settings: Settings, salon: Salon, w: Wait) -> tuple[Combo | None, list[int]]:
    """Что клиент хотел и какое время ему сейчас подходит. Combo нет — мастер убрал эту услугу."""
    ids = w.services.split(",")
    combo = salon.combo(ids)
    if combo is None or len(combo.services) != len(ids):
        return None, []
    if not salon.is_open or w.day < today(settings).isoformat():
        return combo, []
    return combo, await available_starts(db, settings, salon, combo, date.fromisoformat(w.day), w.user_id)


async def offer(bot: Bot, db: Database, settings: Settings, salon: Salon, waits: Iterable[Wait],
                skip_user: int = 0) -> int:
    """Пишет тем, для кого появилось время. skip_user — тот, кто сам его и освободил."""
    told = 0
    for w in waits:
        combo, starts = await options(db, settings, salon, w)
        if not await db.set_offered(w.id, bool(starts)) or not starts or w.user_id == skip_user:
            continue
        async with speaking_to(db, w.user_id):
            sent = await safe_send(bot, w.user_id, T.hot_offer(w, combo.title, today(settings)),
                                   K.hot_kb(w.id, starts[:MAX_TIMES]), silent=now_local(settings.tz).hour not in LOUD)
        told += sent is not None
    return told


async def offer_day(bot: Bot, db: Database, settings: Settings, salon: Salon, day: str, skip_user: int = 0) -> int:
    """Время в этот день освободилось: сколько человек получили сообщение."""
    return await offer(bot, db, settings, salon, await db.waits_of_salon(settings.salon_id, day, day), skip_user)
