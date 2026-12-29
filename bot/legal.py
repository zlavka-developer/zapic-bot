"""«Условия и конфиденциальность»: одна страница для приложения и для браузера (/terms).

Пишем только то, что бот на самом деле делает. Поменялось, какие данные хранятся или кто их видит, —
меняем текст здесь на всех трёх языках и дату в UPDATED.
"""

from __future__ import annotations

import re
from datetime import date
from html import escape

from .accounts import price
from .config import Settings
from .i18n import DEFAULT_LANG, _, get_lang, plural, use_lang
from .utils import fmt_date_long

UPDATED = date(2026, 12, 29)

# язык → разделы (название, пункты); пункт — заголовок и абзац, а список вместо абзаца — перечисление.
# Первый пункт раздела — вступление без номера, остальные нумеруются сами.
# {days} — пробный период, {price} — цена подписки
PAGES: dict[str, list[tuple[str, list[tuple]]]] = {
    "ru": [
        ("Политика конфиденциальности", [
            ("Кто мы", "Zabook (@ZabookBot) — сервис онлайн-записи к мастерам в Telegram. По любым вопросам о данных пишите "
                       "в поддержку: она есть в настройках приложения и по команде /support."),
            ("Что мы храним", [
                "ваш Telegram ID, имя, юзернейм и язык;",
                "имя и телефон, которые вы указали для записи;",
                "записи: услугу, день, время, цену, отметки о предоплате и о том, состоялся ли визит;",
                "отзывы, лист ожидания, переписку с мастером и с поддержкой;",
                "у мастера — ещё название, адрес, контакты, услуги, график, реквизиты для предоплаты, список клиентов и заметки о них;",
                "если подписка оплачена звёздами — дату, количество звёзд и номер платежа. Данных вашей карты Telegram нам не передаёт.",
            ]),
            ("Зачем", "Чтобы записать вас, напомнить о визите, передать сообщение, показать мастеру его график и помочь, если что-то "
                      "сломалось. Рекламу по этим данным мы не показываем и никому их не продаём."),
            ("Кто их видит", [
                "мастер видит имя, телефон, записи и сообщения своих клиентов. Заметки о клиенте видит только он;",
                "клиенты видят то, что мастер рассказал о себе, и хорошие отзывы с именем автора;",
                "команда Zabook — когда нужно ответить на вопрос или починить поломку;",
                "Telegram — через него идут все сообщения;",
                "хостинг-компания — бот работает на её сервере в Евросоюзе. Технические журналы сервера могут недолго хранить IP-адреса;",
                "государственные органы — только если этого требует закон.",
            ]),
            ("Сколько храним", "Пока вы пользуетесь Zabook. Раз в сутки делаем копию базы на случай поломки, она заперта паролем. В старых копиях удалённые данные остаются, пока мы эти копии не сотрём."),
            ("Как посмотреть, исправить или удалить", "Напишите в поддержку со своего аккаунта Telegram. Ответим и всё сделаем в течение "
                                                     "30 дней. После удаления у мастера останется запись без вашего имени и телефона. "
                                                     "Сообщения, которые уже пришли в Telegram, останутся в чатах, а сведения об оплате "
                                                     "мы храним столько, сколько требует закон."),
        ]),
        ("Условия использования", [
            ("Что делает Zabook", "Помогает записаться и не забыть о визите. Сами услуги оказывает мастер: за качество, цену и время "
                                  "отвечает он, а не Zabook. Пользуясь ботом, вы соглашаетесь с этими условиями."),
            ("Клиенту", "Указывайте свой номер телефона. Не сможете прийти — отмените запись заранее, чтобы время досталось другому."),
            ("Мастеру", [
                "пишите о себе и своих услугах правду;",
                "добавляйте только тех клиентов, которые сами дали вам свой номер, и не рассылайте им рекламу без их согласия;",
                "никому не показывайте ключ от кабинета: с ним в кабинет войдёт любой.",
            ]),
            ("Предоплата", "Если мастер просит предоплату, клиент переводит её мастеру напрямую. Zabook эти деньги не получает, не хранит "
                           "и вернуть не может: о возврате договаривайтесь с мастером. Если перевод не отмечен вовремя, запись может "
                           "отмениться сама. О сроке мы предупреждаем."),
            ("Подписка мастера", "Для клиентов Zabook бесплатный. Мастеру первые {days} бесплатно, потом {price} за 30 дней. Без вашего "
                                 "согласия деньги не спишутся. Если не продлить, новые клиенты не смогут записаться, но кабинет и данные "
                                 "останутся. Подписку в звёздах Telegram продлевает сам каждые 30 дней, отключить её можно в настройках "
                                 "Telegram."),
            ("Возврат оплаты", "Оплатили по ошибке или Zabook не работал по нашей вине? Напишите в поддержку или командой /paysupport, "
                               "и мы вернём оплату."),
            ("Если что-то не работает", "Мы стараемся, чтобы бот работал всегда, но обещать это не можем: иногда ломается сервер или сам "
                                        "Telegram. Важную запись лучше подтвердить с мастером напрямую."),
            ("Чего нельзя", "Обманывать, рассылать спам, выдавать себя за другого и предлагать незаконное. За это мы можем закрыть доступ."),
            ("Изменения", "Если условия поменяются, новая версия появится на этой странице с новой датой."),
        ]),
    ],
    "uk": [
        ("Політика конфіденційності", [
            ("Хто ми", "Zabook (@ZabookBot) — сервіс онлайн-запису до майстрів у Telegram. З будь-яких питань про дані пишіть "
                       "у підтримку: вона є в налаштуваннях застосунку та за командою /support."),
            ("Що ми зберігаємо", [
                "ваш Telegram ID, ім’я, юзернейм і мову;",
                "ім’я та телефон, які ви вказали для запису;",
                "записи: послугу, день, час, ціну, позначки про передоплату та про те, чи відбувся візит;",
                "відгуки, лист очікування, листування з майстром і з підтримкою;",
                "у майстра — ще назву, адресу, контакти, послуги, графік, реквізити для передоплати, список клієнтів і нотатки про них;",
                "якщо підписку оплачено зірками — дату, кількість зірок і номер платежу. Даних вашої картки Telegram нам не передає.",
            ]),
            ("Навіщо", "Щоб записати вас, нагадати про візит, передати повідомлення, показати майстру його графік і допомогти, якщо щось "
                       "зламалося. Реклами за цими даними ми не показуємо й нікому їх не продаємо."),
            ("Хто їх бачить", [
                "майстер бачить ім’я, телефон, записи та повідомлення своїх клієнтів. Нотатки про клієнта бачить лише він;",
                "клієнти бачать те, що майстер розповів про себе, і хороші відгуки з ім’ям автора;",
                "команда Zabook — коли треба відповісти на питання або полагодити поломку;",
                "Telegram — через нього йдуть усі повідомлення;",
                "хостинг-компанія — бот працює на її сервері в Євросоюзі. Технічні журнали сервера можуть недовго зберігати IP-адреси;",
                "державні органи — лише якщо цього вимагає закон.",
            ]),
            ("Скільки зберігаємо", "Поки ви користуєтеся Zabook. Раз на добу робимо копію бази на випадок поломки, вона замкнена паролем. У старих копіях видалені дані залишаються, поки ми ці копії не зітремо."),
            ("Як переглянути, виправити або видалити", "Напишіть у підтримку зі свого акаунта Telegram. Відповімо й усе зробимо протягом "
                                                       "30 днів. Після видалення в майстра залишиться запис без вашого імені й телефону. "
                                                       "Повідомлення, які вже надійшли в Telegram, залишаться в чатах, а відомості про "
                                                       "оплату ми зберігаємо стільки, скільки вимагає закон."),
        ]),
        ("Умови використання", [
            ("Що робить Zabook", "Допомагає записатися й не забути про візит. Самі послуги надає майстер: за якість, ціну й час "
                                 "відповідає він, а не Zabook. Користуючись ботом, ви погоджуєтеся з цими умовами."),
            ("Клієнту", "Вказуйте свій номер телефону. Не зможете прийти — скасуйте запис заздалегідь, щоб час дістався іншому."),
            ("Майстру", [
                "пишіть про себе й свої послуги правду;",
                "додавайте лише тих клієнтів, які самі дали вам свій номер, і не розсилайте їм рекламу без їхньої згоди;",
                "нікому не показуйте ключ від кабінету: з ним у кабінет увійде будь-хто.",
            ]),
            ("Передоплата", "Якщо майстер просить передоплату, клієнт переказує її майстру напряму. Zabook ці гроші не отримує, не зберігає "
                            "й повернути не може: про повернення домовляйтеся з майстром. Якщо переказ не позначено вчасно, запис може "
                            "скасуватися сам. Про термін ми попереджаємо."),
            ("Підписка майстра", "Для клієнтів Zabook безкоштовний. Майстру перші {days} безкоштовно, потім {price} за 30 днів. Без вашої "
                                 "згоди гроші не спишуться. Якщо не продовжити, нові клієнти не зможуть записатися, але кабінет і дані "
                                 "залишаться. Підписку в зірках Telegram продовжує сам кожні 30 днів, вимкнути її можна в налаштуваннях "
                                 "Telegram."),
            ("Повернення оплати", "Оплатили помилково або Zabook не працював з нашої вини? Напишіть у підтримку чи командою /paysupport, "
                                  "і ми повернемо оплату."),
            ("Якщо щось не працює", "Ми стараємося, щоб бот працював завжди, але обіцяти цього не можемо: іноді ламається сервер або сам "
                                    "Telegram. Важливий запис краще підтвердити з майстром напряму."),
            ("Чого не можна", "Обманювати, розсилати спам, видавати себе за іншого й пропонувати незаконне. За це ми можемо закрити доступ."),
            ("Зміни", "Якщо умови зміняться, нова версія з’явиться на цій сторінці з новою датою."),
        ]),
    ],
    "en": [
        ("Privacy policy", [
            ("Who we are", "Zabook (@ZabookBot) is an online booking service for specialists on Telegram. For any question about your data, "
                           "contact support: it’s in the app settings, or send /support."),
            ("What we store", [
                "your Telegram ID, name, username and language;",
                "the name and phone number you gave when booking;",
                "bookings: service, day, time, price, and marks for prepayment and whether the visit took place;",
                "reviews, waiting list, and messages with your specialist and with support;",
                "for specialists, also the name, address, contacts, services, schedule, prepayment details, client list and notes about clients;",
                "if a subscription is paid in Stars: the date, the number of Stars and the payment number. Telegram doesn’t give us your card details.",
            ]),
            ("Why", "To book you in, remind you of your visit, pass on messages, show specialists their schedule, and help when something "
                    "breaks. We don’t use this data for ads and we don’t sell it."),
            ("Who can see it", [
                "a specialist sees the names, phone numbers, bookings and messages of their own clients. Only the specialist sees their notes;",
                "clients see what a specialist says about themselves, and good reviews with the author’s name;",
                "the Zabook team, when we need to answer a question or fix a problem;",
                "Telegram, which carries every message;",
                "our hosting company: the bot runs on its server in the European Union. The server’s technical logs may keep IP addresses for a short time;",
                "public authorities, only if the law requires it.",
            ]),
            ("How long we keep it", "For as long as you use Zabook. Once a day we make a password-protected copy of the database in case something breaks. Deleted data stays in older copies until we erase them."),
            ("How to see, correct or delete it", "Write to support from your own Telegram account. We’ll reply and get it done within 30 days. "
                                                 "After deletion, the specialist keeps the booking without your name and phone number. "
                                                 "Messages already delivered in Telegram stay in the chats, and we keep payment records "
                                                 "for as long as the law requires."),
        ]),
        ("Terms of use", [
            ("What Zabook does", "It helps you book a visit and not forget it. The services themselves are provided by the specialist, who is "
                                 "responsible for quality, price and time; Zabook is not. By using the bot you agree to these terms."),
            ("For clients", "Give your own phone number. If you can’t come, cancel early so that someone else can have the time."),
            ("For specialists", [
                "be truthful about yourself and your services;",
                "add only clients who gave you their number themselves, and don’t send them ads without their consent;",
                "keep your dashboard key to yourself: anyone who has it can get in.",
            ]),
            ("Prepayment", "If a specialist asks for a prepayment, the client sends it directly to the specialist. Zabook doesn’t receive or hold "
                           "this money and can’t refund it: arrange refunds with the specialist. If the transfer isn’t marked in time, the "
                           "booking may be cancelled automatically. We warn you about the deadline."),
            ("Specialist subscription", "Zabook is free for clients. For specialists the first {days} are free, then it’s {price} per 30 days. You won’t "
                                        "be charged without your consent. If you don’t renew, new clients can’t book, but your dashboard and "
                                        "data stay. Telegram renews a subscription in Stars every 30 days; you can turn it off in "
                                        "Telegram settings."),
            ("Refunds", "Paid by mistake, or Zabook didn’t work because of us? Write to support or send /paysupport, and we’ll refund the payment."),
            ("If something doesn’t work", "We do our best to keep the bot running, but we can’t promise it always will: sometimes a server or "
                                          "Telegram itself goes down. For an important visit, confirm with your specialist directly."),
            ("What’s not allowed", "Cheating, spam, pretending to be someone else, or offering anything illegal. We may close access for this."),
            ("Changes", "If the terms change, the new version will appear on this page with a new date."),
        ]),
    ],
}


