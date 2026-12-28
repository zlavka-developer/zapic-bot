"""Роли: человек пользуется ботом как клиент или как мастер — меню и функции у них разные.

В демо роль выбирают при первом запуске и меняют в любой момент. В обычном режиме мастер —
только тот, кто указан в ADMIN_IDS (он тоже может посмотреть бота глазами клиента).
"""

from __future__ import annotations

from .config import Settings
from .db import Database

CLIENT = "client"
MASTER = "master"
ROLES = (CLIENT, MASTER)


def can_be_master(settings: Settings, user_id: int) -> bool:
    return settings.can_open_panel(user_id)


async def resolve_role(db: Database, settings: Settings, user_id: int) -> str | None:
    """Текущая роль. None — ещё не выбрана (только в демо: бот спросит при старте)."""
    role = await db.get_role(user_id)
    if role == MASTER and not can_be_master(settings, user_id):
        return CLIENT
    if role in ROLES:
        return role
    if settings.demo_mode:
        return None
    return MASTER if can_be_master(settings, user_id) else CLIENT


async def switch_role(db: Database, settings: Settings, user_id: int, role: str) -> bool:
    """Запоминает роль. False — мастером этому человеку быть нельзя."""
    if role not in ROLES or (role == MASTER and not can_be_master(settings, user_id)):
        return False
    await db.set_role(user_id, role)
    return True
