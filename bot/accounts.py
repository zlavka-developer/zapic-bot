"""Аккаунты мастеров: создание кабинета, услуги, профиль, личная ссылка и подписка."""

from __future__ import annotations

import logging
import re
import secrets
import time
from datetime import datetime, timedelta, timezone

from aiogram import Bot
from aiogram.types import LabeledPrice

from . import keyboards as K
from . import texts as T
from .config import Settings
from .db import Account, Database, TooManyCabinets
from .i18n import _
from .places import is_open, open_account
from .timezones import TIMEZONES, zone
from .ui import safe_send, speaking_to
from .utils import CURRENCIES, clean_name, normalize_phone, now_local, start_dt

log = logging.getLogger(__name__)

MAX_SERVICES = 40
MAX_CABINETS = 5      # у одного человека
MAX_PRICE = 10_000_000
REPEAT_DAYS = (0, 14, 21, 28, 35, 42, 60, 90)
SUBSCRIPTION_DAYS = 30
SUBSCRIPTION_SECONDS = SUBSCRIPTION_DAYS * 24 * 3600   # у подписок в Telegram Stars срок всегда 30 дней
ASK_AGAIN = timedelta(hours=1)     # как часто мастер может просить о продлении


class AccountError(ValueError):
    """Данные не подходят; текст — для мастера."""


# мужские профессии: у мастера и его клиентов сразу чёрное оформление
MONO_CRAFTS = frozenset({"barber", "tattoo", "auto", "wash", "repair"})


def crafts() -> list[dict]:
    """Чем занимается мастер: заготовки услуг, чтобы при регистрации оставалось вписать цены."""
    table = [
        ("nails", _("Маникюр и педикюр"), [
            (_("Маникюр без покрытия"), 60, 21), (_("Маникюр + гель-лак"), 120, 21),
            (_("Наращивание ногтей"), 180, 21), (_("Педикюр с покрытием"), 120, 28)]),
        ("brows", _("Брови и ресницы"), [
            (_("Коррекция и окрашивание бровей"), 60, 28), (_("Ламинирование бровей"), 90, 42),
            (_("Наращивание ресниц"), 120, 21), (_("Ламинирование ресниц"), 90, 42)]),
        ("hair", _("Волосы"), [
            (_("Женская стрижка"), 60, 42), (_("Окрашивание в один тон"), 150, 42), (_("Укладка"), 60, 0)]),
        ("barber", _("Барбер"), [
            (_("Мужская стрижка"), 60, 28), (_("Стрижка бороды"), 30, 21), (_("Стрижка и борода"), 90, 28)]),
        ("massage", _("Массаж"), [
            (_("Общий массаж"), 60, 0), (_("Массаж спины"), 30, 0), (_("Антицеллюлитный массаж"), 60, 0)]),
        ("face", _("Косметология"), [
            (_("Чистка лица"), 90, 42), (_("Пилинг"), 60, 28), (_("Уход за лицом"), 60, 28)]),
        ("makeup", _("Макияж"), [
            (_("Дневной макияж"), 60, 0), (_("Вечерний макияж"), 90, 0), (_("Макияж и укладка"), 120, 0)]),
        ("wax", _("Депиляция"), [
            (_("Ноги полностью"), 60, 28), (_("Глубокое бикини"), 60, 28), (_("Подмышки"), 30, 21)]),
        ("tattoo", _("Тату и пирсинг"), [
            (_("Консультация и эскиз"), 30, 0), (_("Маленькая тату"), 120, 0), (_("Сеанс тату"), 240, 0),
            (_("Пирсинг"), 30, 0)]),
        ("auto", _("Автосервис"), [
            (_("Диагностика"), 60, 0), (_("Замена масла"), 60, 0), (_("Шиномонтаж"), 60, 0)]),
        ("wash", _("Мойка и детейлинг"), [
            (_("Комплексная мойка"), 60, 14), (_("Химчистка салона"), 240, 0), (_("Полировка кузова"), 240, 0)]),
        ("repair", _("Ремонт техники"), [
            (_("Диагностика"), 30, 0), (_("Замена экрана"), 60, 0), (_("Чистка компьютера"), 60, 0)]),
        ("trainer", _("Тренер"), [
            (_("Персональная тренировка"), 60, 0), (_("Пробная тренировка"), 60, 0)]),
        ("tutor", _("Репетитор"), [
            (_("Пробный урок"), 30, 0), (_("Урок"), 60, 0)]),
        ("photo", _("Фотограф"), [
            (_("Портретная съёмка"), 60, 0), (_("Семейная съёмка"), 120, 0)]),
        ("pets", _("Груминг"), [
            (_("Стрижка и мытьё"), 120, 42), (_("Мытьё и вычёсывание"), 90, 28), (_("Стрижка когтей"), 30, 28)]),
        ("psy", _("Психолог"), [
            (_("Первая встреча"), 60, 0), (_("Консультация"), 60, 0)]),
        ("other", _("Другое"), []),
    ]
    return [{"id": i, "title": title, "look": "mono" if i in MONO_CRAFTS else "",
             "services": [{"title": s, "duration": d, "repeat_days": r} for s, d, r in services]}
            for i, title, services in table]


