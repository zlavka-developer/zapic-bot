from aiogram.fsm.state import State, StatesGroup


class BookingForm(StatesGroup):
    name = State()
    phone = State()


class ReviewForm(StatesGroup):
    text = State()   # клиент пишет отзыв после оценки


class SupportForm(StatesGroup):
    question = State()   # человек пишет вопрос после /support
    answer = State()     # владелец отвечает после кнопки «Ответить»
