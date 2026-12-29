"""Мини-приложение (Telegram Mini App): статика и JSON API на aiohttp.

Две роли, как в боте: клиент записывается и смотрит свои записи, мастер работает в кабинете.
Каждый запрос к /api подписан Telegram (initData): проверяем подпись токеном бота, поэтому
открыть приложение можно только из Telegram, а кабинет мастера — только тем, кому он положен.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import BufferedInputFile, User
from aiogram.utils.web_app import safe_parse_webapp_init_data
from aiohttp import web

from . import accounts, actions, chats, fill, gallery, importer, legal, paws, prepay, reviews, slots, support, waitlist
from . import texts as T
from .config import Settings
from .db import ACTIVE, Booking, Chat, Database, SlotTaken, Wait
from .earned import earned, made
from .emoji import by_name
from .i18n import DEFAULT_LANG, LANG_NAMES, LANGS, _, get_lang, lang_from_code, reset_lang, set_lang, tr_title, use_lang
from .locale_mw import user_lang
from .places import open_account, place_for
from .roles import resolve_role, switch_role
from .salon import Salon
from .schedule import (Schedule, ScheduleError, is_sandbox, load_schedule, owner_for, parse_shift, schedule_for,
                       set_day, set_week)
from .timezones import TIMEZONES, options as tz_options, tz_label, utc_offset_minutes, zone
from .profile import apply_chat_language
from .ui import today
from .utils import (CURRENCIES, clean_name, client_key, clip_ranges, currency_sign, free_windows, minutes_of, normalize_phone,
                    now_local, unanswered)

log = logging.getLogger(__name__)

WEBAPP_DIR = Path(__file__).parent / "webapp"
INIT_DATA_MAX_AGE = 24 * 3600
DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ALL_STATUSES = ("pending", "confirmed", "declined", "cancelled")
THEME_MODES = ("light", "dark")   # тема одна, выбирают светлую или тёмную и цвет
THEME_UIS = ("ios", "android")    # вид кнопок и меню; пусто — тот, что привычен на этом телефоне
COLOR_RE = re.compile(r"#[0-9a-f]{6}|mono")
NOTE_LIMIT = 500


class ApiError(Exception):
    def __init__(self, status: int, message: str, code: str | None = None) -> None:
        super().__init__(message)
        self.status, self.message, self.code = status, message, code


@dataclass
class Ctx:
    """Кто открыл приложение и что ему положено видеть."""

    uid: int
    first_name: str
    username: str | None
    full_name: str
    can_master: bool    # может открыть кабинет мастера
    scope: int | None   # None — все записи (мастер); иначе демо-тестер
    owner: int          # чей график редактируем
    lang: str           # язык интерфейса
    settings: Settings  # с часовым поясом этого графика
    db: Database
    salon: Salon
    bot: Bot
    notes: dict[str, str] = field(default_factory=dict)    # заметки мастера о клиентах; у клиента всегда пусто
    no_shows: Counter[str] = field(default_factory=Counter)   # сколько раз клиент не пришёл; тоже только для мастера

    @property
    def sandbox(self) -> bool:
        return is_sandbox(self.owner)

    @property
    def today(self) -> date:
        return today(self.settings)


BOT = web.AppKey("bot", Bot)
DB = web.AppKey("db", Database)
SETTINGS = web.AppKey("settings", Settings)
SALON = web.AppKey("salon", Salon)
ASSET_VERSION = web.AppKey("asset_version", str)
STORIES = web.AppKey("stories", gallery.Stories)
CHATS = web.AppKey("chats", chats.Chats)
CTX = web.RequestKey("ctx", Ctx)


# ── вспомогательное ──────────────────────────────────────────────────────


def _json(data, status: int = 200) -> web.Response:
    return web.json_response(data, status=status, dumps=lambda x: json.dumps(x, ensure_ascii=False))


def _ctx(request: web.Request) -> Ctx:
    return request[CTX]


def _parse_day(value: object, ctx: Ctx, *, past_ok: bool = False, ahead: int = 90) -> date:
    if not isinstance(value, str) or not DAY_RE.match(value):
        raise ApiError(400, _("Неверная дата"))
    try:
        d = date.fromisoformat(value)
    except ValueError:
        raise ApiError(400, _("Неверная дата")) from None
    if (not past_ok and d < ctx.today) or d > ctx.today + timedelta(days=ahead):
        raise ApiError(400, _("Эта дата недоступна"))
    return d


async def _body(request: web.Request) -> dict:
    try:
        data = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ApiError(400, _("Неверный запрос")) from None
    except web.HTTPRequestEntityTooLarge:
        raise ApiError(400, _("Слишком длинный текст")) from None
    if not isinstance(data, dict):
        raise ApiError(400, _("Неверный запрос"))
    return data


def _key(b: Booking) -> str:
    return client_key(b.client_name, "" if b.is_demo_sample else b.phone)


def booking_json(b: Booking, ctx: Ctx) -> dict:
    """Запись для кабинета мастера: с заметкой, которую клиент не видит."""
    return {
        "client": _key(b),
        "note": ctx.notes.get(_key(b), ""),
        "discount": b.discount,
        "source": b.source,
        "id": b.id,
        "day": b.day,
        "start": b.start_min,
        "end": b.end_min,
        "title": tr_title(b.service_title),
        "services": b.service_id.split(","),
        "price": b.price,
        "currency": currency_sign(b.currency),
        "duration": b.duration,
        "status": b.status,
        "cancelled_by": b.cancelled_by,
        "answer": b.client_answer,
        "name": b.shown_name,
        "phone": b.phone,
        "username": b.username,
        "telegram": b.user_id > 0,
        "chat": b.id if b.user_id > 0 and b.salon_id else 0,
        "sample": b.is_demo_sample,
        "manual": b.is_manual,
        "prepay": b.prepay if b.prepay_state in ("asked", "sent", "got") else 0,
        "prepay_state": b.prepay_state, "pay_until": b.pay_until,
        "no_show": bool(b.no_show),
        "no_shows": ctx.no_shows[_key(b)],
        "can_manage": actions.can_manage(ctx.settings, ctx.uid, b),
        "created_at": b.created_at,
    }


async def _week(ctx: Ctx, day: date) -> list[dict]:
    """Клиенты по дням недели (с понедельника), в которую попадает day: и прошедшие визиты, и будущие."""
    monday = day - timedelta(days=day.weekday())
    days = [(monday + timedelta(days=i)).isoformat() for i in range(7)]
    rows = [b for b in await ctx.db.bookings_between(days[0], days[-1], ctx.scope, salon_id=ctx.salon.id)
            if not unanswered(b, ctx.settings.tz)]
    return [{"day": iso, "clients": sum(b.day == iso and not b.no_show for b in rows),
             "revenue": sum(b.income for b in rows if b.day == iso)} for iso in days]


async def _stats(ctx: Ctx) -> dict:
    pending = await actions.open_requests(ctx.db, ctx.settings, ctx.scope)
    return {"pending": len(pending), "week": await _week(ctx, ctx.today),
            "earned": await earned(ctx.db, ctx.settings, ctx.salon.currency)}


SCHEDULE_DAYS = 35   # на столько дней вперёд можно отметить выходные: отпуск планируют заранее


def _schedule_day(schedule: Schedule, d: date, bookings: list[Booking]) -> dict:
    """Одна дата для «Графика»: часы (None — выходной), перерывы вместе с закрытыми часами и сколько записей."""
    hours = schedule.hours(d)
    return {
        "day": d.isoformat(),
        "hours": list(hours) if hours else None,
        "breaks": [list(x) for x in clip_ranges([*schedule.day_breaks(d), *schedule.blocked(d)], hours)],
        "bookings": sum(b.day == d.isoformat() for b in bookings),
    }


async def _schedule_json(ctx: Ctx) -> dict:
    schedule = await load_schedule(ctx.db, ctx.salon, ctx.owner)
    d0 = ctx.today
    days = [d0 + timedelta(days=i) for i in range(max(ctx.settings.booking_days, SCHEDULE_DAYS))]
    bookings = await ctx.db.bookings_between(days[0].isoformat(), days[-1].isoformat(), salon_id=ctx.salon.id)
    hours, breaks = schedule.usual_day()
    return {
        "sandbox": ctx.sandbox,
        "usual": {"hours": list(hours), "breaks": [list(x) for x in breaks]},
        "weekly": [list(schedule.weekly[wd]) if schedule.weekly.get(wd) else None for wd in range(7)],
        "breaks": [[list(x) for x in schedule.weekday_breaks(wd)] for wd in range(7)],
        "lines": schedule.lines(),
        "rows": schedule.rows(),
        "days": [_schedule_day(schedule, d, bookings) for d in days],
    }


# ── авторизация ──────────────────────────────────────────────────────────


@web.middleware
async def api_middleware(request: web.Request, handler):
    if not request.path.startswith("/api/"):
        return await handler(request)
    app = request.app
    settings, db = app[SETTINGS], app[DB]
    init_data = request.headers.get("X-Telegram-Init-Data", "")
    token = set_lang(lang_from_code(request.headers.get("Accept-Language")))
    try:
        try:
            data = safe_parse_webapp_init_data(settings.bot_token, init_data)
        except ValueError:
            return _json({"error": _("Откройте приложение из Telegram"), "code": "auth"}, 401)
        if data.user is None or time.time() - data.auth_date.timestamp() > INIT_DATA_MAX_AGE:
            return _json({"error": _("Сессия устарела — закройте и снова откройте приложение"), "code": "auth"}, 401)
        user = data.user
        settings, salon = await place_for(db, settings, app[SALON], user.id)
        # приложение могло остаться открытым, а человек уже перешёл к другому мастеру (например, по ссылке в чате):
        # такой запрос не выполняем, чтобы изменения не попали не туда
        opened = request.headers.get("X-Place")
        if opened is not None and opened != str(settings.salon_id):
            return _json({"error": _("Открыт другой мастер — обновляю экран"), "code": "moved"}, 409)
        lang = await user_lang(db, user.id, user.language_code)
        set_lang(lang)
        request[CTX] = Ctx(
            uid=user.id, first_name=user.first_name, username=user.username,
            full_name=" ".join(x for x in (user.first_name, user.last_name) if x),
            can_master=settings.can_open_panel(user.id), scope=actions.scope_for(settings, user.id),
            owner=owner_for(settings, user.id), lang=lang, settings=settings,
            db=db, salon=salon, bot=app[BOT],
        )
        try:
            return await handler(request)
        except ApiError as e:
            return _json({"error": e.message, "code": e.code}, e.status)
        except Exception:
            log.exception("Ошибка API %s %s", request.method, request.path)
            return _json({"error": _("Что-то пошло не так. Попробуйте ещё раз.")}, 500)
    finally:
        reset_lang(token)


Handler = Callable[[web.Request], Awaitable[web.Response]]


def master_only(handler: Handler) -> Handler:
    """Разделы кабинета мастера: клиенту — 403."""
    async def wrapper(request: web.Request) -> web.Response:
        ctx = _ctx(request)
        if not ctx.can_master:
            raise ApiError(403, _("Кабинет доступен только мастеру"), "forbidden")
        ctx.notes = await ctx.db.notes(ctx.owner)
        ctx.no_shows = Counter(client_key(*who) for who in await ctx.db.no_shows(ctx.salon.id))
        return await handler(request)
    return wrapper


def paws_json(card: paws.Paws | None) -> dict | None:
    if card is None:
        return None
    return {"goal": card.goal, "percent": card.percent, "count": card.count, "ready": card.ready,
            "booked": card.booked.day if card.booked else None}


# ── общее ────────────────────────────────────────────────────────────────


async def api_bootstrap(request: web.Request) -> web.Response:
    ctx = _ctx(request)
    s, salon = ctx.settings, ctx.salon
    now = now_local(s.tz)
    profile = await ctx.db.get_user(ctx.uid)
    schedule = await schedule_for(ctx.db, s, salon, ctx.uid)
    return _json({
        "user": {"id": ctx.uid, "first_name": ctx.first_name},
        "lang": ctx.lang,
        "look": await _look(ctx),
        "langs": [{"code": code, "name": LANG_NAMES[code]} for code in LANGS],
        "tz": tz_json(s.tz),
        "tz_options": [{"id": i, "label": label} for i, label in tz_options()] if ctx.can_master else [],
        "role": await resolve_role(ctx.db, s, ctx.uid),
        "can_master": ctx.can_master,
        "profile": {"name": profile.name if profile else None, "phone": profile.phone if profile else None},
        "is_admin": s.is_admin(ctx.uid),
        "demo": s.demo_mode,
        "place": salon.id,                 # чья запись открыта: 0 — демо, иначе аккаунт мастера
        "accounts": s.accounts,            # можно создать свой кабинет
        "trial_days": s.root.trial_days,
        "has_demo": s.root.demo_mode,
        "lobby": s.lobby,                  # не открыт ни один мастер
        "can_sign_up": s.accounts and not s.own_salon_id and (not salon.id or s.root.lobby),
        "mine": await _mine(ctx),          # свой кабинет человека, даже если сейчас открыт другой мастер
        **await _cabinets(ctx),
        "account": await _account_json(ctx) if salon.id and ctx.can_master else None,
        "masters": [{"id": a.id, "name": a.name, "tagline": a.tagline} for a in await ctx.db.visited(ctx.uid)]
                   if s.accounts else [],
        "sandbox": ctx.sandbox,
        "today": ctx.today.isoformat(),
        "now_min": minutes_of(now),
        "booking_days": s.booking_days,
        "slot_step": s.slot_step,
        "max_active": s.max_active_per_user,
        "longest_day": schedule.longest_day,
        "salon": {
            "name": _(salon.name), "master": _(salon.master), "tagline": _(salon.tagline),
            "address": _(salon.address), "directions": _(salon.directions) if salon.directions else "",
            "phone": salon.phone, "telegram": salon.telegram, "instagram": salon.instagram,
            "currency": currency_sign(salon.currency), "open": salon.can_book,
            "refused": salon.refused,          # мастер заблокировал этого человека
            "lat": salon.latitude, "lon": salon.longitude, "schedule": schedule.lines(),
            "schedule_rows": schedule.rows(),
            "look": await ctx.db.salon_look(salon.id) if salon.id else "",
            "auto": await actions.confirms_itself(ctx.db, s),   # новые записи подтверждаются сами
        },
        "unread": await _unread(ctx, "master") if ctx.can_master else 0,
        "support": await ctx.db.support_unseen(ctx.uid),       # новые ответы поддержки
        "unread_mine": await _unread(ctx, "client"),           # что мастер написал этому человеку как клиенту
        "services": [
            {"id": x.id, "title": _(x.title), "price": x.price, "duration": x.duration,
             "description": _(x.description) if x.description else "", "emoji": x.emoji or by_name(x.icon).fb}
            for x in salon.services
        ],
        "stats": await _stats(ctx) if ctx.can_master else None,
        "reviews": await _reviews_json(ctx),
        "paws": paws_json(await paws.paws_of(ctx.db, s, ctx.uid)),   # карта человека как клиента
        "prepay": await prepay.amount_for(ctx.db, s, ctx.uid, profile.phone or "" if profile else "", prepay.MAX_AMOUNT),
    })


async def _reviews_json(ctx: Ctx) -> dict:
    """Отзывы для вкладки «Салон»: только хорошие оценки с текстом."""
    found = await reviews.for_clients(ctx.db, ctx.settings, ctx.salon, ctx.uid, ctx.today, limit=6)
    return {
        "count": found.count, "avg": round(found.avg, 1),
        "items": [{"name": r.client_name, "rating": r.rating, "text": r.text, "day": r.day,
                   "title": tr_title(r.service_title) if r.service_title else ""} for r in found.items],
    }


async def _mine(ctx: Ctx) -> dict | None:
    account = await ctx.db.account(ctx.settings.own_salon_id) if ctx.settings.own_salon_id else None
    return {"id": account.id, "name": account.name, "master": account.master} if account else None


async def _cabinets(ctx: Ctx) -> dict:
    """Все свои кабинеты, если их несколько, — и сколько заявок ждёт в каждом. can_add — можно ли создать ещё один."""
    own = await ctx.db.accounts_of(ctx.uid) if ctx.settings.own_salon_id else []
    rows = []
    for a in own if len(own) > 1 else []:
        place, _salon = await open_account(ctx.db, ctx.settings, a)
        rows.append({"id": a.id, "name": a.name, "tagline": a.tagline,
                     "pending": len(await actions.open_requests(ctx.db, place, None))})
    return {"cabinets": rows, "can_add": 0 < len(own) < accounts.MAX_CABINETS}


async def _account_json(ctx: Ctx) -> dict:
    """Кабинет мастера для него самого: ссылка, подписка, профиль и услуги без перевода — как он их написал."""
    account = await ctx.db.account(ctx.salon.id)
    card = await ctx.db.paw_card(account.id)
    terms = await ctx.db.prepay(account.id)
    return {
        "link": await accounts.link(ctx.bot, account),
        "paws": {"active": bool(card and card.active), "goal": card.goal if card else 5,
                 "percent": card.percent if card else 10,
                 "goals": list(paws.GOALS), "percents": list(paws.PERCENTS)},
        "prepay": {"active": bool(terms and terms.active), "who": terms.who if terms else "all",
                   "amount": terms.amount if terms else 0, "details": terms.details if terms else "",
                   "hours": terms.hours if terms else prepay.USUAL_HOURS, "hours_options": list(prepay.HOURS)},
        "story": await ctx.db.story_style(account.id),
        "subscription": {
            **accounts.subscription(ctx.settings, account),
            "auto": bool(ctx.settings.root.subscription_stars) and await ctx.db.has_payments(account.id),
            "made": await made(ctx.db, ctx.settings, account, ctx.salon.currency),
        },
        "profile": {f: getattr(account, f) or "" for f in ctx.db.PROFILE_FIELDS},
        "services": await ctx.db.services(account.id),
        **_account_options(),
    }


def _account_options() -> dict:
    return {"currencies": [{"code": code, "sign": sign} for code, sign in CURRENCIES.items()],
            "repeat_options": list(accounts.REPEAT_DAYS)}


def tz_json(tz) -> dict:
    return {"id": tz.key, "label": tz_label(tz), "offset": utc_offset_minutes(tz)}


async def _look(ctx: Ctx) -> dict | None:
    """Светлая или тёмная, свой цвет и вид: что человек выбрал себе. None — ещё не выбирал, тогда как в Telegram."""
    mode, color, ui = await ctx.db.get_look(ctx.uid)
    look = {}
    if mode in THEME_MODES:
        look["mode"] = mode
    if color is not None:
        look["color"] = color
    if ui in THEME_UIS:
        look["ui"] = ui
    return look or None


async def api_settings(request: web.Request) -> web.Response:
    """Язык, тема, цвет и вид (у каждого свои), кошка кабинета, подтверждение записей
    и часовой пояс графика (только мастеру; в демо — своя копия)."""
    ctx = _ctx(request)
    body = await _body(request)
    lang, tz_id = body.get("lang"), body.get("tz")
    mode = body.get("mode")
    if mode is not None:
        if mode not in THEME_MODES:
            raise ApiError(400, _("Такой темы нет"))
        await ctx.db.set_theme_mode(ctx.uid, mode)
    color = body.get("color")
    if color is not None:
        if not isinstance(color, str) or (color and not COLOR_RE.fullmatch(color)):   # пусто — вернуть синий
            raise ApiError(400, _("Такого цвета нет"))
        await ctx.db.set_theme_color(ctx.uid, color)
    ui = body.get("ui")
    if ui is not None:
        if ui not in ("", *THEME_UIS):
            raise ApiError(400, _("Неверный запрос"))
        await ctx.db.set_theme_ui(ctx.uid, ui)
    cat = body.get("cat")
    if cat is not None:
        if not (ctx.can_master and ctx.salon.id):
            raise ApiError(403, _("Кабинет доступен только мастеру"), "forbidden")
        if cat not in accounts.CATS:
            raise ApiError(400, _("Неверный запрос"))
        await accounts.set_cat(ctx.db, ctx.uid, ctx.salon.id, cat)
    auto = body.get("auto")
    if auto is not None:
        if not (ctx.can_master and ctx.salon.id):
            raise ApiError(403, _("Кабинет доступен только мастеру"), "forbidden")
        if not isinstance(auto, bool):
            raise ApiError(400, _("Неверный запрос"))
        await ctx.db.set_auto(ctx.salon.id, auto)
    if lang is not None:
        if lang not in LANGS:
            raise ApiError(400, _("Такого языка нет"))
        await ctx.db.set_lang(ctx.uid, lang)
        set_lang(lang)
        ctx.lang = lang
        await apply_chat_language(ctx.bot, ctx.settings, ctx.uid)
    if tz_id is not None:
        if not ctx.can_master:
            raise ApiError(403, _("Часовой пояс меняет мастер"), "forbidden")
        if tz_id not in dict(TIMEZONES) or zone(tz_id) is None:
            raise ApiError(400, _("Такого часового пояса нет в списке"))
        await ctx.db.set_tz(ctx.owner, tz_id)
    tz = zone(tz_id) if tz_id is not None else ctx.settings.tz
    return _json({"lang": ctx.lang, "tz": tz_json(tz), "look": await _look(ctx)})


async def api_role(request: web.Request) -> web.Response:
    """Сменить роль — та же, что в боте: меню в чате тоже переключится."""
    ctx = _ctx(request)
    role = (await _body(request)).get("role")
    if not isinstance(role, str) or not await switch_role(ctx.db, ctx.settings, ctx.uid, role):
        raise ApiError(403, _("Режим мастера доступен только мастеру"))
    return _json({"role": role})


# ── аккаунты мастеров ────────────────────────────────────────────────────


async def api_place(request: web.Request) -> web.Response:
    """Открыть другого мастера: по коду из ссылки, из списка «Мои мастера», свой кабинет или демо."""
    ctx = _ctx(request)
    to = (await _body(request)).get("to")
    if not ctx.settings.accounts:
        raise ApiError(404, _("Неизвестное действие"))
    if to == "mine":
        if not ctx.settings.own_salon_id:
            raise ApiError(404, _("У вас ещё нет своего кабинета"))
        await ctx.db.set_place(ctx.uid, ctx.settings.own_salon_id)
        await ctx.db.set_role(ctx.uid, "master")
    elif to == "demo" and ctx.settings.root.demo_mode:
        await ctx.db.set_place(ctx.uid, 0)
    elif isinstance(to, int) and not isinstance(to, bool):   # свой кабинет или мастер, к которому уже заходили по ссылке
        own = await ctx.db.accounts_of(ctx.uid)
        if to in {a.id for a in own}:
            await ctx.db.set_place(ctx.uid, to)
            await ctx.db.set_role(ctx.uid, "master")
            return _json({"ok": True})
        if to not in {a.id for a in await ctx.db.visited(ctx.uid)}:
            raise ApiError(404, _("Мастер не найден"))
        await ctx.db.set_place(ctx.uid, to)
        await ctx.db.set_role(ctx.uid, "client")
    elif isinstance(to, str) and (account := await ctx.db.account_by_code(to)):
        await ctx.db.upsert_user(ctx.uid, ctx.username, ctx.full_name)
        await ctx.db.set_place(ctx.uid, account.id)
        await ctx.db.set_role(ctx.uid, "client")
    else:
        raise ApiError(404, _("Мастер не найден"))
    return _json({"ok": True})


async def api_signup_form(request: web.Request) -> web.Response:
    """Что показать при создании кабинета: заготовки услуг, валюты, часовые пояса."""
    ctx = _ctx(request)
    if not ctx.settings.accounts:
        raise ApiError(404, _("Неизвестное действие"))
    return _json({
        "crafts": accounts.crafts(),
        "tz_options": [{"id": i, "label": label, "offset": utc_offset_minutes(zone(i))} for i, label in tz_options()],
        "telegram": ctx.username or "",
        "trial_days": ctx.settings.root.trial_days,
        "price": accounts.price(ctx.settings),
        "later_price": accounts.later_price(ctx.settings),
        **_account_options(),
    })


async def api_signup(request: web.Request) -> web.Response:
    ctx = _ctx(request)
    if not ctx.settings.accounts:
        raise ApiError(404, _("Неизвестное действие"))
    body = await _body(request)
    await ctx.db.upsert_user(ctx.uid, ctx.username, ctx.full_name)
    more = bool(ctx.settings.own_salon_id)
    try:
        account = await accounts.register(ctx.db, ctx.settings, ctx.uid, body)
    except accounts.AccountError as e:
        raise ApiError(400, str(e)) from None
    base = ctx.settings.root
    state = accounts.subscription(ctx.settings, account)
    if not base.is_admin(ctx.uid):
        await accounts.tell_admins(ctx.bot, ctx.db, base, lambda: T.admin_new_account(account, state, more), account.id)
    return _json({"link": await accounts.link(ctx.bot, account)})


async def api_enter(request: web.Request) -> web.Response:
    """Вход в кабинет по ключу — с любого Telegram-аккаунта."""
    ctx = _ctx(request)
    if not ctx.settings.accounts:
        raise ApiError(404, _("Неизвестное действие"))
    body = await _body(request)
    await ctx.db.upsert_user(ctx.uid, ctx.username, ctx.full_name)
    try:
        opened = await accounts.enter(ctx.bot, ctx.db, ctx.settings, ctx.uid, body.get("key"))
    except accounts.AccountError as e:
        raise ApiError(400, str(e)) from None
    return _json({"name": opened[0].name, "names": [a.name for a in opened]})


def account_only(handler: Handler) -> Handler:
    """Только хозяин аккаунта и только когда открыт его кабинет."""
    async def wrapper(request: web.Request) -> web.Response:
        ctx = _ctx(request)
        if not ctx.salon.id or ctx.salon.id != ctx.settings.own_salon_id:
            raise ApiError(403, _("Кабинет доступен только мастеру"), "forbidden")
        try:
            return await handler(request)
        except accounts.AccountError as e:
            raise ApiError(400, str(e)) from None
    return wrapper


async def api_account_update(request: web.Request) -> web.Response:
    ctx = _ctx(request)
    await ctx.db.update_account(ctx.salon.id, **accounts.parse_profile(await _body(request)))
    return _json({"ok": True})


async def api_key(request: web.Request) -> web.Response:
    """Ключ от кабинета: GET — показать, POST — сделать новый. names — что он открывает."""
    ctx = _ctx(request)
    account = await ctx.db.account(ctx.salon.id)
    key = await (accounts.new_key if request.method == "POST" else accounts.key_of)(ctx.db, account)
    return _json({"key": key, "names": [a.name for a in await ctx.db.accounts_by_key(key)]})


async def api_account_close(request: web.Request) -> web.Response:
    """Убрать один из нескольких своих кабинетов."""
    ctx = _ctx(request)
    await accounts.close(ctx.db, ctx.settings, await ctx.db.account(ctx.salon.id))
    return _json({"ok": True})


async def _services_json(ctx: Ctx) -> web.Response:
    return _json({"services": await ctx.db.services(ctx.salon.id)})


async def api_service_add(request: web.Request) -> web.Response:
    ctx = _ctx(request)
    service = accounts.parse_service(await _body(request))
    if len(ctx.salon.services) >= accounts.MAX_SERVICES:
        raise ApiError(400, _("Не больше {n} услуг", n=accounts.MAX_SERVICES))
    await ctx.db.add_service(ctx.salon.id, **service)
    return await _services_json(ctx)


async def api_service_update(request: web.Request) -> web.Response:
    ctx = _ctx(request)
    service = accounts.parse_service(await _body(request))
    if not await ctx.db.update_service(ctx.salon.id, int(request.match_info["id"]), **service):
        raise ApiError(404, _("Такой услуги нет"))
    return await _services_json(ctx)


async def api_service_delete(request: web.Request) -> web.Response:
    ctx = _ctx(request)
    if len(ctx.salon.services) <= 1:
        raise ApiError(400, _("Оставьте хотя бы одну услугу — иначе клиентам не на что записаться"))
    if not await ctx.db.delete_service(ctx.salon.id, int(request.match_info["id"])):
        raise ApiError(404, _("Такой услуги нет"))
    return await _services_json(ctx)


async def api_paws(request: web.Request) -> web.Response:
    """Карта с лапками: включить, число визитов и скидка."""
    ctx = _ctx(request)
    try:
        card = paws.parse(await _body(request))
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    await ctx.db.set_paw_card(ctx.salon.id, today=ctx.today.isoformat(), **card)
    return _json({"ok": True})


async def api_prepay(request: web.Request) -> web.Response:
    """Предоплата: сумма, с кого и куда переводить."""
    ctx = _ctx(request)
    try:
        terms = prepay.parse(await _body(request))
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    await ctx.db.set_prepay(ctx.salon.id, **terms)
    return _json({"ok": True})


# ── «Заполнить окошки» и перенос клиентов из заметок ─────────────────────


async def api_fill(request: web.Request) -> web.Response:
    """GET — кого можно позвать на этот день, POST — позвать."""
    ctx = _ctx(request)
    send = request.method == "POST"
    d = _parse_day((await _body(request)).get("day") if send else request.query.get("day"), ctx)
    if not send:
        found = await fill.plan(ctx.db, ctx.settings, ctx.salon, d)
        return _json({
            "awake": fill.awake(ctx.settings), "others": found.others,
            "clients": [{"name": i.last.client_name, "title": tr_title(i.combo.title), "last": i.last.day,
                         "price": i.combo.price} for i in found.invites],
        })
    if not ctx.salon.is_open:
        raise ApiError(402, _("Подписка закончилась — продлите её, чтобы звать клиентов"), "over")
    if not fill.awake(ctx.settings):
        raise ApiError(400, _("Сейчас поздно писать клиентам. Нажмите между 9:00 и 21:00"))
    return _json({"sent": await fill.send(ctx.bot, ctx.db, ctx.settings, ctx.salon, d)})


async def api_import(request: web.Request) -> web.Response:
    """Список клиентов из заметок: сначала показываем, что поняли, и только с save=true сохраняем."""
    ctx = _ctx(request)
    body = await _body(request)
    text, usual = body.get("text"), body.get("service")
    if not isinstance(text, str) or not text.strip():
        raise ApiError(400, _("Вставьте список клиентов"))
    if len(text) > importer.MAX_TEXT:
        raise ApiError(400, _("Слишком длинный список — перенесите его частями"))
    rows = await importer.plan(ctx.db, ctx.settings, ctx.salon, text, usual if isinstance(usual, str) else None)
    if body.get("save") is True:
        if not ctx.salon.is_open:
            raise ApiError(402, _("Подписка закончилась — продлите её, чтобы добавлять записи"), "over")
        await importer.save(ctx.db, ctx.settings, ctx.salon, ctx.uid, rows, ctx.owner)
    return _json({"rows": [{
        "line": r.line, "kind": r.kind, "name": r.name, "phone": r.phone, "day": r.day, "start": r.start,
        "title": tr_title(ctx.salon.combo(r.services).title) if r.services else "", "guessed": r.guessed,
        "price": r.price, "note": r.note, "problem": r.problem,
    } for r in rows]})


# ── картинка для сторис ──────────────────────────────────────────────────


async def _jpeg(request: web.Request, limit: int) -> bytes:
    """Картинка телом запроса: приложение само уменьшает её и переводит в JPEG."""
    try:
        data = await request.clone(client_max_size=limit).read()
    except web.HTTPRequestEntityTooLarge:
        raise ApiError(413, _("Картинка слишком большая")) from None
    if not gallery.is_jpeg(data):
        raise ApiError(400, _("Не получилось открыть картинку — попробуйте другую"))
    return data


async def api_story(request: web.Request) -> web.Response:
    """Картинка «Свободные окошки»: прислать мастеру в чат (to=chat) или дать ссылку для истории Telegram."""
    ctx = _ctx(request)
    data = await _jpeg(request, gallery.MAX_STORY_BYTES)
    if request.query.get("to") == "chat":
        account = await ctx.db.account(ctx.salon.id)
        try:
            await ctx.bot.send_photo(ctx.uid, BufferedInputFile(data, "zabook.jpg"),
                                     caption=T.story_ready(await accounts.link(ctx.bot, account)))
        except TelegramAPIError as e:
            log.warning("Картинка для сторис не отправлена %s: %s", ctx.uid, e)
            raise ApiError(502, _("Не получилось прислать картинку. Откройте чат с ботом и нажмите «Начать».")) from None
        return _json({"ok": True})
    url = gallery.public_url(ctx.settings, f"/story/{request.app[STORIES].add(data)}.jpg")
    if url is None:
        raise ApiError(503, _("Сейчас не получится — пришлите картинку в чат"))
    return _json({"url": url})


async def api_story_style(request: web.Request) -> web.Response:
    """Запомнить вид картинки: в следующий раз она сразу будет такой."""
    ctx = _ctx(request)
    await ctx.db.set_story_style(ctx.salon.id, accounts.parse_story_style(await _body(request)))
    return _json({"ok": True})


def _image(data: bytes | None, cache: str) -> web.Response:
    """Адрес открыт всем, но имя картинки не подобрать."""
    if data is None:
        raise web.HTTPNotFound
    return web.Response(body=data, content_type="image/jpeg",
                        headers={"Cache-Control": cache, "X-Content-Type-Options": "nosniff"})


async def story_file(request: web.Request) -> web.Response:
    return _image(request.app[STORIES].get(request.match_info["name"]), "no-store")


async def api_subscribe(request: web.Request) -> web.Response:
    """Продлить подписку: счёт в Telegram Stars, а если оплата в боте выключена — просьба владельцу бота."""
    ctx = _ctx(request)
    account = await ctx.db.account(ctx.salon.id)
    if ctx.settings.root.subscription_stars:
        return _json({"invoice": await accounts.invoice_link(ctx.bot, ctx.settings, account)})
    if not await accounts.ask_to_extend(ctx.bot, ctx.db, ctx.settings, account):
        raise ApiError(503, _("Сейчас продлить не получится — попробуйте позже"))
    return _json({"asked": True})


# ── клиент ───────────────────────────────────────────────────────────────


async def api_client_slots(request: web.Request) -> web.Response:
    """Дни и свободное время под выбранные услуги — то же, что клиент видит в боте."""
    ctx = _ctx(request)
    combo = _combo(ctx, request.query.get("services", ""))
    schedule = await schedule_for(ctx.db, ctx.settings, ctx.salon, ctx.uid)
    if combo.duration > schedule.longest_day:
        raise ApiError(400, _("Столько услуг не поместится в один визит — уберите что-нибудь"))
    days = await slots.client_slots(ctx.db, ctx.settings, ctx.salon, combo, ctx.uid)
    waiting = {w.day: w.id for w in await _my_waits(ctx)}
    return _json({
        "days": [{"day": d.isoformat(), "starts": starts, "off": schedule.hours(d) is None,
                  "wait": waiting.get(d.isoformat()),   # уже в листе ожидания: номер, чтобы можно было выйти
                  "can_wait": not starts and slots.can_free_up(ctx.settings, schedule, combo, d)} for d, starts in days],
        "duration": combo.duration, "price": combo.price, "title": tr_title(combo.title),
    })


async def _my_waits(ctx: Ctx) -> list[Wait]:
    return await ctx.db.waits_of_user(ctx.uid, ctx.salon.id, ctx.today.isoformat())


async def api_client_wait(request: web.Request) -> web.Response:
    """«Сообщить, если освободится»: клиент встаёт в лист ожидания на занятый день."""
    ctx = _ctx(request)
    body = await _body(request)
    combo = _combo(ctx, body.get("services"))
    d = _parse_day(body.get("day"), ctx, ahead=ctx.settings.booking_days - 1)
    name, phone = await _save_contacts(ctx, body)
    try:
        await waitlist.join(ctx.db, ctx.settings, ctx.salon, user_id=ctx.uid, username=ctx.username,
                            combo=combo, d=d, name=name, phone=phone)
    except waitlist.CannotWait as e:
        raise ApiError(409, {
            "free": _("На этот день уже есть свободное время"),
            "many": _("Можно ждать не больше {n} дней сразу", n=waitlist.MAX_WAITS),
        }.get(e.reason, _("В этот день записаться не получится")), e.reason) from None
    return _json({"ok": True})


async def api_client_unwait(request: web.Request) -> web.Response:
    ctx = _ctx(request)
    await ctx.db.drop_wait(int(request.match_info["id"]), ctx.uid)
    return _json({"ok": True})


async def _save_contacts(ctx: Ctx, body: dict) -> tuple[str, str]:
    name = clean_name(str(body.get("name", "")))
    if not name:
        raise ApiError(400, _("Напишите имя — 2–40 букв"))
    phone = normalize_phone(str(body.get("phone", "")))
    if phone is None:
        raise ApiError(400, _("Проверьте номер телефона — например, +7 900 123-45-67"))
    await ctx.db.upsert_user(ctx.uid, ctx.username, ctx.full_name)
    await ctx.db.save_contacts(ctx.uid, name, phone)
    return name, phone


async def _client_booking(ctx: Ctx, b: Booking) -> dict:
    pay_to = await prepay.details_of(ctx.db, b) if b.status == "pending" else ""
    return {
        "discount": b.discount,
        "prepay": b.prepay if b.prepay_state in ("asked", "sent", "got") else 0,
        "prepay_state": b.prepay_state, "pay_until": b.pay_until,
        "pay_to": pay_to, "pay_copy": prepay.to_copy(pay_to), "pay_link": prepay.link_of(pay_to),
        "id": b.id, "day": b.day, "start": b.start_min, "end": b.end_min, "title": tr_title(b.service_title),
        "services": b.service_id.split(","), "price": b.price, "currency": currency_sign(b.currency),
        "duration": b.duration,
        "status": b.status, "cancelled_by": b.cancelled_by, "answer": b.client_answer,
        "name": b.client_name, "phone": b.phone,
    }


async def api_client_bookings(request: web.Request) -> web.Response:
    ctx = _ctx(request)
    now = now_local(ctx.settings.tz)
    key_now = (now.date().isoformat(), minutes_of(now))
    upcoming, history = [], []
    for b in await ctx.db.user_bookings(ctx.uid, ctx.salon.id):
        (upcoming if b.status in ACTIVE and (b.day, b.end_min) > key_now else history).append(b)
    upcoming.sort(key=lambda b: (b.day, b.start_min))
    return _json({
        "upcoming": [await _client_booking(ctx, b) for b in upcoming],
        "history": [await _client_booking(ctx, b) for b in history[:15]],
        "waits": [{"id": w.id, "day": w.day, "title": _wait_title(ctx, w)} for w in await _my_waits(ctx)],
        "paws": paws_json(await paws.paws_of(ctx.db, ctx.settings, ctx.uid)),
    })


def _wait_title(ctx: Ctx, w: Wait) -> str:
    combo = ctx.salon.combo(w.services.split(","))
    return tr_title(combo.title) if combo else ""


async def api_client_book(request: web.Request) -> web.Response:
    ctx = _ctx(request)
    body = await _body(request)
    combo = _combo(ctx, body.get("services"))
    d = _parse_day(body.get("day"), ctx, ahead=ctx.settings.booking_days - 1)
    start = body.get("start")
    if not isinstance(start, int):
        raise ApiError(400, _("Выберите время"))
    name, phone = await _save_contacts(ctx, body)
    try:
        booking = await actions.book_as_client(
            ctx.bot, ctx.db, ctx.settings, ctx.salon, user_id=ctx.uid, username=ctx.username,
            combo=combo, d=d, start=start, name=name, phone=phone, confirm_in_chat=True,
        )
    except actions.TooMany:
        limit = ctx.settings.max_active_per_user
        raise ApiError(409, _("У вас уже {n} активные записи — это максимум. Отмените одну, чтобы записаться снова.",
                              n=limit), "too_many") from None
    except actions.Closed:
        raise ApiError(409, T.closed_alert(ctx.salon), "closed") from None
    except SlotTaken:
        raise ApiError(409, _("Это время только что заняли — выберите другое"), "slot_taken") from None
    return _json({"booking": await _client_booking(ctx, booking)})


async def _own_booking(request: web.Request) -> Booking:
    ctx = _ctx(request)
    booking = await ctx.db.get_booking(int(request.match_info["id"]))
    if booking is None or booking.user_id != ctx.uid or booking.salon_id != ctx.salon.id:
        raise ApiError(404, _("Запись не найдена"))
    return booking


async def api_client_again(request: web.Request) -> web.Response:
    """Кнопка «Записаться снова» в чате: открываем мастера этой записи и говорим, какие были услуги."""
    ctx = _ctx(request)
    booking = await ctx.db.get_booking(int(request.match_info["id"]))
    if booking is None or booking.user_id != ctx.uid:
        raise ApiError(404, _("Запись не найдена"))
    if ctx.settings.accounts:
        await ctx.db.set_place(ctx.uid, booking.salon_id)
    await ctx.db.set_role(ctx.uid, "client")
    return _json({"services": booking.service_id.split(",")})


async def api_client_paid(request: web.Request) -> web.Response:
    """«Перевод сделан»: клиент отправил предоплату мастеру."""
    ctx, booking = _ctx(request), await _own_booking(request)
    if not await actions.mark_paid(ctx.bot, ctx.db, ctx.settings, booking):
        raise ApiError(409, _("Запись уже изменилась — обновите экран"))
    return _json({"booking": await _client_booking(ctx, await ctx.db.get_booking(booking.id))})


async def api_client_cancel(request: web.Request) -> web.Response:
    ctx, booking = _ctx(request), await _own_booking(request)
    if not await actions.cancel_by_client(ctx.bot, ctx.db, ctx.settings, ctx.salon, booking):
        raise ApiError(409, _("Эта запись уже неактивна"))
    return _json({"booking": await _client_booking(ctx, await ctx.db.get_booking(booking.id))})


# ── кабинет мастера ──────────────────────────────────────────────────────


async def api_days(request: web.Request) -> web.Response:
    """Расписание по дням: записи, свободные окна, закрытое время."""
    ctx = _ctx(request)
    d_from = _parse_day(request.query.get("from", ctx.today.isoformat()), ctx, past_ok=True)
    try:
        count = max(1, min(int(request.query.get("count", ctx.settings.booking_days)), 45))
    except ValueError:
        raise ApiError(400, _("Неверный запрос")) from None
    d_to = d_from + timedelta(days=count - 1)
    schedule = await load_schedule(ctx.db, ctx.salon, ctx.owner)
    everyone = await ctx.db.bookings_between(d_from.isoformat(), d_to.isoformat(), salon_id=ctx.salon.id)
    visible = await ctx.db.bookings_between(d_from.isoformat(), d_to.isoformat(), ctx.scope, salon_id=ctx.salon.id)
    visible_ids = {b.id for b in visible}
    elsewhere = await ctx.db.elsewhere(d_from.isoformat(), d_to.isoformat(), ctx.salon.id)
    waits = [w for w in await ctx.db.waits_of_salon(ctx.salon.id, d_from.isoformat(), d_to.isoformat())
             if ctx.scope is None or w.user_id == ctx.scope]
    now = now_local(ctx.settings.tz)
    step = ctx.settings.slot_step

    days = []
    for i in range(count):
        d = d_from + timedelta(days=i)
        iso = d.isoformat()
        hours = schedule.hours(d)
        blocked = schedule.blocked(d) if hours else []
        breaks = schedule.breaks_on(d)
        mine = [b for b in visible if b.day == iso]
        clients = [b for b in mine if not unanswered(b, ctx.settings.tz)]
        others = [(b.start_min, b.end_min) for b in everyone if b.day == iso and b.id not in visible_ids]
        away = [x for x in elsewhere if x.day == iso]   # этот же мастер занят в другом своём кабинете
        busy = [(b.start_min, b.end_min) for b in everyone if b.day == iso] + blocked + breaks
        busy += [(x.start_min, x.end_min) for x in away]
        free = free_windows(hours, busy) if hours else []
        if d == now.date():  # сегодня: свободное — только то, что ещё впереди
            cut = -(-minutes_of(now) // step) * step
            free = [(max(s, cut), e) for s, e in free if e - max(s, cut) >= step]
        elif d < now.date():
            free = []
        days.append({
            "day": iso,
            "hours": list(hours) if hours else None,
            "weekend": schedule.day_hours(d) is None,
            "day_off": iso in schedule.days_off,
            "bookings": [booking_json(b, ctx) for b in mine],
            "busy_other": [list(x) for x in others],
            "elsewhere": [[x.start_min, x.end_min, x.cabinet] for x in away],
            "blocked": [list(x) for x in blocked],
            "breaks": [list(x) for x in breaks],
            "free": [list(x) for x in free],
            "clients": sum(not b.no_show for b in clients),
            "revenue": sum(b.income for b in clients),
            "waiting": [w.name for w in waits if w.day == iso],
        })
    return _json({"days": days, "stats": await _stats(ctx)})


async def api_week(request: web.Request) -> web.Response:
    """График клиентов за любую неделю: листают назад и вперёд."""
    ctx = _ctx(request)
    return _json({"days": await _week(ctx, _parse_day(request.query.get("from"), ctx, past_ok=True))})


async def api_pending(request: web.Request) -> web.Response:
    ctx = _ctx(request)
    pending = await actions.open_requests(ctx.db, ctx.settings, ctx.scope)
    now = now_local(ctx.settings.tz)
    cancels = await ctx.db.fresh_cancels(now.date().isoformat(), minutes_of(now), ctx.scope, ctx.salon.id)
    return _json({"bookings": [booking_json(b, ctx) for b in pending],
                  "cancelled": [booking_json(b, ctx) for b in cancels],
                  "cabinets": (await _cabinets(ctx))["cabinets"]})


async def api_booking_action(request: web.Request) -> web.Response:
    ctx = _ctx(request)
    action = request.match_info["action"]
    booking = await ctx.db.get_booking(int(request.match_info["id"]))
    if booking is None or booking.salon_id != ctx.salon.id:   # о чужих записях даже не говорим, что они есть
        raise ApiError(404, _("Запись не найдена"))
    if not actions.can_manage(ctx.settings, ctx.uid, booking):
        raise ApiError(403, _("Это пример записи — им управлять нельзя"))
    if action == "seen":   # мастер посмотрел отмену: красная карточка больше не нужна
        await ctx.db.mark(booking.id, "cancel_seen")
        return _json({"ok": True})
    if action in ("confirm", "confirm-free", "decline"):   # confirm-free — без предоплаты, хотя она просилась
        changed = await actions.decide(ctx.bot, ctx.db, ctx.settings, ctx.salon, booking, action != "decline",
                                       prepaid=action == "confirm")
    elif action in ("no-show", "came"):
        changed = await actions.set_no_show(ctx.db, ctx.settings, booking, action == "no-show")
        ctx.no_shows[_key(booking)] += {"no-show": 1, "came": -1}[action] * changed
    elif action == "cancel":
        changed = await actions.cancel_by_master(ctx.bot, ctx.db, ctx.settings, ctx.salon, booking)
    else:
        raise ApiError(404, _("Неизвестное действие"))
    booking = await ctx.db.get_booking(booking.id)
    if not changed:
        raise ApiError(409, _("Время этой записи уже прошло") if unanswered(booking, ctx.settings.tz)
                       else _("Запись уже изменилась — обновите экран"))
    return _json({"booking": booking_json(booking, ctx), "stats": await _stats(ctx)})


def _combo(ctx: Ctx, ids: object):
    if isinstance(ids, str):
        ids = [x for x in ids.split(",") if x]
    if not isinstance(ids, list) or not ids:
        raise ApiError(400, _("Выберите хотя бы одну услугу"))
    combo = ctx.salon.combo(ids)
    if combo is None or len(combo.services) != len(set(ids)):
        raise ApiError(400, _("Такой услуги нет"))
    return combo


async def api_slots(request: web.Request) -> web.Response:
    ctx = _ctx(request)
    combo = _combo(ctx, request.query.get("services", ""))
    d = _parse_day(request.query.get("day"), ctx)
    starts = await actions.master_free_starts(ctx.db, ctx.settings, ctx.salon, ctx.uid, combo, d)
    return _json({"starts": starts, "duration": combo.duration, "price": combo.price,
                  "title": tr_title(combo.title)})


async def api_create_booking(request: web.Request) -> web.Response:
    ctx = _ctx(request)
    body = await _body(request)
    combo = _combo(ctx, body.get("services"))
    d = _parse_day(body.get("day"), ctx)
    start = body.get("start")
    if not isinstance(start, int):
        raise ApiError(400, _("Выберите время"))
    name = clean_name(str(body.get("name", "")))
    if not name:
        raise ApiError(400, _("Укажите имя клиента"))
    raw_phone = str(body.get("phone", "")).strip()
    phone = normalize_phone(raw_phone) if raw_phone else ""
    if phone is None:
        raise ApiError(400, _("Проверьте номер телефона"))
    try:
        booking = await actions.create_manual(ctx.db, ctx.settings, ctx.salon, ctx.uid, combo, d, start, name, phone)
    except actions.Closed:
        raise ApiError(402, _("Подписка закончилась — продлите её, чтобы добавлять записи"), "over") from None
    except SlotTaken:
        raise ApiError(409, _("Это время уже занято — выберите другое")) from None
    return _json({"booking": booking_json(booking, ctx), "stats": await _stats(ctx)})


async def api_clients(request: web.Request) -> web.Response:
    """Клиенты из истории записей: контакты, число визитов, сумма, ближайший визит."""
    ctx = _ctx(request)
    d0 = ctx.today.isoformat()
    card = await paws.active_card(ctx.db, ctx.settings)
    clients: dict[str, dict] = {}
    visits: dict[str, list[Booking]] = {}   # для карты с лапками
    for b in await ctx.db.bookings_in_scope(ctx.scope, ALL_STATUSES, ctx.salon.id):
        key = _key(b)
        c = clients.setdefault(key, {
            "key": key, "name": b.shown_name, "phone": b.phone, "username": b.username,
            "telegram": False, "chat": 0, "visits": 0, "spent": 0, "last": None, "next": None, "sample": b.is_demo_sample,
            "history": [], "note": ctx.notes.get(key, ""), "no_shows": 0,
        })
        c["username"] = c["username"] or b.username
        c["telegram"] = c["telegram"] or b.user_id > 0
        if b.user_id > 0 and ctx.salon.id:
            c["chat"] = c["chat"] or b.id     # по этой записи открываем переписку
        if b.status in ACTIVE:
            visits.setdefault(key, []).append(b)
        if b.no_show:
            c["no_shows"] += 1
            c["spent"] += b.income
        elif b.status in ACTIVE and not unanswered(b, ctx.settings.tz):   # без ответа — визита не было
            c["visits"] += 1
            c["spent"] += b.price
            if b.day >= d0:
                if c["next"] is None or (b.day, b.start_min) < (c["next"]["day"], c["next"]["start"]):
                    c["next"] = {"day": b.day, "start": b.start_min, "id": b.id}
            elif c["last"] is None:
                c["last"] = b.day
        if len(c["history"]) < 20:
            c["history"].append(booking_json(b, ctx))
    for key, (name, phone) in (await ctx.db.known_clients(ctx.salon.id)).items() if ctx.salon.id else ():
        clients.setdefault(key, {   # перенесены из заметок, записей ещё не было
            "key": key, "name": name, "phone": phone, "username": None, "telegram": False, "chat": 0,
            "visits": 0, "spent": 0,
            "last": None, "next": None, "sample": False, "history": [], "note": ctx.notes.get(key, ""), "no_shows": 0,
        })
    if card:
        now = paws.now_key(ctx.settings)
        for key, c in clients.items():
            c["paws"] = paws_json(paws.count(card, visits.get(key, ()), now))
    result = sorted(clients.values(), key=lambda c: (c["next"] is None, c["name"].lower()))
    return _json({"clients": result})


async def api_note(request: web.Request) -> web.Response:
    """Заметка о клиенте: аллергия, любимая форма, номер цвета. Видит только мастер."""
    ctx = _ctx(request)
    body = await _body(request)
    client, note = body.get("client"), body.get("note")
    if not isinstance(client, str) or not re.fullmatch(r"p\d{5,15}|n.{1,60}", client) or not isinstance(note, str):
        raise ApiError(400, _("Неверный запрос"))
    note = note.strip()[:NOTE_LIMIT]
    await ctx.db.set_note(ctx.owner, client, note)
    return _json({"client": client, "note": note})


# ── переписка клиента и мастера ──────────────────────────────────────────
# /api/chats/… — кабинет мастера, /api/client/chat — клиент и мастер, который у него сейчас открыт


async def _unread(ctx: Ctx, side: str) -> int:
    """Мастеру — в скольких переписках есть новое, клиенту — сколько новых сообщений от этого мастера."""
    if not ctx.salon.id:
        return 0
    if side == "master":
        return await ctx.db.chats_unread(ctx.salon.id)
    chat = await ctx.db.chat_with(ctx.salon.id, ctx.uid)
    return await ctx.db.chat_unread(chat, "client") if chat else 0


def _chat_side(request: web.Request) -> str:
    return "client" if request.path.startswith("/api/client/") else "master"


async def _own_chat(request: web.Request) -> Chat | None:
    """Переписка, которую открыли. У клиента её может ещё не быть."""
    ctx = _ctx(request)
    if not ctx.salon.id:   # демо: писать некому
        raise ApiError(404, _("Переписка не найдена"))
    if _chat_side(request) == "client":
        return await ctx.db.chat_with(ctx.salon.id, ctx.uid)
    chat = await ctx.db.chat(int(request.match_info["id"]))
    if chat is None or chat.salon_id != ctx.salon.id:
        raise ApiError(404, _("Переписка не найдена"))
    return chat


def _at(iso: str) -> int:
    return int(datetime.fromisoformat(iso).timestamp())


async def _chat_json(ctx: Ctx, side: str, chat: Chat | None, after: int = 0, before: int = 0) -> dict:
    title = ctx.salon.name if side == "client" else chat.name
    if chat is None:
        return {"id": 0, "name": title, "messages": [], "more": False, "read": 0, "block": False, "refused": False, "muted": False}
    gone, them = chat.of(side, "gone"), chats.other(side)
    found = await ctx.db.chat_messages(chat.id, max(after, gone), before, chats.PAGE + 1)
    return {
        "id": chat.id, "name": title,
        "messages": [{"id": m.id, "mine": m.side == side, "text": m.text, "at": _at(m.created_at)} for m in found[-chats.PAGE:]],
        "more": not after and len(found) > chats.PAGE,
        "read": chat.of(them, "read"),                       # до какого сообщения прочитал второй человек
        "block": bool(chat.of(side, "block")), "refused": bool(chat.of(them, "block")), "muted": bool(chat.of(side, "mute")),
    }


async def api_chats(request: web.Request) -> web.Response:
    ctx = _ctx(request)
    rows = await ctx.db.chats_of(ctx.salon.id) if ctx.salon.id else []
    return _json({"chats": [{
        "id": r["chat"].id, "name": r["chat"].name, "unread": r["unread"], "block": bool(r["chat"].master_block),
        "muted": bool(r["chat"].master_mute), "text": r["last"].text[:120], "mine": r["last"].side == "master", "at": _at(r["last"].created_at),
    } for r in rows], "unread": sum(r["unread"] > 0 for r in rows)})


async def api_unread(request: web.Request) -> web.Response:
    return _json({"unread": await _unread(_ctx(request), _chat_side(request))})


async def api_chat_start(request: web.Request) -> web.Response:
    """Мастер нажал «Написать» в карточке клиента или записи."""
    ctx = _ctx(request)
    number = (await _body(request)).get("booking")
    booking = await ctx.db.get_booking(number) if isinstance(number, int) and not isinstance(number, bool) else None
    if booking is None or not ctx.salon.id or booking.salon_id != ctx.salon.id:
        raise ApiError(404, _("Запись не найдена"))
    if booking.user_id <= 0:
        raise ApiError(400, _("Этот клиент записан без Telegram — написать ему здесь нельзя"))
    return _json({"id": (await ctx.db.open_chat(ctx.salon.id, booking.user_id, booking.client_name)).id})


def _pages(request: web.Request) -> tuple[int, int]:
    """?after= — только новее, ?before= — только старше этого сообщения."""
    after, before = (int(raw) if (raw := request.query.get(k) or "0").isdecimal() else 0 for k in ("after", "before"))
    return after, before


def _chat_text(raw: object) -> str:
    text = chats.clean(raw)
    if not text:
        raise ApiError(400, _("Напишите сообщение"))
    if len(text) > chats.MAX_TEXT:
        raise ApiError(400, _("Слишком длинный текст"))
    return text


async def api_chat(request: web.Request) -> web.Response:
    """Сообщения: последние, новые (?after=) или более старые (?before=). Всё, что показали, считается прочитанным."""
    ctx, side, chat = _ctx(request), _chat_side(request), await _own_chat(request)
    after, before = _pages(request)
    data = await _chat_json(ctx, side, chat, after, before)
    if chat and not before:
        await request.app[CHATS].seen(chat, side, max([chat.of(side, "read"), *(m["id"] for m in data["messages"])]))
    return _json(data)


async def api_chat_send(request: web.Request) -> web.Response:
    ctx, side, chat = _ctx(request), _chat_side(request), await _own_chat(request)
    text = _chat_text((await _body(request)).get("text"))
    if chat is None:
        profile = await ctx.db.get_user(ctx.uid)
        await ctx.db.upsert_user(ctx.uid, ctx.username, ctx.full_name)
        chat = await ctx.db.open_chat(ctx.salon.id, ctx.uid, (profile.name if profile else None) or ctx.full_name)
    try:
        message_id = await request.app[CHATS].send(ctx.settings, chat, side, text)
    except chats.Refused as e:
        raise ApiError(429 if e.reason == "often" else 409, {
            "blocked": _("Вы заблокировали этого человека. Разблокируйте, чтобы написать."),
            "refused": _("Этот человек не принимает ваши сообщения"),
            "away": _("Мастер сейчас не принимает сообщения"),
            "often": _("Слишком много сообщений подряд. Подождите минуту."),
        }[e.reason], e.reason) from None
    return _json({"id": chat.id, "message": {"id": message_id, "mine": True, "text": text, "at": int(time.time())}})


async def api_support(request: web.Request) -> web.Response:
    """Переписка с поддержкой — в том же виде, что и чат с мастером."""
    ctx = _ctx(request)
    after, before = _pages(request)
    found = await ctx.db.support_messages(ctx.uid, after, before, chats.PAGE + 1)
    if not before:
        await ctx.db.support_seen(ctx.uid)
    return _json({
        "id": 0, "name": _("Поддержка"), "block": False, "refused": False, "muted": False,
        "messages": [{"id": m.id, "mine": m.side == "user", "text": m.text, "at": _at(m.created_at)} for m in found[-chats.PAGE:]],
        "more": not after and len(found) > chats.PAGE, "read": await ctx.db.support_read(ctx.uid),
    })


async def api_support_send(request: web.Request) -> web.Response:
    ctx = _ctx(request)
    text = _chat_text((await _body(request)).get("text"))
    await ctx.db.upsert_user(ctx.uid, ctx.username, ctx.full_name)
    user = User(id=ctx.uid, is_bot=False, first_name=ctx.full_name or ctx.first_name, username=ctx.username)
    try:
        _ticket, message_id = await support.ask(ctx.bot, ctx.db, ctx.settings, user, text)
    except support.TooOften:
        raise ApiError(429, _("Слишком много сообщений подряд. Подождите несколько минут."), "often") from None
    except support.Nowhere:
        raise ApiError(503, _("Сейчас отправить не получилось. Попробуйте чуть позже.")) from None
    return _json({"message": {"id": message_id, "mine": True, "text": text, "at": int(time.time())}})


async def api_terms(request: web.Request) -> web.Response:
    lang = request.query.get("lang")   # страницу можно читать на другом языке, не меняя язык приложения
    with use_lang(lang if lang in LANGS else get_lang()):
        return _json({"html": legal.body(_ctx(request).settings)})


async def terms_page(request: web.Request) -> web.Response:
    """Условия в браузере: ссылка для профиля бота, открывается без Telegram."""
    lang = request.query.get("lang") or lang_from_code(request.headers.get("Accept-Language"))
    html = legal.page(request.app[SETTINGS], lang if lang in LANGS else DEFAULT_LANG, request.app[ASSET_VERSION])
    return web.Response(text=html, content_type="text/html", headers=NO_CACHE)


async def api_chat_update(request: web.Request) -> web.Response:
    """Заблокировать или разблокировать, выключить или включить уведомления — только со своей стороны."""
    ctx, side, chat = _ctx(request), _chat_side(request), await _own_chat(request)
    body = await _body(request)
    changes = {f"{side}_{what}": int(body[key]) for key, what in (("block", "block"), ("muted", "mute")) if isinstance(body.get(key), bool)}
    if not changes:
        raise ApiError(400, _("Неверный запрос"))
    if chat is None:
        chat = await ctx.db.open_chat(ctx.salon.id, ctx.uid, ctx.full_name)
    await ctx.db.set_chat(chat.id, **changes)
    return _json({"ok": True})


async def api_chat_delete(request: web.Request) -> web.Response:
    """Удалить переписку у себя: у второго человека она остаётся."""
    ctx, side, chat = _ctx(request), _chat_side(request), await _own_chat(request)
    if chat:
        await request.app[CHATS].seen(chat, side, chat.of(side, "read"))   # убрать уведомление, если висит
        await ctx.db.forget_chat(chat.id, side)
    return _json({"ok": True})


async def api_chat_open(request: web.Request) -> web.Response:
    """Кнопка «Ответить» под уведомлением: открываем того мастера или тот кабинет, о котором речь."""
    ctx = _ctx(request)
    chat, side = await ctx.db.chat(int(request.match_info["id"])), (await _body(request)).get("side")
    mine = chat is not None and (chat.user_id == ctx.uid if side == "client"
                                 else side == "master" and chat.salon_id in {a.id for a in await ctx.db.accounts_of(ctx.uid)})
    if not mine:
        raise ApiError(404, _("Переписка не найдена"))
    await ctx.db.set_place(ctx.uid, chat.salon_id)
    await ctx.db.set_role(ctx.uid, side)
    return _json({"ok": True})


async def api_schedule(request: web.Request) -> web.Response:
    return _json(await _schedule_json(_ctx(request)))


async def api_schedule_week(request: web.Request) -> web.Response:
    """Время обычного дня и все семь дней недели одним запросом."""
    ctx = _ctx(request)
    body = await _body(request)
    try:
        await set_week(ctx.db, ctx.owner, body.get("usual"), body.get("days"))
    except ScheduleError as e:
        raise ApiError(400, str(e)) from None
    log.info("График %s, рабочие дни: %s", ctx.owner, [wd for wd, x in enumerate(body["days"]) if x])
    return _json(await _schedule_json(ctx))


async def api_schedule_day(request: web.Request) -> web.Response:
    """Одна дата: shift — свои часы и перерывы, null — выходной."""
    ctx = _ctx(request)
    body = await _body(request)
    d = _parse_day(body.get("day"), ctx)
    if "shift" not in body:
        raise ApiError(400, _("Неверный запрос"))
    try:
        shift = parse_shift(body["shift"]) if body["shift"] is not None else None
    except ScheduleError as e:
        raise ApiError(400, str(e)) from None
    await set_day(ctx.db, ctx.owner, await load_schedule(ctx.db, ctx.salon, ctx.owner), d, shift)
    log.info("График %s, дата %s: %s", ctx.owner, d, shift)
    return _json(await _schedule_json(ctx))


async def api_schedule_reset(request: web.Request) -> web.Response:
    ctx = _ctx(request)
    if not ctx.sandbox:
        raise ApiError(400, _("Сбросить можно только демо-копию графика"))
    await ctx.db.reset_schedule(ctx.owner)
    return _json(await _schedule_json(ctx))


# ── статика ──────────────────────────────────────────────────────────────

NO_CACHE = {"Cache-Control": "no-cache"}


def _asset_version() -> str:
    """Меняется при каждом изменении файлов приложения — Telegram не покажет старую версию из кэша."""
    digest = hashlib.sha1()
    for name in ("app.js", "app.css", "android.css", "legal.css", "icon.png", "cat.js", "scene.js", "story.js", "i18n.js"):
        digest.update((WEBAPP_DIR / name).read_bytes())
    for font in sorted((WEBAPP_DIR / "fonts").glob("*.woff2")):
        digest.update(font.read_bytes())
    return digest.hexdigest()[:10]


async def index(request: web.Request) -> web.Response:
    html = (WEBAPP_DIR / "index.html").read_text(encoding="utf-8").replace("{{v}}", request.app[ASSET_VERSION])
    return web.Response(text=html, content_type="text/html", headers=NO_CACHE)


async def health(request: web.Request) -> web.Response:
    return web.Response(text="ok")


def create_web_app(bot: Bot, db: Database, settings: Settings, salon: Salon) -> web.Application:
    app = web.Application(middlewares=[api_middleware], client_max_size=64 * 1024)
    app[BOT], app[DB], app[SETTINGS], app[SALON], app[ASSET_VERSION] = bot, db, settings, salon, _asset_version()
    app[STORIES] = gallery.Stories()
    app[CHATS] = chats.Chats(bot, db)
    r = app.router
    r.add_get("/", index)
    r.add_get("/health", health)
    r.add_get("/terms", terms_page)
    r.add_static("/static", WEBAPP_DIR, append_version=False)
    r.add_get(r"/story/{name:[\w-]+}.jpg", story_file)
    r.add_get("/api/bootstrap", api_bootstrap)
    r.add_put("/api/role", api_role)
    r.add_put("/api/settings", api_settings)
    # аккаунты мастеров
    r.add_put("/api/place", api_place)
    r.add_get("/api/signup", api_signup_form)
    r.add_post("/api/signup", api_signup)
    r.add_post("/api/enter", api_enter)
    r.add_put("/api/account", account_only(api_account_update))
    r.add_delete("/api/account", account_only(api_account_close))
    r.add_post("/api/account/subscribe", account_only(api_subscribe))
    r.add_get("/api/account/key", account_only(api_key))
    r.add_post("/api/account/key", account_only(api_key))
    r.add_post("/api/account/services", account_only(api_service_add))
    r.add_put(r"/api/account/services/{id:\d+}", account_only(api_service_update))
    r.add_delete(r"/api/account/services/{id:\d+}", account_only(api_service_delete))
    r.add_put("/api/account/paws", account_only(api_paws))
    r.add_put("/api/account/prepay", account_only(api_prepay))
    r.add_get("/api/account/fill", account_only(api_fill))
    r.add_post("/api/account/fill", account_only(api_fill))
    r.add_post("/api/account/import", account_only(api_import))
    r.add_post("/api/account/story", account_only(api_story))
    r.add_put("/api/account/story-style", account_only(api_story_style))
    # клиент
    r.add_get("/api/client/slots", api_client_slots)
    r.add_post("/api/client/waits", api_client_wait)
    r.add_delete(r"/api/client/waits/{id:\d+}", api_client_unwait)
    r.add_get("/api/client/bookings", api_client_bookings)
    r.add_post("/api/client/bookings", api_client_book)
    r.add_post(r"/api/client/bookings/{id:\d+}/again", api_client_again)
    r.add_post(r"/api/client/bookings/{id:\d+}/paid", api_client_paid)
    r.add_post(r"/api/client/bookings/{id:\d+}/cancel", api_client_cancel)
    # переписка
    r.add_get("/api/client/chat", api_chat)
    r.add_post("/api/client/chat", api_chat_send)
    r.add_put("/api/client/chat", api_chat_update)
    r.add_delete("/api/client/chat", api_chat_delete)
    r.add_get("/api/client/unread", api_unread)
    r.add_get("/api/chats", master_only(api_chats))
    r.add_post("/api/chats", master_only(api_chat_start))
    r.add_get("/api/unread", master_only(api_unread))
    r.add_get(r"/api/chats/{id:\d+}", master_only(api_chat))
    r.add_post(r"/api/chats/{id:\d+}", master_only(api_chat_send))
    r.add_put(r"/api/chats/{id:\d+}", master_only(api_chat_update))
    r.add_delete(r"/api/chats/{id:\d+}", master_only(api_chat_delete))
    r.add_post(r"/api/chat-open/{id:\d+}", api_chat_open)
    r.add_get("/api/support", api_support)
    r.add_post("/api/support", api_support_send)
    r.add_get("/api/terms", api_terms)
    # мастер
    r.add_get("/api/days", master_only(api_days))
    r.add_get("/api/week", master_only(api_week))
    r.add_get("/api/pending", master_only(api_pending))
    r.add_post(r"/api/bookings/{id:\d+}/{action}", master_only(api_booking_action))
    r.add_get("/api/slots", master_only(api_slots))
    r.add_post("/api/bookings", master_only(api_create_booking))
    r.add_get("/api/clients", master_only(api_clients))
    r.add_put("/api/clients/note", master_only(api_note))
    r.add_get("/api/schedule", master_only(api_schedule))
    r.add_put("/api/schedule/week", master_only(api_schedule_week))
    r.add_put("/api/schedule/day", master_only(api_schedule_day))
    r.add_post("/api/schedule/reset", master_only(api_schedule_reset))
    return app


async def start_web(bot: Bot, db: Database, settings: Settings, salon: Salon) -> web.AppRunner:
    runner = web.AppRunner(create_web_app(bot, db, settings, salon), access_log=None)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", settings.web_port).start()
    log.info("Мини-приложение: порт %s, адрес %s", settings.web_port, settings.webapp_url or "не задан")
    return runner