# ── проверка данных ──────────────────────────────────────────────────────


def _text(value: object, limit: int) -> str:
    """Одна строка без переносов и невидимых символов."""
    raw = "".join(c if c.isprintable() else " " for c in str(value or ""))
    return " ".join(raw.split())[:limit]


def _int(value: object, low: int, high: int, error: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise AccountError(error)
    return value


def parse_service(data: object) -> dict:
    if not isinstance(data, dict):
        raise AccountError(_("Неверный запрос"))
    title = _text(data.get("title"), 60)
    if len(title) < 2:
        raise AccountError(_("Напишите название услуги"))
    duration = _int(data.get("duration"), 15, 12 * 60, _("Длительность — от 15 минут до 12 часов"))
    if duration % 15:
        raise AccountError(_("Длительность задаётся с шагом 15 минут"))
    repeat = data.get("repeat_days", 0)
    return {
        "title": title,
        "price": _int(data.get("price"), 0, MAX_PRICE, _("Укажите цену услуги «{title}»", title=title)),
        "duration": duration,
        "description": _text(data.get("description"), 160),
        "repeat_days": repeat if repeat in REPEAT_DAYS else 0,
    }


def _nick(value: object, pattern: str, error: str) -> str | None:
    """Ник без @ и без адреса сайта: «https://instagram.com/anna.nails/» → «anna.nails»."""
    raw = _text(value, 120)
    if not raw:
        return None
    raw = re.sub(r"^(https?://)?(www\.)?(instagram\.com|t\.me)/", "", raw, flags=re.I)
    nick = raw.split("?")[0].strip("/@ ")
    if not re.fullmatch(pattern, nick):
        raise AccountError(error)
    return nick


def parse_profile(data: dict) -> dict:
    """Профиль мастера из запроса. Обязательно только имя."""
    master = clean_name(_text(data.get("master"), 60))
    if not master:
        raise AccountError(_("Напишите имя — 2–40 букв"))
    raw_phone = _text(data.get("phone"), 30)
    phone = normalize_phone(raw_phone) if raw_phone else ""
    if phone is None:
        raise AccountError(_("Проверьте номер телефона: нужен полный, с кодом страны"))
    currency = data.get("currency")
    if currency not in CURRENCIES:
        raise AccountError(_("Такой валюты нет в списке"))
    return {
        "master": master,
        "name": _text(data.get("name"), 50) or master,
        "tagline": _text(data.get("tagline"), 80),
        "address": _text(data.get("address"), 160),
        "directions": _text(data.get("directions"), 160),
        "phone": phone,
        "telegram": _nick(data.get("telegram"), r"[A-Za-z][A-Za-z0-9_]{3,31}", _("Проверьте ник в Telegram")),
        "instagram": _nick(data.get("instagram"), r"[A-Za-z0-9._]{1,30}", _("Проверьте ник в Instagram")),
        "currency": currency,
    }


# что можно настроить в картинке для сторис; те же названия — в bot/webapp/story.js
STORY_CHOICES = {
    "room": {"clean", "cozy", "loft"},
    "view": {"morning", "day", "evening", "night", "gray"},
    "cat": {"white", "black"},
    "font": {"plain", "strict", "wide", "narrow", "slim", "book", "hand", "script"},
}


def parse_story_style(data: dict) -> dict:
    """Вид картинки для сторис: храним только то, что мастер поменял; незнакомое пропускаем."""
    style = {k: data[k] for k, known in STORY_CHOICES.items() if isinstance(data.get(k), str) and data[k] in known}
    style |= {k: data[k].lower() for k in ("wall", "chip", "ink")
              if isinstance(data.get(k), str) and re.fullmatch(r"#[0-9a-fA-F]{6}", data[k])}
    if title := _text(data.get("title"), 40):
        style["title"] = title
    if isinstance(data.get("name"), str):      # пустая подпись — тоже выбор: имя на картинке не нужно
        style["name"] = _text(data["name"], 40)
    return style


def parse_week(data: dict) -> dict[int, tuple[int, int] | None]:
    """Рабочие дни и часы: days — дни недели (0 — понедельник), hours — [начало, конец] в минутах."""
    days, hours = data.get("days"), data.get("hours")
    if not isinstance(days, list) or not all(isinstance(d, int) and 0 <= d <= 6 for d in days) or not days:
        raise AccountError(_("Отметьте хотя бы один рабочий день"))
    if (not isinstance(hours, list) or len(hours) != 2 or not all(isinstance(x, int) for x in hours)
            or not 0 <= hours[0] < hours[1] <= 24 * 60 or hours[1] - hours[0] < 60 or hours[0] % 30 or hours[1] % 30):
        raise AccountError(_("Рабочий день — минимум 1 час, начало раньше конца"))
    return {wd: (hours[0], hours[1]) if wd in days else None for wd in range(7)}


def parse_tz(value: object) -> str:
    if value not in dict(TIMEZONES) or zone(value) is None:
        raise AccountError(_("Такого часового пояса нет в списке"))
    return value


# ── создание ─────────────────────────────────────────────────────────────

_LATIN = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюяіїєґ",
                  ("a b v g d e e zh z i y k l m n o p r s t u f h ts ch sh sch - y - e yu ya i yi ye g").split()))
