"""Настройки бота из переменных окружения (или файла .env)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo


def load_dotenv(path: str | os.PathLike = ".env") -> None:
    """Минимальный загрузчик .env: KEY=VALUE, комментарии через #."""
    p = Path(path)
    if not p.is_file():
        return
    for raw in p.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key.strip(), value)


def _bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on", "да"}


def _int(name: str, default: int) -> int:
    value = os.getenv(name)
    return int(value) if value and value.strip() else default


@dataclass(frozen=True)
class Settings:
    bot_token: str
    admin_ids: frozenset[int]
    demo_mode: bool = True
    demo_seed: bool = True
    premium_emoji: bool = True
    setup_bot_profile: bool = True
    tz: ZoneInfo = ZoneInfo("Europe/Moscow")
    db_path: str = "data/bot.db"
    booking_days: int = 14
    slot_step: int = 30
    min_lead_minutes: int = 60
    max_active_per_user: int = 3
    remind_before_hours: int = 24

    def is_admin(self, user_id: int) -> bool:
        return user_id in self.admin_ids

    def can_open_panel(self, user_id: int) -> bool:
        return self.demo_mode or self.is_admin(user_id)


def get_settings() -> Settings:
    load_dotenv()
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit("Не задан BOT_TOKEN. Скопируйте .env.example в .env и вставьте токен от @BotFather.")
    admins = frozenset(
        int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x.lstrip("-").isdigit()
    )
    return Settings(
        bot_token=token,
        admin_ids=admins,
        demo_mode=_bool("DEMO_MODE", True),
        demo_seed=_bool("DEMO_SEED", True),
        premium_emoji=_bool("PREMIUM_EMOJI", True),
        setup_bot_profile=_bool("SETUP_BOT_PROFILE", True),
        tz=ZoneInfo(os.getenv("TIMEZONE", "Europe/Moscow")),
        db_path=os.getenv("DB_PATH", "data/bot.db"),
        booking_days=_int("BOOKING_DAYS", 14),
        slot_step=_int("SLOT_STEP_MINUTES", 30),
        min_lead_minutes=_int("MIN_LEAD_MINUTES", 60),
        max_active_per_user=_int("MAX_ACTIVE_PER_USER", 3),
        remind_before_hours=_int("REMIND_BEFORE_HOURS", 24),
    )
