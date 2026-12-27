"""Настройки: язык (у каждого свой) и часовой пояс графика (его меняет мастер)."""

from __future__ import annotations

from dataclasses import replace

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from .. import keyboards as K
from ..config import Settings
from ..db import Database
from ..emoji import E
from ..i18n import LANG_NAMES, LANGS, _, get_lang, set_lang
from ..profile import apply_chat_language
from ..schedule import is_sandbox, owner_for
from ..timezones import CITY, options, tz_label, zone
from ..ui import remove_reply_keyboard, show
from ..utils import hm, minutes_of, now_local
from .states import BookingForm

router = Router(name="settings")


def _can_set_tz(settings: Settings, uid: int) -> bool:
    return settings.can_open_panel(uid)


def settings_text(settings: Settings, uid: int) -> str:
    lines = [f"{E.gear} <b>" + _("Настройки") + "</b>", "",
             f"{E.chat_ok} " + _("Язык: {lang}", lang=LANG_NAMES[get_lang()])]
    if _can_set_tz(settings, uid):
        now = minutes_of(now_local(settings.tz))
        lines.append(f"{E.clock} " + _("Часовой пояс: {tz}", tz=tz_label(settings.tz))
                     + " · " + _("сейчас {time}", time=hm(now)))
        lines += ["", _("В этом поясе заданы часы работы и свободное время для клиентов, по нему же "
                        "приходят напоминания.")]
        if is_sandbox(owner_for(settings, uid)):
            lines.append(f"{E.robot} <i>" + _("Демо: пояс меняется только в вашей копии графика.") + "</i>")
    lines += ["", _("Выберите язык:")]
    return "\n".join(lines)


def settings_markup(settings: Settings, uid: int):
    tz_text = tz_label(settings.tz) if _can_set_tz(settings, uid) else None
    return K.settings_kb(get_lang(), tz_text, K.ib(_("Назад"), E.back, cb=K.Menu(action="home")))


async def render(event: Message | CallbackQuery, settings: Settings, prefix: str = "") -> None:
    uid = event.from_user.id
    text = settings_text(settings, uid)
    await show(event, (prefix + "\n\n" + text) if prefix else text, settings_markup(settings, uid))


@router.message(Command("settings", "language", "lang"))
async def cmd_settings(message: Message, state: FSMContext, settings: Settings) -> None:
    if await state.get_state() == BookingForm.phone.state:
        await remove_reply_keyboard(message.bot, message.chat.id)
    await state.clear()
    await render(message, settings)


@router.callback_query(K.Cfg.filter(F.action == "menu"))
async def on_menu(cb: CallbackQuery, settings: Settings) -> None:
    await render(cb, settings)
    await cb.answer()


@router.callback_query(K.Cfg.filter(F.action == "lang"))
async def on_lang(cb: CallbackQuery, callback_data: K.Cfg, db: Database, settings: Settings) -> None:
    lang = callback_data.value
    if lang not in LANGS:
        return await cb.answer()
    await db.set_lang(cb.from_user.id, lang)
    set_lang(lang)   # остаток этого апдейта — уже на новом языке
    await apply_chat_language(cb.bot, settings, cb.from_user.id)
    await render(cb, settings, prefix=f"{E.check_circle} " + _("Готово: язык — {lang}.", lang=LANG_NAMES[lang]))
    await cb.answer()


@router.callback_query(K.Cfg.filter(F.action == "tz"))
async def on_tz_list(cb: CallbackQuery, settings: Settings) -> None:
    if not _can_set_tz(settings, cb.from_user.id):
        return await cb.answer(_("Часовой пояс меняет мастер"), show_alert=True)
    text = (f"{E.clock} <b>" + _("Часовой пояс") + "</b>\n\n"
            + _("Сейчас: {tz}", tz=tz_label(settings.tz)) + "\n\n"
            + _("Выберите город в том же поясе, что и салон. Часы работы останутся прежними "
                "(например, 10:00–20:00) — но уже по новому местному времени."))
    await show(cb, text, K.timezones_kb(options(), settings.tz.key))
    await cb.answer()


@router.callback_query(K.Cfg.filter(F.action == "tzset"))
async def on_tz_set(cb: CallbackQuery, callback_data: K.Cfg, db: Database, settings: Settings) -> None:
    uid = cb.from_user.id
    if not _can_set_tz(settings, uid):
        return await cb.answer(_("Часовой пояс меняет мастер"), show_alert=True)
    if callback_data.value not in CITY or zone(callback_data.value) is None:
        return await cb.answer()
    await db.set_tz(owner_for(settings, uid), callback_data.value)
    settings = replace(settings, tz=zone(callback_data.value))
    await render(cb, settings, prefix=f"{E.check_circle} " + _("Часовой пояс: {tz}", tz=tz_label(settings.tz)))
    await cb.answer(_("Сохранено"))