_CODE_CHARS = "abcdefghjkmnpqrstuvwxyz23456789"   # без похожих друг на друга 0/o, 1/l/i


def make_code(name: str) -> str:
    """Код личной ссылки: имя латиницей и случайный хвост — «anna-k7m2x»."""
    latin = "".join(_LATIN.get(c, c).replace("-", "") for c in name.lower())
    base = re.sub(r"[^a-z0-9]", "", latin)[:14] or "master"
    return base + "-" + "".join(secrets.choice(_CODE_CHARS) for _i in range(5))


CATS = ("white", "mono")


async def set_cat(db: Database, user_id: int, salon_id: int, cat: str) -> None:
    """Кошка кабинета, её видят и клиенты. Чёрный кот — это и чёрное оформление, белая кошка — цветное."""
    await db.set_salon_look(salon_id, "mono" if cat == "mono" else "")
    if cat == "mono" or (await db.get_look(user_id))[1] == "mono":   # свой цвет мастера не должен это перебить
        await db.set_theme_color(user_id, None)


async def register(db: Database, settings: Settings, user_id: int, data: dict) -> Account:
    """Создаёт кабинет мастера и открывает его. AccountError — что-то заполнено не так."""
    profile = parse_profile(data)
    week = parse_week(data)
    tz = parse_tz(data.get("tz"))
    raw = data.get("services")
    if not isinstance(raw, list) or not raw:
        raise AccountError(_("Добавьте хотя бы одну услугу"))
    if len(raw) > MAX_SERVICES:
        raise AccountError(_("Не больше {n} услуг", n=MAX_SERVICES))
    services = [parse_service(s) for s in raw]
    longest = max(h[1] - h[0] for h in week.values() if h)
    if long := next((s for s in services if s["duration"] > longest), None):
        raise AccountError(_("«{title}» длиннее рабочего дня — поменяйте часы или длительность", title=long["title"]))
    first = await db.account_of(user_id)
    if first:   # ещё один кабинет: подписка и ключ — те же, новых бесплатных дней он не даёт
        terms = {"paid_until": first.paid_until, "paid": first.paid, "key": await key_of(db, first)}
    else:
        until = datetime.now(timezone.utc) + timedelta(days=settings.root.trial_days)
        terms = {"paid_until": until.isoformat(timespec="seconds")}
    try:
        salon_id = await db.create_account(user_id=user_id, code=make_code(profile["name"]), services=services,
                                           limit=MAX_CABINETS, **terms, **profile)
    except TooManyCabinets:
        raise AccountError(_("Больше {n} кабинетов создать нельзя", n=MAX_CABINETS)) from None
    for wd, hours in week.items():
        await db.set_work_hours(-salon_id, wd, hours)
    await db.set_tz(-salon_id, tz)
    cat = data.get("cat")
    if cat not in CATS:   # не выбрали: у мужских профессий — чёрный кот. list: в запросе может быть что угодно, даже словарь
        cat = "mono" if data.get("craft") in list(MONO_CRAFTS) else "white"
    await set_cat(db, user_id, salon_id, cat)
    await db.set_place(user_id, salon_id)
    await db.set_role(user_id, "master")
    log.info("Новый кабинет мастера: №%s", salon_id)
    return await db.account(salon_id)


