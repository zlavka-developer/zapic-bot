"""Поддержка в чате: вопрос человека и ответ владельца из группы. Сама логика — в bot/support.py."""

from __future__ import annotations

import time

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import JOIN_TRANSITION, ChatMemberUpdatedFilter, Command, CommandObject, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, ChatMemberUpdated, Message

from .. import keyboards as K
from .. import support
from .. import texts as T
from ..chats import MAX_TEXT
from ..config import Settings
from ..db import Database
from ..i18n import _
from .states import SupportForm

staff = Router(name="support-staff")     # группа поддержки и личка владельца
router = Router(name="support")          # чат с ботом у любого человека


async def _first_of_album(state: FSMContext, message: Message, form) -> bool:
    """Альбом приходит несколькими сообщениями: ждём остальные, но заголовок пишем один раз."""
    album = message.media_group_id
    if album and (await state.get_data()).get("album") == album:
        return False
    data = await state.get_data()
    await state.clear()
    if album:
        await state.set_state(form)
        await state.set_data({**data, "album": album})
    return True


def _fits(message: Message) -> bool:
    return bool(message.text and not message.text.startswith("/")) or message.content_type in support.MEDIA


# ── ответ ────────────────────────────────────────────────────────────────


@staff.callback_query(K.Sup.filter())
async def on_answer(cb: CallbackQuery, callback_data: K.Sup, state: FSMContext, db: Database, settings: Settings) -> None:
    ticket = await db.ticket(callback_data.id)
    if ticket is None or not isinstance(cb.message, Message) or not support.is_staff_chat(settings, cb.message):
        return await cb.answer(_("Кнопка устарела — откройте меню заново: /start"), show_alert=True)
    if not await support.may_answer(cb.bot, settings, cb):
        return await cb.answer(_("Отвечать могут только администраторы группы."), show_alert=True)
    prompt = await cb.message.reply(T.support_prompt(ticket.id, cb.from_user), reply_markup=K.support_force_reply())
    await db.add_support_card(prompt.chat.id, prompt.message_id, ticket.id, "ask")
    await state.set_state(SupportForm.answer)
    await state.set_data({"ticket": ticket.id, "ask": prompt.message_id, "until": support.deadline(),
                          "thread": cb.message.message_thread_id})
    await cb.answer()


async def _answering(message: Message, state: FSMContext, db: Database, settings: Settings) -> bool | dict:
    """Это ответ на вопрос? Либо следующее сообщение после кнопки «Ответить», либо ответ на просьбу бота."""
    if not support.is_staff_chat(settings, message) or not _fits(message):
        return False
    if reply := message.reply_to_message:
        card = await db.support_card(message.chat.id, reply.message_id)
        if card and card[1] == "ask":
            return {"ticket_id": card[0], "ask": reply.message_id}
    if await state.get_state() != SupportForm.answer.state:
        return False
    data = await state.get_data()
    if data.get("until", 0) < time.time():
        await state.clear()
        return False
    if data.get("thread") != message.message_thread_id or data.get("album") not in (None, message.media_group_id):
        return False
    return {"ticket_id": data["ticket"], "ask": data["ask"]}


@staff.message(_answering)
async def on_answer_text(message: Message, ticket_id: int, ask: int, state: FSMContext, bot: Bot, db: Database,
                         settings: Settings) -> None:
    if not await support.may_answer(bot, settings, message):
        return
    if len(message.text or "") > support.MAX_ANSWER:
        await message.reply(T.support_too_long(support.MAX_ANSWER))
        return
    first = await _first_of_album(state, message, SupportForm.answer)
    delivered = await support.answer(bot, db, settings, await db.ticket(ticket_id), message, first=first)
    if not first:
        return
    try:
        await bot.delete_message(message.chat.id, ask)
    except TelegramAPIError:
        pass   # просьбу уже убрали
    await message.reply(T.support_answered(ticket_id, delivered))


@staff.message(Command("cancel"), StateFilter(SupportForm.answer))
async def on_cancel_answer(message: Message, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    await state.clear()
    for message_id in filter(None, (data.get("ask"), message.message_id)):
        try:
            await bot.delete_message(message.chat.id, message_id)
        except TelegramAPIError:
            pass   # чужие сообщения бот удаляет, только если он администратор


@staff.my_chat_member(ChatMemberUpdatedFilter(JOIN_TRANSITION))
async def on_added(event: ChatMemberUpdated, bot: Bot, settings: Settings) -> None:
    """Бота добавили в группу поддержки — сразу видно, что всё подключилось и в ту ли тему."""
    root = settings.root
    if event.chat.id == root.support_chat:
        await bot.send_message(event.chat.id, T.support_connected(), message_thread_id=root.support_topic or None)


# ── вопрос ───────────────────────────────────────────────────────────────


async def _send(message: Message, db: Database, settings: Settings, text: str, *, thanks: bool = True) -> None:
    user = message.from_user
    await db.upsert_user(user.id, user.username, user.full_name)
    if len(text) > MAX_TEXT:
        return await message.answer(T.support_too_long(MAX_TEXT))
    media = message if message.content_type in support.MEDIA else None
    try:
        ticket, _message_id = await support.ask(message.bot, db, settings, user, text or _("Фото или файл"), media=media)
    except support.TooOften:
        return await message.answer(T.support_often())
    except support.Nowhere:
        return await message.answer(T.support_nowhere())
    if thanks:
        sent = await message.answer(T.support_sent(ticket.id))
        await db.add_support_card(sent.chat.id, sent.message_id, ticket.id, "user")


@router.message(Command("support", "paysupport"))
async def cmd_support(message: Message, command: CommandObject, state: FSMContext, db: Database, settings: Settings) -> None:
    """Вопрос в поддержку. /paysupport Telegram требует от ботов, которые берут деньги."""
    await state.clear()
    if text := (command.args or "").strip():
        return await _send(message, db, settings, text)
    await state.set_state(SupportForm.question)
    await message.answer(T.support_start(), reply_markup=K.support_kb(settings))


@router.message(Command("cancel"), StateFilter(SupportForm.question))
async def on_cancel_question(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(T.support_cancelled())


async def _asking(message: Message, state: FSMContext, db: Database) -> bool:
    """Это вопрос? Либо следующее сообщение после /support, либо ответ на сообщение поддержки."""
    if not _fits(message):
        return False
    if reply := message.reply_to_message:
        card = await db.support_card(message.chat.id, reply.message_id)
        if card and card[1] == "user":
            return True
    if await state.get_state() != SupportForm.question.state:
        return False
    return (await state.get_data()).get("album") in (None, message.media_group_id)


@router.message(_asking)
async def on_question(message: Message, state: FSMContext, db: Database, settings: Settings) -> None:
    first = await _first_of_album(state, message, SupportForm.question)
    await _send(message, db, settings, message.text or message.caption or "", thanks=first)


@router.message(Command("privacy", "terms"))
async def cmd_terms(message: Message, settings: Settings) -> None:
    await message.answer(T.terms_intro(), reply_markup=K.terms_kb(settings))