BOT = "ZabookBot"
TABS = (("ru", "RU"), ("uk", "UA"), ("en", "EN"))


def _rich(text: str, words: dict[str, str]) -> str:
    """Команды в тексте нажимаются: в приложении открывают поддержку, на странице — чат с ботом."""
    html = escape(text.format(**words))
    html = html.replace(f"@{BOT}", f"<b>@{BOT}</b>")
    return re.sub(r"(?<!\S)/(support|paysupport)\b", rf'<a href="https://t.me/{BOT}?text=/\1" data-act="support">/\1</a>', html)


def _block(value: str | list[str], words: dict[str, str]) -> str:
    if isinstance(value, list):
        return "<ul>" + "".join(f"<li>{_rich(x, words)}</li>" for x in value) + "</ul>"
    return f"<p>{_rich(value, words)}</p>"


def body(settings: Settings) -> str:
    """Вся страница на текущем языке — кусок HTML; оформление в webapp/legal.css."""
    root, lang = settings.root, get_lang()
    words = {"days": plural(root.trial_days, "день", "дня", "дней"), "price": price(root)}
    day = f"{fmt_date_long(UPDATED)}{',' if lang == 'en' else ''} {UPDATED.year}"
    tabs = "".join(f'<a href="?lang={code}" data-act="terms-lang" data-lang="{code}"' + (' class="on" aria-current="true"' if code == lang else "")
                   + f">{name}</a>" for code, name in TABS)
    html = (f'<h1>{escape(_("Политика конфиденциальности и условия использования"))}</h1>'
            f'<p class="legal-meta">{escape(_("Telegram-бот"))}: <b>@{BOT}</b><br>{escape(_("Редакция"))}: {escape(day)}</p>'
            f'<div class="legal-langs">{tabs}</div><hr>')
    for title, (first, *points) in PAGES.get(lang, PAGES[DEFAULT_LANG]):
        html += f"<h2>{escape(title)}</h2><p><b>{escape(first[0])}:</b> {_rich(first[1], words)}</p>"
        html += "".join(f"<h3>{n}. {escape(head)}</h3>{_block(value, words)}" for n, (head, value) in enumerate(points, 1))
    return html


