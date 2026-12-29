"""Данные мастера: услуги, цены, график, адрес, контакты.

Это демо-данные. Чтобы сделать отдельного бота под одного мастера, достаточно поменять этот файл.
Мастера, которые создали аккаунт в мини-приложении, хранятся в базе (см. bot/places.py).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Service:
    id: str           # латиница, до 20 символов — уходит в callback_data
    title: str
    price: int
    duration: int     # минуты
    icon: str         # имя эмодзи из bot.emoji.E
    description: str = ""
    emoji: str = ""   # обычный эмодзи для мини-приложения; по умолчанию — запасной вариант премиум-иконки
    repeat_days: int = 0  # через сколько дней после визита напомнить «пора снова»; 0 — не напоминать
    currency: str = "RUB"


@dataclass(frozen=True)
class Salon:
    name: str
    master: str
    tagline: str
    address: str
    directions: str
    latitude: float | None
    longitude: float | None
    phone: str
    telegram: str | None
    instagram: str | None
    # 0 = понедельник ... 6 = воскресенье; None — выходной. Время "ЧЧ:ММ".
    schedule: dict[int, tuple[str, str] | None]
    services: tuple[Service, ...] = field(default_factory=tuple)
    id: int = 0               # 0 — этот файл, иначе аккаунт мастера (masters.id)
    currency: str = "RUB"
    is_open: bool = True      # False — подписка закончилась, новые записи не принимаются
    refused: bool = False     # мастер заблокировал того, кто открыл бота: этому человеку записаться нельзя

    @property
    def can_book(self) -> bool:
        """Может ли записаться тот, кто сейчас открыл бота."""
        return self.is_open and not self.refused

    def service(self, service_id: str) -> Service | None:
        return next((s for s in self.services if s.id == service_id), None)

    def combo(self, ids) -> Combo | None:
        """Набор выбранных услуг (в порядке прайса). None, если ничего не выбрано."""
        wanted = set(ids)
        chosen = tuple(s for s in self.services if s.id in wanted)
        return Combo(chosen) if chosen else None


@dataclass(frozen=True)
class Combo:
    """Одна или несколько услуг за один визит: цена и длительность складываются."""

    services: tuple[Service, ...]

    @property
    def id(self) -> str:
        return ",".join(s.id for s in self.services)

    @property
    def ids(self) -> list[str]:
        return [s.id for s in self.services]

    @property
    def title(self) -> str:
        return " + ".join(s.title for s in self.services)

    @property
    def price(self) -> int:
        return sum(s.price for s in self.services)

    @property
    def duration(self) -> int:
        return sum(s.duration for s in self.services)

    @property
    def currency(self) -> str:
        return self.services[0].currency

    @property
    def icon(self) -> str:
        return self.services[0].icon if len(self.services) == 1 else "tag"

    @property
    def repeat_days(self) -> int:
        """Когда звать клиента снова: по услуге, которую обновлять раньше всех; 0 — не звать."""
        return min((s.repeat_days for s in self.services if s.repeat_days > 0), default=0)


# Когда не открыт ни один мастер: услуг нет, записаться нельзя
NOWHERE = Salon(name="", master="", tagline="", address="", directions="", latitude=None, longitude=None,
                phone="", telegram=None, instagram=None, schedule={}, is_open=False)

SALON = Salon(
    name="Nail & Brow Studio",
    master="Анна",
    tagline="маникюр, педикюр и брови",
    address="г. Москва, ул. Примерная, д. 1, офис 12",
    directions="Вход со двора, второй этаж. Домофон 12.",
    latitude=55.757718,
    longitude=37.615075,
    phone="+7 900 000-00-00",
    telegram=None,             # ник мастера без @, например "anna_nails"
    instagram=None,            # ник в Instagram без @, например "anna.nails"
    schedule={
        0: ("10:00", "20:00"),
        1: ("10:00", "20:00"),
        2: ("10:00", "20:00"),
        3: ("10:00", "20:00"),
        4: ("10:00", "20:00"),
        5: ("11:00", "18:00"),
        6: None,
    },
    services=(
        # repeat_days — через сколько дней бот напомнит «пора снова к мастеру»
        Service("mani", "Маникюр без покрытия", 1200, 60, "brush",
                "Обработка кутикулы, форма, уход.", repeat_days=21),
        Service("mani_gel", "Маникюр + гель-лак", 2200, 120, "paint",
                "Снятие, маникюр, покрытие в один тон.", repeat_days=21),
        Service("extension", "Наращивание ногтей", 3500, 180, "diamond",
                "Любая длина и форма, покрытие включено.", repeat_days=21),
        Service("pedi", "Педикюр с покрытием", 2800, 120, "star",
                "Аппаратный педикюр + гель-лак.", emoji="🦶", repeat_days=28),
        Service("brows", "Коррекция и окрашивание бровей", 1500, 60, "eye",
                "Подбор формы, коррекция, окрашивание.", repeat_days=28),
        Service("brow_lami", "Ламинирование бровей", 2500, 90, "star_filled",
                "Долговременная укладка, держится 4–6 недель.", emoji="✨", repeat_days=42),
    ),
)
