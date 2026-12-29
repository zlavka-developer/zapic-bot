"""Перенос клиентов из заметок: мастер вставляет список как есть, бот сам находит имя, телефон, дату, время и услугу.

    15 января
    14:00 Аня маникюр 2500 р
    Оля, +357 99 123456, аллергия на лак

Строка с датой впереди становится записью, с прошедшей датой — визитом в истории, без даты — просто клиентом.
Всё, что не поняли, уходит в заметку о клиенте: ничего из написанного мастером не теряется.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import date, timedelta

from .config import Settings
from .db import Database
from .i18n import _
from .paws import now_key
from .salon import Combo, Salon
from .ui import today as local_today
from .utils import clean_name, client_key, normalize_phone, overlaps

MAX_TEXT = 20_000
MAX_LINES = 300
FAR_DAYS = 120       # «15 января» без года дальше этого — значит, январь был в прошлом году
NOON = 720           # у прошедшего визита время не написано
NOTE_LIMIT = 300

_MONTHS = (
    r"янв(?:ар[ья])?|січ(?:ень|ня)?|jan(?:uary)?",
    r"фев(?:р(?:ал[ья])?)?|лют(?:ий|ого)?|feb(?:ruary)?",
    r"мар(?:та?)?|бер(?:ез(?:ень|ня))?|mar(?:ch)?",
    r"апр(?:ел[ья])?|кв[іi]т(?:ень|ня)?|apr(?:il)?",
    r"ма[йя]|трав(?:ень|ня)?|may",
    r"июн[ья]?|черв(?:ень|ня)?|june?",
    r"июл[ья]?|лип(?:ень|ня)?|july?",
    r"авг(?:уста?)?|серп(?:ень|ня)?|aug(?:ust)?",
    r"сент?(?:ябр[ья])?|вер(?:ес(?:ень|ня))?|sept?(?:ember)?",
    r"окт(?:ябр[ья])?|жовт(?:ень|ня)?|oct(?:ober)?",
    r"ноя(?:б(?:р[ья])?)?|лист(?:опада?)?|nov(?:ember)?",
    r"дек(?:абр[ья])?|груд(?:ень|ня)?|dec(?:ember)?",
)
_WEEKDAYS = (
    r"понедельник|понеділок|пн|monday|mon", r"вторник|вівторок|вт|tuesday|tue", r"сред[ау]|серед[ау]|ср|wednesday|wed",
    r"четверг|четвер|чт|thursday|thu", r"пятниц[ау]|п['’ʼ]?ятниц[яю]|пт|friday|fri", r"суббот[ау]|субот[ау]|сб|saturday|sat",
    r"воскресенье|неділ[яю]|вс|нд|sunday|sun",
)
_NEAR = ((2, r"послезавтра|післязавтра"), (0, r"сегодня|сьогодні|today"), (1, r"завтра|tomorrow"))
_LETTERS = str.maketrans("ёіїєґ", "еииег")
_MONEY = r"(?:₽|руб(?:л[а-я]*|\.)?|р\.?(?!\w)|€|евро|євро|euros?|eur|\$|usd|₴|грн\.?|гривен[а-я]*|£|zł|₸|kč)"
_HOUR = r"(?:ч|час[а-я]*|год(?:ин[а-я]*)?|h|hours?)"
_NOISE = frozenset((
    "в во на к с и о по г года тел телефон номер запись записать клиент клиентка услуга время дата руб "
    "об і й з та запис клієнт клієнтка послуга час року at on and for tel phone client booking with the").split())
# строка только из таких слов — заголовок списка, а не клиент
_TITLES = frozenset((
    "мои мой моя наши все запись записи клиент клиенты клиентки список база график расписание заметки визиты прошлые будущие новые "
    "мої мій наші усі запис клієнт клієнти клієнтки графік розклад нотатки візити минулі майбутні нові "
    "my our all booking bookings client clients list schedule notes visits appointments past upcoming new "
    "на за и і й for and неделю тиждень week месяц місяць month").split())

BULLET = re.compile(r"^\s*(?:[-–—•*·▪️✅☑✔]+|\d{1,3}[.)](?=\s))\s*")
PHONE = re.compile(r"\+?\d[\d ()\-\u00a0]{7,}\d")
SHORT_PHONE = re.compile(r"(?<![\d.:+])9\d(?:[ \-]?\d){6}(?![\d.:])")   # Кипр: пишут без +357
PRICE = re.compile(rf"(?<![\d:.])(\d{{1,3}}(?:[ \u00a0]\d{{3}})+|\d{{2,6}})\s?{_MONEY}|[€$£]\s?(\d{{1,6}})(?!\d)", re.I)
CLOCK = r"([01]?\d|2[0-3]):([0-5]\d)(?!\d)"
SPAN = re.compile(rf"(?<!\d){CLOCK}\s*(?:[-–—]|до|to)\s*{CLOCK}", re.I)
TIME = re.compile(rf"(?<!\d){CLOCK}")
AMPM = re.compile(r"(?<!\d)(1[0-2]|0?\d)(?::([0-5]\d))?\s?([ap])\.?m\b\.?", re.I)
BARE_PRICE = re.compile(r"(?:^|[,;\u241f]|\b[A-ZА-ЯЁІЇЄҐ][^\W\d_]*(?=\s))\s*(\d{2,6})\s*(?=$|[,;\u241f])")
FROM_TO = re.compile(r"(?<![\d.:])(\d|1\d|2[0-3])\s?[-–—]\s?(1\d|2[0-3]|\d)(?![\d.:])")
DOT_TIME = re.compile(r"(?<![\d.])([01]?\d|2[0-3])[.\-]([0-5][05])(?![\d.]\d)(?!\d)")
AT_HOUR = re.compile(r"\b(?:в|во|о|об|на|к|at)\s+([01]?\d|2[0-3])(?![\d.:/])", re.I)
HOUR_WORD = re.compile(rf"(?<![\d.:])(\d{{1,2}})(?:[.,](5))?\s?{_HOUR}\b\.?", re.I)
YEAR = r"(?:,?\s+(20\d\d)(?!\d))?"
DAY_MONTH = [re.compile(rf"(?<![\d:.])(\d{{1,2}})(?:-?(?:го|е|th|st|nd|rd))?\s*(?:of\s+)?(?:{m})\b\.?{YEAR}", re.I) for m in _MONTHS]
MONTH_DAY = [re.compile(rf"\b(?:{m.rpartition('|')[2]})\.?\s+(\d{{1,2}})(?:th|st|nd|rd)?(?![\d:.]){YEAR}", re.I) for m in _MONTHS]
ISO = re.compile(r"(?<!\d)(20\d\d)-(\d\d)-(\d\d)(?!\d)")
DOTTED = re.compile(r"(?<![\d.:])(\d{1,2})[./](\d{1,2})(?:[./](20\d\d|\d\d))?(?![\d:])")
WEEKDAY = [re.compile(rf"\b(?:{w})\b\.?", re.I) for w in _WEEKDAYS]
NEAR = [(days, re.compile(rf"\b(?:{w})\b", re.I)) for days, w in _NEAR]
WORD = re.compile(r"[^\W\d_]+(?:['’ʼ][^\W\d_]+)*")
CUT = "\u241f"       # на месте вырезанного: соседние слова не склеиваются


@dataclass(frozen=True)
class Row:
    line: str                       # как написал мастер
    kind: str = "client"            # visit — запись впереди, past — прошедший визит, client — только контакт,
                                    # same — уже есть, skip — не поняли
    name: str = ""
    phone: str = ""
    day: str | None = None
    start: int | None = None
    services: list[str] = field(default_factory=list)
    guessed: bool = False           # услуга не написана: поставили ту, что выбрал мастер
    price: int = 0
    duration: int = 0
    note: str = ""
    problem: str = ""

    @property
    def key(self) -> str:
        return client_key(self.name, self.phone)


class _Text:
    """Строка, из которой по очереди вынимаем найденное."""

    def __init__(self, text: str) -> None:
        self.text = text

    def take(self, pattern: re.Pattern, group: int = 0) -> re.Match | None:
        """group — вырезать только эту часть найденного."""
        found = pattern.search(self.text)
        if found:
            self.cut(*found.span(group))
        return found

    def cut(self, start: int, end: int) -> None:
        self.text = f"{self.text[:start]} {CUT} {self.text[end:]}"


def _phone(text: _Text, currency: str) -> str:
    """Телефон, даже если сразу за ним идёт дата: «8 999 123-45-67 5 мая». Местные номера дополняем кодом страны."""
    for found in PHONE.finditer(text.text):
        parts = re.split(r"([ \u00a0]+)", found[0])
        digits = lambda n: re.sub(r"\D", "", "".join(parts[:n]))
        whole = digits(len(parts))
        limit = 11 if whole[0] in "78" else 10 if whole[0] == "0" else 12 if whole[:3] in ("380", "375", "998") else \
            11 if whole[:3] == "357" else 13
        for n in range(len(parts), 0, -1):
            if 9 < len(digits(n)) <= limit or (n == 1 and len(whole) > 9):
                phone = normalize_phone(("38" if n and digits(n)[0] == "0" and len(digits(n)) == 10 else "") + digits(n))
                if phone:
                    text.cut(found.start(), found.start() + len("".join(parts[:n])))
                    return phone
                break
    if currency == "EUR" and (found := text.take(SHORT_PHONE)):
        return normalize_phone("357" + found[0]) or ""
    return ""


def _date(year: str | None, month: int, day: int, today: date) -> date | None:
    try:
        if year:
            return date(int(year) + (2000 if len(year) == 2 else 0), month, day)
        near = [date(y, month, day) for y in (today.year - 1, today.year, today.year + 1)
                if (month, day) != (2, 29) or y % 4 == 0]
    except ValueError:
        return None
    ahead = [d for d in near if 0 <= (d - today).days <= FAR_DAYS]
    past = [d for d in near if d < today]
    return ahead[0] if ahead else past[-1] if past else None


def _iso_day(text: _Text, today: date) -> date | None:
    m = ISO.search(text.text)
    found = _date(m[1], int(m[2]), int(m[3]), today) if m else None
    if found:
        text.cut(*m.span())
    return found


def _day(text: _Text, today: date) -> date | None:
    found: date | None = None
    for month, (before, after) in enumerate(zip(DAY_MONTH, MONTH_DAY, strict=True), 1):
        for pattern in (before, after) if found is None else ():
            m = pattern.search(text.text)
            found = _date(m[2], month, int(m[1]), today) if m else None
            if found:
                text.cut(*m.span())
                break
    for days, pattern in NEAR if found is None else ():
        if text.take(pattern):
            found = today + timedelta(days=days)
            break
    return found


def _dotted_day(text: _Text, today: date) -> date | None:
    for m in DOTTED.finditer(text.text):
        found = _date(m[3], int(m[2]), int(m[1]), today)
        if found:
            text.cut(*m.span())
            return found
    return None


def _weekday(text: _Text, today: date) -> date | None:
    for wd, pattern in enumerate(WEEKDAY):
        if text.take(pattern):
            return today + timedelta(days=(wd - today.weekday()) % 7)
    return None


def _minutes(hour: str, minute: str | None = None) -> int:
    """«В 2» и «3:30» — это днём: ночью никто не записывает."""
    h = int(hour)
    return (h + 12 if 0 < h < 7 and not hour.startswith("0") else h) * 60 + int(minute or 0)


def _time(text: _Text) -> tuple[int | None, int]:
    """(начало, длительность или 0)."""
    if m := text.take(SPAN):
        start, end = _minutes(m[1], m[2]), _minutes(m[3], m[4])
        return start, end - start if 0 < end - start <= 720 else 0
    if m := text.take(AMPM):
        return (int(m[1]) % 12 + (12 if m[3].lower() == "p" else 0)) * 60 + int(m[2] or 0), 0
    if m := text.take(TIME):
        return _minutes(m[1], m[2]), 0
    return None, 0


def _same_word(a: str, b: str) -> bool:
    """«маник» и «маникюр», «лаком» и «лак» — одно слово."""
    n = 0
    while n < min(len(a), len(b)) and a[n] == b[n]:
        n += 1
    return n >= 3 and n >= min(5, len(a), len(b))


def _plain(word: str) -> str:
    """Для сравнения: «манікюр» и «маникюр», «ё» и «е» — одно и то же."""
    return word.lower().translate(_LETTERS)


def _words(title: str) -> list[str]:
    return [_plain(w) for w in WORD.findall(title) if len(w) > 2]


def _services(text: _Text, salon: Salon) -> list[str]:
    """Услуги, названия которых похожи на написанное: больше совпавших слов — лучше, лишних в названии — хуже."""
    words = [(m.start(), m.end(), _plain(m[0])) for m in WORD.finditer(text.text) if len(m[0]) > 2]
    chosen: list[str] = []
    used: list[tuple[int, int, str]] = []
    while len(chosen) < 3:
        best, best_score = None, (0, 0)
        for service in salon.services:
            title = _words(service.title)
            hits = [w for w in words if any(_same_word(w[2], t) for t in title)]
            missing = sum(not any(_same_word(w[2], t) for w in words) for t in title)
            # одно короткое слово («аллергия на лак») — ещё не услуга, если с него не начинается название
            weak = sum(len(w[2]) for w in hits) < 4 and not any(_same_word(w[2], title[0]) for w in hits)
            if service.id not in chosen and hits and not weak and (len(hits), -missing) > best_score:
                if chosen and not any(_same_word(w[2], title[0]) for w in words):
                    continue   # вторая услуга — только если названа сама, а не общим словом вроде «покрытие»
                best, best_score, best_hits = service, (len(hits), -missing), hits
        if best is None:
            break
        chosen.append(best.id)
        used += best_hits
        words = [w for w in words if w not in best_hits]
    if used:
        first, last = min(w[0] for w in used), max(w[1] for w in used)
        inside = text.text[first:last]
        # между словами услуги бывают «с», «+», «покрытие» — это тоже услуга, а имя с большой буквы оставляем
        names = [w for w in WORD.findall(inside) if w[0].isupper() and len(w) > 1
                 and not any(_plain(w) == u[2] for u in used)]
        text.text = f"{text.text[:first]} {CUT} {' '.join(names)} {CUT} {text.text[last:]}"
    return chosen


def _strip(words: list[str]) -> list[str]:
    noise = lambda w: w.lower().strip(".:") in _NOISE and not re.fullmatch(r"[^\W\d_]\.", w) or not re.search(r"\w", w)
    while words and noise(words[0]):
        words = words[1:]
    while words and noise(words[-1]):
        words = words[:-1]
    return words


def _name(text: str) -> tuple[str, str]:
    """(имя, всё остальное — в заметку)."""
    parts = [p.split() for p in re.split(rf"[,;|\t{CUT}]|\s[-–—:]\s|[-–—:](?=\s|$)", text)]
    name: list[str] = []
    rest: list[str] = []
    for part in parts:
        short = _strip(part)   # без «в», «тел», «запись» по краям
        if not short:
            continue
        if name or not any(re.match(r"[^\W\d_]{2}", w) for w in short):
            rest.append(" ".join(part))
            continue
        part = short
        first = next((i for i, w in enumerate(part) if w[0].isupper()), None)
        if first is None and len(part) > 2:   # фраза без имени
            rest.append(" ".join(part))
            continue
        if first is None:
            name, tail = part[:1], part[1:]
        else:
            last = first + 1
            while last < min(len(part), first + 3) and part[last][0].isupper():
                last += 1
            name, tail = part[first:last], [*part[:first], *part[last:]]
        if tail := _strip(tail):
            rest.append(" ".join(tail))
    clean = clean_name(" ".join(name).strip(" .,:;-–—()\"«»")[:40]) or ""
    note = ", ".join(r.strip(" .,:;") for r in rest if re.search(r"\w", r))
    return clean[:1].upper() + clean[1:], note[:NOTE_LIMIT]


def parse_line(line: str, header: date | None, today: date, salon: Salon) -> tuple[Row | None, date | None]:
    """(строка, дата-заголовок для следующих строк)."""
    text = _Text(BULLET.sub("", line, count=1))
    day = _iso_day(text, today)
    phone = _phone(text, salon.currency)
    price = text.take(PRICE)
    start, duration = _time(text)
    day = day or _day(text, today)
    if day is None:   # под датой-заголовком одно «14.10» — это время, а не 14 октября
        dotted = DOTTED.findall(text.text)
        time_first = header is not None and start is None and len(dotted) == 1 and not dotted[0][2] and DOT_TIME.search(text.text)
        day = None if time_first else _dotted_day(text, today)
    by_weekday = _weekday(text, today)   # «пт, 15 января» — день недели только убираем
    own_day = day or by_weekday
    if start is None and (m := text.take(DOT_TIME)):
        start = _minutes(m[1], m[2])
    if start is None and (own_day or header) and (m := FROM_TO.search(text.text)) and _minutes(m[1]) < _minutes(m[2]):
        text.cut(*m.span())
        start, duration = _minutes(m[1]), _minutes(m[2]) - _minutes(m[1])
    if start is None and (m := text.take(AT_HOUR)):
        start = _minutes(m[1])
    if m := text.take(HOUR_WORD):
        if start is None and not m[2] and int(m[1]) < 24:
            start = _minutes(m[1])
        elif not duration and 0 < int(m[1]) <= 10:
            duration = int(m[1]) * 60 + (30 if m[2] else 0)
    services = _services(text, salon)
    price = price or (text.take(BARE_PRICE, 1) if start is not None or services else None)
    name, note = _name(text.text)
    title = line.rstrip().endswith(":") or all(w.lower() in _TITLES for w in WORD.findall(text.text))
    if start is None and not phone and not services and title:
        return None, own_day or header   # заголовок: дата, «Мои записи»
    cost = next((g for g in price.groups() if g), "0") if price else "0"
    row = Row(line.strip(), name=name, phone=phone, start=start, services=services, duration=duration, note=note,
              price=int(re.sub(r"\D", "", cost)))
    found = own_day or header
    return replace(row, day=found.isoformat() if found else None), header


def parse(text: str, today: date, salon: Salon) -> list[Row]:
    rows, header, mixed = [], None, False
    for line in [x for x in text[:MAX_TEXT].splitlines() if x.strip()][:MAX_LINES]:
        row, header = parse_line(line, header, today, salon)
        if row is None:
            mixed = False
            continue
        if header:
            # пошли строки со своими датами или телефон без времени — это уже просто контакты, а не записи на тот день
            under = row.day == header.isoformat()
            mixed = mixed or not under
            if under and row.start is None and (mixed or row.phone and not row.services):
                row = replace(row, day=None)
        rows.append(row)
    return rows


async def plan(db: Database, settings: Settings, salon: Salon, text: str, usual: str | None = None) -> list[Row]:
    """Что получится из списка. usual — услуга для строк, где она не написана."""
    today = local_today(settings)
    now = now_key(settings)
    usual = usual if usual and salon.service(usual) else salon.services[0].id if salon.services else ""
    existing = await db.bookings_in_scope(None, ("pending", "confirmed"), settings.salon_id)
    clients = {client_key(b.client_name, b.phone) for b in existing} | set(await db.known_clients(settings.salon_id))
    taken: dict[str, list[tuple[int, int, str]]] = {}
    for b in existing:
        taken.setdefault(b.day, []).append((b.start_min, b.end_min, b.client_name))
    for x in await db.elsewhere(today.isoformat(), (today + timedelta(days=400)).isoformat(), settings.salon_id):
        taken.setdefault(x.day, []).append((x.start_min, x.end_min, x.cabinet))
    here = {(client_key(b.client_name, b.phone), b.day, b.start_min) for b in existing}
    here_days = {(client_key(b.client_name, b.phone), b.day) for b in existing}
    result = []
    for row in parse(text, today, salon):
        if not row.name:
            result.append(replace(row, kind="skip", problem=_("Не вижу имени")))
            continue
        past = bool(row.day) and (row.day < now[0] or row.day == now[0] and row.start is not None and row.start < now[1])
        ids = row.services or ([usual] if usual else [])
        combo = salon.combo(ids)
        row = replace(row, services=combo.ids if combo else [], guessed=not row.services,
                      price=row.price or (combo.price if combo else 0), duration=row.duration or (combo.duration if combo else 60))
        if row.day is None or combo is None:
            hint = _("Нет даты — сохраню как клиента") if row.start is not None else ""
            row = replace(row, kind="same" if row.key in clients and not hint else "client", problem=hint)
        elif past:
            row = replace(row, kind="same" if (row.key, row.day) in here_days else "past",
                          start=NOON if row.start is None else row.start)
        elif row.start is None:
            row = replace(row, problem=_("Нет времени — сохраню как клиента"))
        elif (row.key, row.day, row.start) in here:
            row = replace(row, kind="same")
        else:
            end = row.start + row.duration
            busy = next((t for t in taken.get(row.day, ()) if overlaps(row.start, end, t[0], t[1])), None)
            if busy:
                row = replace(row, problem=_("Это время занято: {name}", name=busy[2]))
            elif end > 24 * 60:
                row = replace(row, problem=_("Визит не помещается в день"))
            else:
                row = replace(row, kind="visit")
                taken.setdefault(row.day, []).append((row.start, end, row.name))
        if row.kind in ("visit", "past"):
            here.add((row.key, row.day, row.start))
            here_days.add((row.key, row.day))
        if row.kind != "skip":
            clients.add(row.key)
        result.append(row)
    return result


async def save(db: Database, settings: Settings, salon: Salon, user_id: int, rows: list[Row], owner: int) -> None:
    """Записи сразу подтверждены, как добавленные мастером. Клиентам ничего не пишем: в боте их ещё нет."""
    notes = await db.notes(owner)
    for row in rows:
        if row.kind == "skip":
            continue
        if row.kind in ("visit", "past"):
            combo: Combo = salon.combo(row.services)
            await db.create_booking(
                user_id=0, username=None, client_name=row.name, phone=row.phone, service_id=combo.id,
                service_title=combo.title, price=row.price, duration=row.duration, day=row.day, start_min=row.start,
                status="confirmed", created_by=user_id, salon_id=settings.salon_id, currency=combo.currency,
                source="import", past=row.kind == "past",
            )
        elif row.kind == "client":
            await db.add_known_client(settings.salon_id, row.key, row.name, row.phone)
        if row.note and not notes.get(row.key):
            notes[row.key] = row.note
            await db.set_note(owner, row.key, row.note)
