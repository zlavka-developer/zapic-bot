"""Аккаунты мастеров в чате: оплата подписки, продление владельцем бота, список мастеров."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message, PreCheckoutQuery

from .. import accounts as A
from .. import keyboards as K
from .. import texts as T
from ..config import Settings
from ..db import Database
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
    account = await A.paid_account(db, query.invoice_payload, query.from_user.id)
    stars = settings.root.subscription_stars
    if account is None or query.currency != "XTR" or not stars or query.total_amount != stars:
        return await query.answer(ok=False, error_message=_("Счёт устарел. Откройте «Подписку» в кабинете ещё раз."))
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def on_paid(message: Message, db: Database, settings: Settings) -> None:
    """Первый платёж и каждое автоматическое продление."""
    pay = message.successful_payment
    account = await A.paid_account(db, pay.invoice_payload, message.from_user.id)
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
