"""Данные мастера: услуги, цены, график, адрес, контакты.

Это демо-данные. Чтобы адаптировать бота под реального мастера, достаточно поменять этот файл.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Service:
    id: str           # латиница, до 20 символов — уходит в callback_data
    title: str
    price: int        # ₽
    duration: int     # минуты
    icon: str         # имя эмодзи из bot.emoji.E
    description: str = ""


@dataclass(frozen=True)
class Salon:
    name: str
    master: str
    tagline: str
    address: str
    directions: str
    latitude: float
    longitude: float
    phone: str
    telegram: str | None
    instagram: str | None
    # 0 = понедельник ... 6 = воскресенье; None — выходной. Время "ЧЧ:ММ".
    schedule: dict[int, tuple[str, str] | None]
    services: tuple[Service, ...] = field(default_factory=tuple)

    def service(self, service_id: str) -> Service | None:
        return next((s for s in self.services if s.id == service_id), None)

    def combo(self, ids) -> Combo | None:
        """Набор выбранных услуг (в порядке прайса). None, если ничего не выбрано."""
        wanted = set(ids)
        chosen = tuple(s for s in self.services if s.id in wanted)
        return Combo(chosen) if chosen else None

    @property
    def longest_day(self) -> int:
        """Самый длинный рабочий день в минутах — больше услуг за визит не поместится."""
        def minutes(hm: str) -> int:
            h, m = hm.split(":")
            return int(h) * 60 + int(m)
        return max((minutes(h[1]) - minutes(h[0]) for h in self.schedule.values() if h), default=0)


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
    def icon(self) -> str:
        return self.services[0].icon if len(self.services) == 1 else "brush"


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
        Service("mani", "Маникюр без покрытия", 1200, 60, "brush",
                "Обработка кутикулы, форма, уход."),
        Service("mani_gel", "Маникюр + гель-лак", 2200, 120, "paint",
                "Снятие, маникюр, покрытие в один тон."),
        Service("extension", "Наращивание ногтей", 3500, 180, "diamond",
                "Любая длина и форма, покрытие включено."),
        Service("pedi", "Педикюр с покрытием", 2800, 120, "star",
                "Аппаратный педикюр + гель-лак."),
        Service("brows", "Коррекция и окрашивание бровей", 1500, 60, "eye",
                "Подбор формы, коррекция, окрашивание."),
        Service("brow_lami", "Ламинирование бровей", 2500, 90, "star_filled",
                "Долговременная укладка, держится 4–6 недель."),
    ),
)
