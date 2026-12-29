"""«Заполнить окошки»: мастер нажимает кнопку — бот зовёт на свободный день клиентов, которым уже пора прийти.

Пишем только тем, кто сам записывался через бота и приходил, и не чаще раза в неделю: иначе клиенты
заблокируют бота и перестанут получать даже напоминания.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import date, timedelta

from aiogram import Bot

from . import keyboards as K
from . import texts as T
from .config import Settings
from .db import Booking, Database
from .paws import now_key
from .salon import Combo, Salon
from .schedule import schedule_for
from .slots import available_starts
from .ui import safe_send, speaking_to, today
from .utils import now_local, utc_ago_iso

QUIET = timedelta(days=7)   # столько после приглашения человека не трогаем
USUAL_REPEAT = 28           # у услуги не указано, через сколько дней приходить снова
EARLY_DAYS = 3              # зовём чуть раньше срока
FORGOTTEN_DAYS = 365        # не был больше года — уже не зовём
PER_PLACE = 5               # на одно свободное место зовём столько человек: придут не все
MAX_INVITES = 30
MAX_TIMES = 6               # кнопок со временем в сообщении
AWAKE = range(9, 21)

_lock = asyncio.Lock()      # двойное нажатие не отправит всё дважды


@dataclass(frozen=True)
class Invite:
    last: Booking           # прошлый визит: из него услуги, имя и телефон
    combo: Combo
    starts: list[int]


@dataclass(frozen=True)
class Plan:
    invites: list[Invite]
    others: int             # остальные клиенты бота: им рано, они уже записаны или их недавно звали


def awake(settings: Settings) -> bool:
    return now_local(settings.tz).hour in AWAKE


def pick_times(starts: list[int]) -> list[int]:
    """Не больше шести кнопок, равномерно по дню."""
    if len(starts) <= MAX_TIMES:
        return starts
    return [starts[round(i * (len(starts) - 1) / (MAX_TIMES - 1))] for i in range(MAX_TIMES)]


async def plan(db: Database, settings: Settings, salon: Salon, d: date) -> Plan:
    now, muted, blocked = now_key(settings), await db.muted(), await db.blocked_clients(settings.salon_id)
    since = (today(settings) - timedelta(days=FORGOTTEN_DAYS)).isoformat()
    asked = await db.last_calls(settings.salon_id)
    quiet_after = utc_ago_iso(QUIET)
    visits: dict[int, list[Booking]] = {}
    for b in await db.telegram_visits(settings.salon_id, since):   # последние сверху
        if b.user_id not in blocked:
            visits.setdefault(b.user_id, []).append(b)
    invites, others = [], 0
    schedule = await schedule_for(db, settings, salon, 0)
    for user_id, rows in visits.items():
        done = [b for b in rows if (b.day, b.end_min) <= now and b.status == "confirmed"]
        combo = salon.combo(done[0].service_id.split(",")) if done else None
        if (combo is None or done[0].no_show or user_id in muted or asked.get(user_id, "") > quiet_after
                or any((b.day, b.end_min) > now for b in rows)
                or (d - date.fromisoformat(done[0].day)).days < (combo.repeat_days or USUAL_REPEAT) - EARLY_DAYS):
            others += 1
            continue
        starts = await available_starts(db, settings, salon, combo, d, user_id, schedule)
        if starts:
            invites.append(Invite(done[0], combo, starts))
        else:
            others += 1
    if invites:   # мест мало — зовём только тех, кому пришёл срок совсем недавно
        shortest = min(invites, key=lambda i: i.combo.duration)
        places, busy_till = 0, -1
        for start in shortest.starts:
            if start >= busy_till:
                places, busy_till = places + 1, start + shortest.combo.duration
        limit = min(MAX_INVITES, places * PER_PLACE)
        others += max(0, len(invites) - limit)
        invites = invites[:limit]
    return Plan(invites, others)


async def send(bot: Bot, db: Database, settings: Settings, salon: Salon, d: date) -> int:
    """Зовёт всех, кто в плане. Сколько человек получили сообщение."""
    told = 0
    async with _lock:
        for invite in (await plan(db, settings, salon, d)).invites:
            b = invite.last
            async with speaking_to(db, b.user_id):
                sent = await safe_send(bot, b.user_id, T.fill_offer(b, invite.combo.title, salon, d, today(settings)),
                                       K.fill_kb(settings, b.id, d, pick_times(invite.starts)))
            await db.mark(b.id, "return_asked")   # «пора снова к мастеру» отдельно уже не нужно
            if sent is not None:
                await db.add_return_call(settings.salon_id, b.user_id, "fill")
                told += 1
    return told