async def close(db: Database, settings: Settings, account: Account) -> None:
    """Мастер убирает один из своих кабинетов. Последний убрать нельзя, с будущими записями — тоже."""
    if len(await db.accounts_of(account.user_id)) < 2:
        raise AccountError(_("Это ваш единственный кабинет"))
    now = now_local(settings.tz)
    ahead = [b for b in await db.bookings_between(now.date().isoformat(), "9999-12-31", salon_id=account.id)
             if start_dt(b.day, b.start_min, settings.tz) > now]
    if ahead:
        raise AccountError(_("Здесь ещё есть записи: {n}. Сначала проведите или отмените их", n=len(ahead)))
    await db.close_account(account.id, make_key())
    log.info("Мастер убрал кабинет №%s", account.id)


# ── ключ от кабинета ─────────────────────────────────────────────────────


KEY_CHARS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"   # без похожих друг на друга 0/O, 1/I/L
_RU_KEYS = str.maketrans("АВЕКМНРСТУХ", "ABEKMHPCTYX")   # набрали русской раскладкой
KEY_CHANGE_AFTER = timedelta(hours=24)
MAX_WRONG_KEYS = 5
WRONG_KEYS_FOR = 15 * 60   # секунд


def make_key() -> str:
    """Ключ от кабинета: «ZB-7KXM-Q2PD-9RTA». Вариантов около 10^18 — подобрать нельзя."""
    return "ZB-" + "-".join("".join(secrets.choice(KEY_CHARS) for _i in range(4)) for _n in range(3))


def clean_key(raw: object) -> str | None:
    """Ключ, как его вписал человек: с пробелами, маленькими или русскими буквами, без ZB."""
    text = raw.upper().translate(_RU_KEYS) if isinstance(raw, str) and len(raw) <= 100 else ""
    text = re.sub(r"[^A-Z0-9]", "", text)
    if len(text) == 14 and text.startswith("ZB"):
        text = text[2:]
    if len(text) != 12 or any(c not in KEY_CHARS for c in text):
        return None
    return f"ZB-{text[:4]}-{text[4:8]}-{text[8:]}"


