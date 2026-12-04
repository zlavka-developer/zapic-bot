"""Языки интерфейса: русский, украинский, английский.

Исходный текст в коде — русский: _("Записаться"). Перевод ищется в каталоге языка
(bot/locales/uk.py, bot/locales/en.py) по этому тексту; если его там нет — показывается русский.
Подстановки — через {имя}: _("Здравствуйте, {name}!", name=...).

Текущий язык хранится в contextvar: его ставит middleware для каждого апдейта и каждого
запроса мини-приложения. Чтобы написать другому человеку на его языке — with use_lang(...).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from .locales import en, uk

LANGS = ("ru", "uk", "en")
DEFAULT_LANG = "ru"
LANG_NAMES = {"ru": "Русский", "uk": "Українська", "en": "English"}

CATALOGS: dict[str, dict[str, str]] = {"ru": {}, "uk": uk.MESSAGES, "en": en.MESSAGES}

_current: ContextVar[str] = ContextVar("lang", default=DEFAULT_LANG)


def get_lang() -> str:
    return _current.get()


def set_lang(lang: str | None):
    return _current.set(lang if lang in LANGS else DEFAULT_LANG)


def reset_lang(token) -> None:
    _current.reset(token)


@contextmanager
def use_lang(lang: str | None) -> Iterator[None]:
    token = set_lang(lang)
    try:
        yield
    finally:
        _current.reset(token)


def lang_from_code(code: str | None) -> str:
    """Язык по настройке приложения Telegram: украинский и английский — как есть, остальное — русский."""
    code = (code or "").lower()
    if code.startswith("uk"):
        return "uk"
    if code.startswith("en"):
        return "en"
    return DEFAULT_LANG


def _(text: str, /, **kwargs: object) -> str:
    """Перевод строки на текущий язык; с подстановками, если они переданы."""
    translated = CATALOGS[get_lang()].get(text, text)
    return translated.format(**kwargs) if kwargs else translated


def variants(text: str) -> set[str]:
    """Текст на всех языках — чтобы узнать нажатую кнопку обычной клавиатуры, какой бы язык ни был."""
    return {CATALOGS[lang].get(text, text) for lang in LANGS}


def plural_word(n: int, one: str, few: str, many: str) -> str:
    """Форма слова для числа: _p(5, 'запись', 'записи', 'записей') -> 'записей' / 'bookings' / 'записів'."""
    lang = get_lang()
    forms = CATALOGS[lang].get(f"{one}|{few}|{many}")
    if forms:
        one, few, many = forms.split("|")
    if lang == "en":
        return one if n == 1 else many
    n100 = abs(n) % 100
    n10 = n100 % 10
    if 10 < n100 < 20:
        return many
    if n10 == 1:
        return one
    if 2 <= n10 <= 4:
        return few
    return many


def plural(n: int, one: str, few: str, many: str) -> str:
    return f"{n} {plural_word(n, one, few, many)}"


def tr_title(title: str) -> str:
    """Название услуги (или нескольких через « + ») из записи — на текущем языке.

    « + » бывает и внутри одного названия («Маникюр + гель-лак»), поэтому ищем самые длинные
    куски, которые есть в каталоге.
    """
    catalog = CATALOGS[get_lang()]
    if not catalog or title in catalog:
        return catalog.get(title, title)
    parts, out, i = title.split(" + "), [], 0
    while i < len(parts):
        for j in range(len(parts), i, -1):
            chunk = " + ".join(parts[i:j])
            if chunk in catalog or j == i + 1:
                out.append(catalog.get(chunk, chunk))
                i = j
                break
    return " + ".join(out)
