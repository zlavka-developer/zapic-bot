"""Каталоги переводов: всё, что бот показывает, есть на украинском и английском."""

from __future__ import annotations

import pytest

from bot.i18n import CATALOGS, _, plural, use_lang
from bot.salon import SALON
from bot.scheduler import DEMO_NAMES
from bot.timezones import CITY
from tests.i18n_scan import CYR, keys, placeholders, untranslated


def required_keys() -> set[str]:
    """Тексты из кода + данные, которые переводятся через переменную: города, услуги, адрес."""
    data = [SALON.name, SALON.master, SALON.tagline, SALON.address, SALON.directions or ""]
    for s in SALON.services:
        data += [s.title, s.description or ""]
    return set(keys()) | set(CITY.values()) | set(DEMO_NAMES) | {x for x in data if CYR.search(x)}


def test_no_untranslated_strings_in_code():
    assert untranslated() == []


@pytest.mark.parametrize("lang", ["uk", "en"])
def test_catalog_is_complete(lang):
    catalog = CATALOGS[lang]
    missing = sorted(required_keys() - set(catalog))
    assert missing == [], f"нет перевода ({lang}): {missing[:10]}"
    unused = sorted(set(catalog) - required_keys())
    assert unused == [], f"лишние ключи ({lang}): {unused[:10]}"


@pytest.mark.parametrize("lang", ["uk", "en"])
def test_placeholders_match(lang):
    for key, value in CATALOGS[lang].items():
        assert placeholders(key) == placeholders(value), f"{lang}: {key!r} -> {value!r}"
        if "|" in key:
            assert value.count("|") == 2, f"{lang}: {key!r} — нужны три формы"
        if lang == "en":
            assert not CYR.search(value), f"en: кириллица в переводе {key!r}"


def test_plurals():
    with use_lang("ru"):
        assert [plural(n, "запись", "записи", "записей") for n in (1, 3, 5, 21)] == \
            ["1 запись", "3 записи", "5 записей", "21 запись"]
    with use_lang("uk"):
        assert [plural(n, "запись", "записи", "записей") for n in (1, 3, 5, 11)] == \
            ["1 запис", "3 записи", "5 записів", "11 записів"]
    with use_lang("en"):
        assert [plural(n, "запись", "записи", "записей") for n in (1, 2, 5)] == \
            ["1 booking", "2 bookings", "5 bookings"]


def test_unknown_text_falls_back_to_russian():
    with use_lang("en"):
        assert _("Такой строки нет в каталоге") == "Такой строки нет в каталоге"
        assert _("Здравствуйте, {name}!", name="Ann") == "Hello, Ann!"