async def key_of(db: Database, account: Account) -> str:
    if account.key:
        return account.key
    key = make_key()
    await db.set_key(account.id, key)
    return key


async def can_change_key(db: Database, account: Account, now: datetime | None = None) -> bool:
    """Кто только что вошёл по ключу, сменить его может через сутки.

    Иначе тот, кто подсмотрел ключ, сразу бы его поменял, и мастер уже не вернулся бы. Сам мастер,
    вернувшись, меняет ключ сразу: раньше кабинет был у него дольше суток.
    """
    now = now or datetime.now(timezone.utc)
    moves = await db.key_moves(account.id)
    if not moves:
        return True
    since, holder = datetime.fromisoformat(account.created_at), moves[0][0]
    for _from, to, at in [*moves, (0, 0, now.isoformat())]:
        until = datetime.fromisoformat(at)
        if holder == account.user_id and until - since >= KEY_CHANGE_AFTER:
            return True
        since, holder = until, to
    return False


async def new_key(db: Database, account: Account) -> str:
    """Меняет ключ этому и остальным кабинетам, где он такой же: по прежнему больше не войти."""
    same = await db.accounts_by_key(account.key) if account.key else [account]
    if not all([await can_change_key(db, a) for a in same]):
        raise AccountError(_("Вы только что вошли по ключу. Сделать новый можно через сутки"))
    key = make_key()
    await db.set_key(account.id, key)
    return key


_wrong_keys: dict[int, list[float]] = {}   # человек → когда он вводил неверные ключи


def _check_tries(user_id: int) -> None:
    now = time.monotonic()
    for uid in [u for u, tries in _wrong_keys.items() if now - tries[-1] > WRONG_KEYS_FOR]:
        del _wrong_keys[uid]
    if len(_wrong_keys.get(user_id, ())) >= MAX_WRONG_KEYS:
        raise AccountError(_("Слишком много попыток. Подождите 15 минут"))


async def enter(bot: Bot, db: Database, settings: Settings, user_id: int, raw_key: object) -> list[Account]:
    """Вход по ключу: кабинеты переходят на этот Telegram-аккаунт, прежнему бот пишет об этом.

    Ключ открывает все кабинеты, у которых он общий. Свои кабинеты человека остаются при нём.
    """
    _check_tries(user_id)
    key = clean_key(raw_key)
    found = await db.accounts_by_key(key) if key else []
    if not found:
        _wrong_keys.setdefault(user_id, []).append(time.monotonic())
        raise AccountError(_("Такого ключа нет. Проверьте буквы и цифры"))
    _wrong_keys.pop(user_id, None)
    ids = [a.id for a in found]
    last = {a.user_id: await db.account_of(a.user_id) for a in found}   # что было открыто у прежнего хозяина
    moved = await db.move_accounts(ids, user_id)
    opened = next((a for a in last.values() if a and a.id in ids), found[0])
    await db.set_place(user_id, opened.id)
    await db.set_role(user_id, "master")
    for old in dict.fromkeys(a.user_id for a in moved):
        gone = [a for a in moved if a.user_id == old]
        log.info("Вход по ключу в кабинеты: %s", [a.id for a in gone])
        if not gone[0].is_away:
            async with speaking_to(db, old):
                await safe_send(bot, old, T.cabinet_moved(gone), K.enter_kb(settings.root))
    return [opened, *(a for a in found if a.id != opened.id)]


async def link(bot: Bot, account: Account) -> str:
    """Личная ссылка, по которой клиенты записываются к этому мастеру.

    Если у бота в BotFather включено главное мини-приложение (Main Mini App), ссылка открывает сразу его.
    Иначе — чат с ботом, а там кнопка приложения."""
    me = await bot.me()
    return f"https://t.me/{me.username}?{'startapp' if me.has_main_web_app else 'start'}={account.code}"


