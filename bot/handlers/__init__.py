from aiogram import F, Router

from . import (accounts, booking, common, fallback, fill, master, my_bookings, reminders, reviews, schedule_edit, settings,
               support, waitlist)


def build_router() -> Router:
    root = Router(name="root")
    # В группах бот слушает только поддержку: на чужие разговоры и команды он не отвечает.
    private = Router(name="private")
    private.message.filter(F.chat.type == "private")
    root.include_routers(support.staff, private)
    # Порядок важен: команды раньше, чем обработчики ввода имени/телефона, «прочее» — последним.
    private.include_routers(
        support.router,
        accounts.router,
        common.router,
        settings.router,
        my_bookings.router,
        master.router,
        schedule_edit.router,
        reminders.router,
        reviews.router,
        waitlist.router,
        fill.router,
        booking.router,
        fallback.router,
    )
    return root
