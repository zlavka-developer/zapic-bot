from aiogram.fsm.state import State, StatesGroup


class BookingForm(StatesGroup):
    name = State()
    phone = State()


class ReviewForm(StatesGroup):
    text = State()   # клиент пишет отзыв после оценки
