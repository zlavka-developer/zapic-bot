"""Настройки бота из переменных окружения (или файла .env)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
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
    remind_soon_minutes: int = 120      # второе напоминание за 2 часа до визита; 0 — не слать
    review_after_hours: int = 2         # через сколько часов после визита попросить отзыв; 0 — не просить
    return_reminders: bool = True       # «Пора снова к мастеру» через срок из salon.py (repeat_days)
    # Кабинет мастера (Telegram Mini App): веб-сервер в том же процессе и его публичный https-адрес
    web_enabled: bool = True
    web_port: int = 8080
    webapp_url: str | None = None
    # Аккаунты мастеров: каждый сам создаёт свой кабинет в мини-приложении и получает свою ссылку
    accounts: bool = False
    main_salon: bool = True             # у бота есть и свой салон (bot/salon.py); False — только аккаунты мастеров
    trial_days: int = 14                # сколько дней бесплатно
    subscription_price: str = "15 €"    # цена за 30 дней — показывается мастеру
    subscription_stars: int = 0         # оплата в Telegram Stars; 0 — выключена, продлевает владелец бота
    subscription_stars_later: int = 0   # цена после акции: больше нынешней — мастер видит, что сейчас стартовая
    backup_password: str = field(default="", repr=False)   # пароль ночной копии данных; пусто — копий нет
    support_chat: int = 0               # группа, куда приходят вопросы в поддержку; 0 — в личку владельцу
    support_topic: int = 0              # тема в этой группе; 0 — общий чат
    # Чья запись открыта. Заполняет bot/places.py: у аккаунта мастера свои настройки, где он — единственный мастер
    salon_id: int = 0                   # 0 — салон из bot/salon.py
    own_salon_id: int = 0               # свой аккаунт человека, который сейчас пользуется ботом
    currency: str = "RUB"
    base: Settings | None = None        # настройки самого бота

    @property
    def root(self) -> Settings:
        """Настройки бота, а не отдельного мастера: в них admin_ids — владелец бота."""
        return self.base or self

    @property
    def lobby(self) -> bool:
        """Никакой мастер не открыт: человек пришёл без ссылки в бота, где есть только аккаунты мастеров."""
        return not self.main_salon and not self.salon_id

    def is_admin(self, user_id: int) -> bool:
        return user_id in self.admin_ids

    def can_open_panel(self, user_id: int) -> bool:
        return not self.lobby and (self.demo_mode or self.is_admin(user_id))

    def webapp_link(self, role: str | None = None) -> str | None:
        """Адрес мини-приложения. role — в каком режиме его открыть: client или master."""
        if not self.webapp_url or not role:
            return self.webapp_url
        return f"{self.webapp_url}{'&' if '?' in self.webapp_url else '?'}role={role}"

    def booking_link(self, booking_id: int = 0) -> str | None:
        """Мини-приложение на записи. booking_id — к тому же мастеру и на те же услуги, что в этой записи."""
        link = self.webapp_link("client")
        return f"{link}&again={booking_id}" if link and booking_id else link

    def chat_link(self, role: str, chat_id: int) -> str | None:
        """Мини-приложение на переписке. role — кто её откроет: client или master."""
        link = self.webapp_link(role)
        return f"{link}&chat={chat_id}" if link else None

    def signup_link(self) -> str | None:
        """Адрес мини-приложения сразу на создании своего кабинета."""
        if not self.webapp_url or not self.accounts:
            return None
        return f"{self.webapp_url}{'&' if '?' in self.webapp_url else '?'}new=1"

    def enter_link(self) -> str | None:
        """Адрес мини-приложения сразу на вводе ключа от кабинета."""
        if not self.webapp_url or not self.accounts:
            return None
        return f"{self.webapp_url}{'&' if '?' in self.webapp_url else '?'}enter=1"

    def support_link(self) -> str | None:
        """Адрес мини-приложения сразу на переписке с поддержкой."""
        return f"{self.webapp_url}{'&' if '?' in self.webapp_url else '?'}support=1" if self.webapp_url else None

    def terms_link(self) -> str | None:
        """Условия и конфиденциальность: обычная страница, откроется и без Telegram."""
        return f"{self.webapp_url.split('?')[0].rstrip('/')}/terms" if self.webapp_url else None

    def subscription_link(self) -> str | None:
        """Адрес мини-приложения сразу на подписке в своём кабинете."""
        return f"{self.webapp_url}{'&' if '?' in self.webapp_url else '?'}sub=1" if self.webapp_url else None


def _webapp_url() -> str | None:
    """Адрес кабинета: WEBAPP_URL или домен, который Railway выдал сервису."""
    url = os.getenv("WEBAPP_URL", "").strip()
    if not url and os.getenv("RAILWAY_PUBLIC_DOMAIN", "").strip():
        url = "https://" + os.environ["RAILWAY_PUBLIC_DOMAIN"].strip()
    url = url.rstrip("/")
    return url if url.startswith("https://") else None  # Telegram открывает Mini App только по https


def get_settings() -> Settings:
    load_dotenv()
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit("Не задан BOT_TOKEN. Скопируйте .env.example в .env и вставьте токен от @BotFather.")
    admins = frozenset(
        int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x.lstrip("-").isdigit()
    )
    demo = _bool("DEMO_MODE", True)
    accounts = _bool("MASTER_ACCOUNTS", demo)
    return Settings(
        bot_token=token,
        admin_ids=admins,
        demo_mode=demo,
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
        remind_soon_minutes=_int("REMIND_SOON_MINUTES", 120),
        review_after_hours=_int("REVIEW_AFTER_HOURS", 2),
        return_reminders=_bool("RETURN_REMINDERS", True),
        web_enabled=_bool("WEB_ENABLED", True),
        web_port=_int("PORT", 8080),
        webapp_url=_webapp_url(),
        accounts=accounts,
        main_salon=not accounts or _bool("MAIN_SALON", demo),
        trial_days=_int("TRIAL_DAYS", 14),
        subscription_price=os.getenv("SUBSCRIPTION_PRICE", "").strip() or "15 €",
        subscription_stars=_int("SUBSCRIPTION_STARS", 0),
        subscription_stars_later=_int("SUBSCRIPTION_STARS_LATER", 0),
        backup_password=os.getenv("BACKUP_PASSWORD", "").strip(),
        support_chat=_int("SUPPORT_CHAT", 0),
        support_topic=_int("SUPPORT_TOPIC", 0),
    )