# ── подписка ─────────────────────────────────────────────────────────────


def price(settings: Settings) -> str:
    """Цена 30 дней — как её показывать мастеру."""
    base = settings.root
    return f"{base.subscription_stars} ⭐" if base.subscription_stars else base.subscription_price


def later_price(settings: Settings) -> str:
    """Цена после акции или пустая строка, если акции нет."""
    base = settings.root
    promo = 0 < base.subscription_stars < base.subscription_stars_later
    return f"{base.subscription_stars_later} ⭐" if promo else ""


def subscription(settings: Settings, account: Account, now: datetime | None = None) -> dict:
    """Состояние подписки: free — кабинет владельца бота, trial, active или over."""
    base = settings.root
    now = now or datetime.now(timezone.utc)
    until = datetime.fromisoformat(account.paid_until)
    if base.is_admin(account.user_id):
        state = "free"
    elif not is_open(base, account, now):
        state = "over"
    else:
        state = "active" if account.paid else "trial"
    left = until - now
    return {
        "state": state,
        "until": until.astimezone(settings.tz).date().isoformat(),
        "days_left": max(0, -(-int(left.total_seconds()) // 86400)),
        "price": price(settings),
        "later_price": later_price(settings),
        "stars": base.subscription_stars,
    }


async def extend(bot: Bot, db: Database, settings: Settings, account: Account, *, days: int = SUBSCRIPTION_DAYS,
                 until: datetime | None = None) -> Account:
    """Продлевает подписку — одну на все кабинеты мастера — и пишет ему об этом. Дни добавляются к оставшимся."""
    now = datetime.now(timezone.utc)
    current = datetime.fromisoformat(account.paid_until)
    new = max(current, until) if until else max(current, now) + timedelta(days=days)
    await db.set_paid_until(account.id, new.isoformat(timespec="seconds"))
    account = await db.account(account.id)
    place, _salon = await open_account(db, settings, account)
    async with speaking_to(db, account.user_id):
        await safe_send(bot, account.user_id, T.subscription_extended(new.astimezone(place.tz).date()),
                        K.my_cabinet_kb(settings.root))
    return account


async def ask_to_extend(bot: Bot, db: Database, settings: Settings, account: Account) -> bool:
    """Мастер хочет продлить, оплаты в боте нет: сообщаем владельцу бота. False — сообщать некому."""
    base = settings.root
    if not base.admin_ids:
        return False
    now = datetime.now(timezone.utc)
    if await db.touch_ask(account.id, now.isoformat(timespec="seconds"),
                          (now - ASK_AGAIN).isoformat(timespec="seconds")):
        await tell_admins(bot, db, base, lambda: T.admin_wants_subscription(account, subscription(settings, account)),
                          account.id)
    return True


async def tell_admins(bot: Bot, db: Database, base: Settings, make_text, salon_id: int) -> None:
    for admin_id in sorted(base.admin_ids):
        async with speaking_to(db, admin_id):
            await safe_send(bot, admin_id, make_text(), K.admin_account_kb(salon_id))


async def invoice_link(bot: Bot, settings: Settings, account: Account) -> str:
    """Счёт на подписку в Telegram Stars: Telegram сам списывает её каждые 30 дней."""
    stars = settings.root.subscription_stars
    return await bot.create_invoice_link(
        title=_("Кабинет мастера"),
        description=_("Онлайн-запись клиентов, напоминания и график. 30 дней, продлевается сама."),
        payload=f"sub:{account.id}", currency="XTR", provider_token="",
        prices=[LabeledPrice(label=_("30 дней"), amount=stars)],
        subscription_period=SUBSCRIPTION_SECONDS,
    )


async def invoice_account(db: Database, payload: str) -> Account | None:
    """Аккаунт, за который выставлен счёт."""
    match = re.fullmatch(r"sub:(\d{1,12})", payload or "")
    return await db.account(int(match[1])) if match else None
