"""Аккаунты мастеров в чате: оплата подписки, продление владельцем бота, список мастеров."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message, PreCheckoutQuery

from .. import accounts as A
from .. import backup
from .. import keyboards as K
from .. import texts as T
from ..config import Settings
from ..db import Database
from ..emoji import E
from ..i18n import _
from ..places import open_account
from ..ui import safe_send, speaking_to
from ..utils import esc

router = Router(name="accounts")
log = logging.getLogger(__name__)


# ── владелец бота ────────────────────────────────────────────────────────


@router.message(Command("masters"))
async def cmd_masters(message: Message, db: Database, settings: Settings) -> None:
    if not settings.root.is_admin(message.from_user.id):
        return await message.answer(_("Команда доступна только владельцу бота."))
    rows = []
    for account in await db.accounts():
        place, _salon = await open_account(db, settings, account)
        rows.append((account, A.subscription(place, account)))
    payable = [(a.id, a.name) for a, state in rows if state["state"] != "free"][:20]
    await message.answer(T.admin_accounts(rows, len(rows)), reply_markup=K.admin_accounts_kb(payable))


@router.message(Command("key"))
async def cmd_key(message: Message, command: CommandObject, db: Database, settings: Settings) -> None:
    """Мастер потерял и Telegram, и ключ: владелец бота делает новый ключ и сам передаёт его мастеру."""
    if not settings.root.is_admin(message.from_user.id):
        return await message.answer(_("Команда доступна только владельцу бота."))
    number = (command.args or "").strip().lstrip("№#")
    account = await db.account(int(number)) if number.isdecimal() and len(number) < 12 else None
    if account is None:
        return await message.answer(_("Напишите номер кабинета, например: /key 5. Номера — в /masters."))
    key = A.make_key()
    await db.set_key(account.id, key)
    await message.answer(T.admin_new_key(account, key))


# ── копия данных ─────────────────────────────────────────────────────────


@router.message(Command("backup"))
async def cmd_backup(message: Message, db: Database, settings: Settings) -> None:
    if not settings.root.is_admin(message.from_user.id):
        return await message.answer(_("Команда доступна только владельцу бота."))
    if not settings.root.backup_password:
        return await message.answer(_("Копии выключены: на сервере не задан BACKUP_PASSWORD."))
    await backup.send(message.bot, db, settings, message.from_user.id)


@router.message(Command("restore"))
async def cmd_restore(message: Message, db: Database, settings: Settings) -> None:
    """Ответ командой /restore на файл копии: сначала показываем, что в нём, и только потом меняем данные."""
    if not settings.root.is_admin(message.from_user.id):
        return await message.answer(_("Команда доступна только владельцу бота."))
    source = message.reply_to_message
    if source is None or source.document is None:
        return await message.answer(_("Ответьте этой командой на файл с копией."))
    try:
        info = await backup.look(message.bot, settings, source.document)
    except backup.BadCopy as e:
        return await message.answer(f"{E.warning} {esc(str(e))}")
    now = await db.totals()
    await source.reply(T.restore_ask(info, now), reply_markup=K.restore_kb())


@router.callback_query(K.Adm.filter(F.action == "restore"))
async def on_restore(cb: CallbackQuery, db: Database, settings: Settings) -> None:
    source = cb.message.reply_to_message if isinstance(cb.message, Message) else None
    if not settings.root.is_admin(cb.from_user.id) or source is None or source.document is None:
        return await cb.answer(_("Кнопка устарела — откройте меню заново: /start"), show_alert=True)
    await cb.answer()
    await cb.message.edit_reply_markup(reply_markup=None)   # второе нажатие ничего не сделает
    try:
        info = await backup.restore(cb.bot, db, settings, source.document, cb.from_user.id)
    except backup.BadCopy as e:
        return await cb.message.answer(f"{E.warning} {esc(str(e))}")
    await cb.message.answer(T.restored(info))


@router.callback_query(K.Adm.filter(F.action == "extend"))
async def on_extend(cb: CallbackQuery, callback_data: K.Adm, db: Database, settings: Settings) -> None:
    account = await db.account(callback_data.id) if settings.root.is_admin(cb.from_user.id) else None
    if account is None:
        return await cb.answer(_("Команда доступна только владельцу бота."), show_alert=True)
    account = await A.extend(cb.bot, db, settings, account)
    place, _salon = await open_account(db, settings, account)
    await cb.answer(f"{account.name}: " + T.subscription_state(A.subscription(place, account)), show_alert=True)


# ── оплата в Telegram Stars ──────────────────────────────────────────────


@router.pre_checkout_query()
async def on_pre_checkout(query: PreCheckoutQuery, db: Database, settings: Settings) -> None:
    account = await A.invoice_account(db, query.invoice_payload)
    stars = settings.root.subscription_stars
    if account is None or account.user_id != query.from_user.id or query.currency != "XTR" or not stars or query.total_amount != stars:
        return await query.answer(ok=False, error_message=_("Счёт устарел. Откройте «Подписку» в кабинете ещё раз."))
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def on_paid(message: Message, db: Database, settings: Settings) -> None:
    """Первый платёж и каждое автоматическое продление.

    Хозяина здесь не проверяем: деньги уже списаны, а продление приходит с того Telegram, где подписку
    оформили, — даже если кабинет с тех пор перешёл по ключу на другой.
    """
    pay = message.successful_payment
    account = await A.invoice_account(db, pay.invoice_payload)
    if account is None:
        return log.error("Платёж %s без аккаунта: %s", pay.telegram_payment_charge_id, pay.invoice_payload)
    if pay.subscription_expiration_date:
        until = datetime.fromtimestamp(pay.subscription_expiration_date, timezone.utc)
    else:
        until = datetime.now(timezone.utc) + timedelta(days=A.SUBSCRIPTION_DAYS)
    until += timedelta(days=1)   # запас, чтобы запись не закрылась, пока Telegram списывает продление
    if await db.add_payment(pay.telegram_payment_charge_id, account.id, message.from_user.id, pay.total_amount,
                            until.isoformat(timespec="seconds")):
        await A.extend(message.bot, db, settings, account, until=until)


@router.message(Command("paysupport"))
async def cmd_pay_support(message: Message, command: CommandObject, db: Database, settings: Settings) -> None:
    """Вопросы по оплате: Telegram требует эту команду от ботов, которые берут деньги."""
    text = (command.args or "").strip()[:1000]
    if not text:
        return await message.answer(T.pay_support())
    user = message.from_user
    who = f'<a href="tg://user?id={user.id}">{esc(user.full_name)}</a>'
    for admin_id in sorted(settings.root.admin_ids):
        async with speaking_to(db, admin_id):
            await safe_send(message.bot, admin_id, "💳 " + _("Вопрос по оплате от {name}", name=who) + f":\n\n{esc(text)}")
    await message.answer(T.pay_support_sent())