# страница открывается и в браузере, и окном в Telegram: там раскрываем её на весь экран и берём тему приложения
STYLE = """:root{color-scheme:light;--card:#fff;--text:#0c1220;--hint:#6b7180;--sep:#e3e5eb;--fill:#f0f1f6;--accent:#2f6fea;--on-accent:#fff}
:root[data-scheme=dark]{color-scheme:dark;--card:#17181c;--text:#fff;--hint:#a0a4b0;--sep:#2c2e35;--fill:#26282f;--accent:#4c8dff}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%;background:var(--card)}
body{max-width:680px;margin:0 auto;padding:24px 20px 72px;font-family:-apple-system,system-ui,Roboto,sans-serif}.legal-brand{color:var(--text);margin-bottom:24px}"""
THEME = ("function look(d){document.documentElement.dataset.scheme=d?'dark':'light'}look(matchMedia('(prefers-color-scheme:dark)').matches);"
         "function tg(){var w=window.Telegram&&Telegram.WebApp;if(!w||!w.initData)return;w.ready();w.expand();look(w.colorScheme=='dark');"
         "try{var c=getComputedStyle(document.documentElement).getPropertyValue('--card').trim();"
         "if(c.length==4)c='#'+c[1]+c[1]+c[2]+c[2]+c[3]+c[3];w.setHeaderColor(c);w.setBackgroundColor(c)}catch(e){}}")


def brand(version: str) -> str:
    return f'<div class="legal-brand"><img src="/static/icon.png?v={version}" alt="" width="40" height="40">Zabook</div>'


def page(settings: Settings, lang: str, version: str = "") -> str:
    """Отдельная страница: ссылка для профиля бота и кнопка под /privacy."""
    with use_lang(lang):
        title = escape(_("Политика конфиденциальности и условия использования"))
        return (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                f"<title>{title} · Zabook</title><style>{STYLE}</style><link rel=\"stylesheet\" href=\"/static/legal.css?v={version}\">"
                f'<script>{THEME}</script><script async src="https://telegram.org/js/telegram-web-app.js" onload="tg()"></script></head>'
                f'<body>{brand(version)}<div class="legal">{body(settings)}</div></body></html>')
