from aiogram import Router

from . import (accounts, booking, common, fallback, fill, master, my_bookings, reminders, reviews, schedule_edit, settings,
               waitlist)


def build_router() -> Router:
    root = Router(name="root")
    # Порядок важен: команды раньше, чем обработчики ввода имени/телефона, «прочее» — последним.
    root.include_routers(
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
