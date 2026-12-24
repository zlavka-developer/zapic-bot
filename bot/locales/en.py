"""English. Key — the Russian source text from the code, value — the translation."""

MESSAGES: dict[str, str] = {
    # ── handlers ──
    "Отметьте хотя бы одну услугу": "Select at least one service",
    "Отменить запись": "Cancel booking",
    "Заявка отправлена мастеру": "Request sent to the specialist",
    "друг": "friend",
    "Режим мастера доступен только мастеру": "Specialist mode is only available to the specialist",
    "Вы в режиме мастера": "You're in specialist mode",
    "Вы в режиме клиента": "You're in client mode",
    "Ваш Telegram ID: {id}": "Your Telegram ID: {id}",
    "Чтобы получать заявки как мастер, впишите его в ADMIN_IDS в файле .env и перезапустите бота.":
        "To receive requests as the specialist, add it to ADMIN_IDS in the .env file and restart the bot.",
    "Я бот онлайн-записи и понимаю кнопки. Выберите, что нужно:":
        "I'm an online booking bot and I work with buttons. Choose what you need:",
    "Кнопка устарела — откройте меню заново: /start": "This button is outdated — open the menu again: /start",
    "пример": "sample",
    "Панель мастера": "Specialist panel",
    "Демо, вы в режиме мастера: здесь ваши тестовые записи и несколько примеров. Настоящий мастер видит всех "
    "клиентов. Чтобы записаться самому — «Режим клиента».":
        "Demo, you're in specialist mode: here are your test bookings and a few samples. The real specialist sees all "
        "clients. To book yourself, tap “Client mode”.",
    "Всё то же самое — удобнее в <b>кабинете мастера</b>: кнопка ниже.":
        "All of this is handier in the <b>specialist dashboard</b>: button below.",
    "Сегодня:": "Today:",
    "На 7 дней:": "Next 7 days:",
    "Ждут подтверждения:": "Awaiting confirmation:",
    "Ожидаемая выручка за 7 дней:": "Expected revenue for 7 days:",
    "Часовой пояс:": "Time zone:",
    "Раздел доступен только мастеру": "This section is only available to the specialist",
    "Панель доступна только мастеру.": "The panel is only available to the specialist.",
    "выходной": "day off",
    "записей нет": "no bookings",
    "запись|записи|записей": "booking|bookings|bookings",
    "Расписание на сегодня": "Today's schedule",
    "Перерыв: {ranges}": "Break: {ranges}",
    "Перерывы: {ranges}": "Breaks: {ranges}",
    "Свободно:": "Free:",
    "Свободных окон нет": "No free slots",
    "Расписание на неделю": "Weekly schedule",
    "Новых заявок нет": "No new requests",
    "Ждут подтверждения": "Awaiting confirmation",
    "Недостаточно прав для этой заявки": "You don't have access to this request",
    "Заявка уже обработана": "This request has already been handled",
    "Время этой записи уже прошло": "The time of this booking has already passed",
    "Без ответа · время визита прошло": "No answer · the visit time has passed",
    "Запись подтверждена": "Booking confirmed",
    "Запись отклонена": "Booking declined",
    "Запись #{id} подтверждена": "Booking #{id} confirmed",
    "Запись #{id} отклонена": "Booking #{id} declined",
    "Сначала запишитесь и подтвердите заявку в панели — потом пришлю напоминание.":
        "First make a booking and confirm it in the panel — then I'll send a reminder.",
    "Отправляю напоминание": "Sending a reminder",
    "Эта запись уже неактивна": "This booking is no longer active",
    "Запись сохранена": "Booking kept",
    "Запись не найдена": "Booking not found",
    "Запись отменена": "Booking cancelled",
    "Спасибо! Ждём вас": "Thank you! See you soon",

    # ── schedule editor ──
    "Мой график": "My schedule",
    "Демо: это ваша копия графика. Изменения видите только вы — запишитесь как клиент и проверьте, что "
    "закрытое время пропало.":
        "Demo: this is your copy of the schedule. Only you see the changes — book as a client and check that "
        "the closed time is gone.",
    "Часы работы": "Working hours",
    "весь день": "all day",
    "Закрыто для записи": "Closed for booking",
    "Ничего не закрыто — клиенты видят всё рабочее время.": "Nothing is closed — clients see all working hours.",
    "Клиенты видят изменения сразу.": "Clients see changes right away.",
    "Вернул исходный график.": "The original schedule is back.",
    "Часы по дням недели": "Hours by weekday",
    "Нажмите на день, чтобы изменить часы работы, добавить перерывы или сделать его выходным.":
        "Tap a day to change its working hours, add breaks or make it a day off.",
    "Выходной — клиенты не могут записаться на этот день недели.":
        "Day off — clients can't book on this weekday.",
    "Работаю {hours}": "Working {hours}",
    "На время перерыва клиенты не могут записаться. Перерыв повторяется каждую неделю.":
        "Clients can't book during a break. Breaks repeat every week.",
    "Перерывов нет": "No breaks",
    "Добавьте перерыв, если в какие-то часы не хотите принимать клиентов — например, обед. Можно несколько "
    "перерывов в день.":
        "Add a break if there are hours when you don't want to see clients — lunch, for example. You can add "
        "several breaks a day.",
    "Закрыть время только в одну дату — в «Закрыть день или часы».":
        "To close time on a single date, use “Close a day or hours”.",
    "сейчас {hours}": "now {hours}",
    "Во сколько начинаете работу?": "What time do you start?",
    "начало в {time}": "starts at {time}",
    "До скольки работаете?": "What time do you finish?",
    "сохранено.": "saved.",
    "Сохранено": "Saved",
    "{day} теперь выходной.": "{day} is now a day off.",
    "В этот день нет свободного рабочего времени для перерыва": "There's no free working time for a break on this day",
    "Перерыв": "Break",
    "Во сколько начинается перерыв?": "What time does the break start?",
    "Перерыв не может начаться в это время": "A break can't start at this time",
    "с {time}": "from {time}",
    "До скольки перерыв?": "Until what time?",
    "Это время уже занято другим перерывом": "This time is already taken by another break",
    "Перерыв {range} добавлен: клиенты больше не видят это время ({day}). Уже сделанные записи остаются в силе.":
        "Break {range} added: clients no longer see this time ({day}). Existing bookings stay as they are.",
    "Перерыв добавлен": "Break added",
    "Перерыв {range} теперь каждый рабочий день: {days}.": "Break {range} is now on every working day: {days}.",
    "Готово": "Done",
    "Перерыв {range} убран — это время снова открыто для записи.":
        "Break {range} removed — this time is open for booking again.",
    "Перерыв убран": "Break removed",
    "Закрыть день или часы": "Close a day or hours",
    "Выберите дату: в ней можно закрыть весь день (отпуск, больничный) или отдельные часы.":
        "Choose a date: you can close the whole day (vacation, sick leave) or separate hours.",
    "закрыты некоторые часы": "some hours closed",
    "день закрыт": "day closed",
    "выходной по графику": "regular day off",
    "День закрыт для записи — клиенты его не видят.": "The day is closed for booking — clients don't see it.",
    "По графику выходной.": "A regular day off.",
    "Чтобы работать в этот день недели, поменяйте часы в разделе «Часы по дням недели».":
        "To work on this weekday, change the hours in “Hours by weekday”.",
    "Нажмите на час, чтобы закрыть его для записи — он станет красным. Нажмите ещё раз, чтобы открыть.":
        "Tap an hour to close it for booking — it turns red. Tap again to open it.",
    "Перерыв по графику: {ranges} — меняется в «Часы по дням недели».":
        "Regular break: {ranges} — change it in “Hours by weekday”.",
    "Перерывы по графику: {ranges} — меняются в «Часы по дням недели».":
        "Regular breaks: {ranges} — change them in “Hours by weekday”.",
    "Записей на этот день: {n}.": "Bookings on this day: {n}.",
    "Часы с записями отмечены {icon}.": "Hours with bookings are marked {icon}.",
    "Закрытие не отменяет уже сделанные записи.": "Closing doesn't cancel existing bookings.",
    "Эта дата уже прошла": "This date has passed",
    "{time} — перерыв по графику. Его можно поменять в «Часы по дням недели».":
        "{time} is a regular break. You can change it in “Hours by weekday”.",
    "{time} закрыто": "{time} closed",
    "{time} открыто": "{time} opened",
    "День закрыт": "Day closed",
    "День открыт": "Day opened",

    # ── settings ──
    "Настройки": "Settings",
    "Язык: {lang}": "Language: {lang}",
    "сейчас {time}": "now {time}",
    "В этом поясе заданы часы работы и свободное время для клиентов, по нему же приходят напоминания.":
        "Working hours and free slots for clients are set in this time zone, and reminders follow it too.",
    "Демо: пояс меняется только в вашей копии графика.": "Demo: the time zone changes only in your copy of the schedule.",
    "Выберите язык:": "Choose a language:",
    "Назад": "Back",
    "Готово: язык — {lang}.": "Done: language — {lang}.",
    "Часовой пояс меняет мастер": "Only the specialist can change the time zone",
    "Часовой пояс": "Time zone",
    "Сейчас: {tz}": "Current: {tz}",
    "Выберите город в том же поясе, что и салон. Часы работы останутся прежними (например, 10:00–20:00) — но "
    "уже по новому местному времени.":
        "Choose a city in the same time zone as the studio. Working hours stay the same (e.g. 10:00–20:00) — "
        "but in the new local time.",
    "Часовой пояс: {tz}": "Time zone: {tz}",

    # ── keyboards ──
    "Главное меню": "Main menu",
    "сейчас": "current",
    "Я клиент": "I'm a client",
    "Я мастер": "I'm a specialist",
    "Перейти в режим мастера": "Switch to specialist mode",
    "Режим клиента": "Client mode",
    "Записаться": "Book",
    "Мои записи": "My bookings",
    "Услуги и цены": "Services & prices",
    "Как нас найти": "How to find us",
    "Что умеет бот": "What the bot can do",
    "Записаться в приложении": "Book in the app",
    "Далее": "Next",
    "К услугам": "To services",
    "Другой день": "Another day",
    "Да, всё верно": "Yes, that's right",
    "Указать другие данные": "Use other details",
    "Другое время": "Another time",
    "Отправить мой номер": "Send my number",
    "Подтвердить запись": "Confirm booking",
    "Изменить время": "Change time",
    "Изменить данные": "Change details",
    "Отменить": "Cancel",
    "Отменить {when}": "Cancel {when}",
    "Записаться ещё": "Book again",
    "Да, отменить": "Yes, cancel",
    "Нет, оставить": "No, keep it",
    "Показать на карте": "Show on map",
    "Написать мастеру": "Message the specialist",
    "Попробовать записаться": "Try booking",
    "Попробовать как мастер": "Try as a specialist",
    "Выбрать другое время": "Choose another time",
    "Приду": "I'll be there",
    "Подтвердить": "Confirm",
    "Отклонить": "Decline",
    "Открыть кабинет мастера": "Open specialist dashboard",
    "Сегодня": "Today",
    "Неделя": "Week",
    "Язык и пояс": "Language & time zone",
    "Обновить": "Refresh",
    "Вернуть исходный график": "Restore the original schedule",
    "перерыв|перерыва|перерывов": "break|breaks|breaks",
    "во все рабочие дни": "on all working days",
    "Изменить часы работы": "Change working hours",
    "Добавить перерыв": "Add a break",
    "Убрать перерыв {range}": "Remove break {range}",
    "Сделать выходным": "Make it a day off",
    "Сделать рабочим днём": "Make it a working day",
    "К дням недели": "To weekdays",
    "Другое начало": "Another start",
    "Открыть день для записи": "Open the day for booking",
    "Закрыть весь день": "Close the whole day",
    "К выбору дня": "To day selection",

    # ── bot profile ──
    "Онлайн-запись к мастеру за минуту — без переписки в директе.":
        "Book an appointment with the specialist in a minute — no back-and-forth messages.",
    "Выберите услугу, день и свободное время": "Choose a service, a day and a free time",
    "Мастер подтвердит запись, и вам придёт уведомление": "The specialist confirms the booking and you get a notification",
    "За 24 часа до визита бот напомнит о записи": "The bot reminds you 24 hours before the visit",
    "Свои записи можно посмотреть и отменить в любой момент": "You can view and cancel your bookings at any time",
    "Нажмите «Старт», чтобы записаться.": "Tap “Start” to book.",
    "Онлайн-запись к мастеру 24/7: услуга, день, время — готово. Напоминание за сутки до визита.":
        "Online booking 24/7: service, day, time — done. A reminder one day before the visit.",
    "Сменить роль: клиент или мастер": "Switch role: client or specialist",
    "Настройки: язык и часовой пояс": "Settings: language and time zone",
    "Приложение": "App",

    # ── schedule rules ──
    "Неверное время перерыва": "Invalid break time",
    "Перерыв задаётся с шагом 30 минут, начало раньше конца":
        "Breaks are set in 30-minute steps, and the start must be before the end",
    "В выходной перерыв не нужен": "No break needed on a day off",
    "Перерыв должен быть внутри рабочего времени": "A break must be within working hours",
    "Перерыв занял бы весь день ({day}) — лучше сделать его выходным":
        "The break would take the whole day ({day}) — better make it a day off",
    "Не больше {n} перерывов в день": "No more than {n} breaks a day",
    "Это время не попадает в рабочие часы": "This time is outside working hours",
    "Неверный день недели": "Invalid weekday",

    # ── messages ──
    "Подтверждена · клиент придёт": "Confirmed · client is coming",
    "Отменена клиентом": "Cancelled by the client",
    "Отменена мастером": "Cancelled by the specialist",
    "Ожидает подтверждения мастера": "Awaiting the specialist's confirmation",
    "Подтверждена": "Confirmed",
    "Отклонена мастером": "Declined by the specialist",
    "Отменена": "Cancelled",
    "Здравствуйте, {name}!": "Hello, {name}!",
    "Это онлайн-запись в <b>{salon}</b> — {tagline}.": "This is online booking at <b>{salon}</b> — {tagline}.",
    "Запишу вас к мастеру за минуту, без переписки в директе.":
        "I'll book you with the specialist in a minute, no back-and-forth messages.",
    "Мастер подтвердит запись — я пришлю уведомление": "The specialist confirms the booking — I'll notify you",
    "Напомню о визите за 24 часа": "I'll remind you 24 hours before the visit",
    "Это демо-бот, вы в режиме клиента.": "This is a demo bot, you're in client mode.",
    "Запишитесь, а потом нажмите «Перейти в режим мастера» — увидите, как ваша заявка выглядит у мастера.":
        "Make a booking, then tap “Switch to specialist mode” — you'll see how your request looks to the specialist.",
    "Это демо-бот онлайн-записи в <b>{salon}</b>. Его можно попробовать с двух сторон — как клиент и как "
    "мастер. Кто вы?":
        "This is a demo online booking bot for <b>{salon}</b>. You can try it from both sides — as a client "
        "and as the specialist. Who are you?",
    "Выберите, в каком режиме открыть бота:": "Choose how to open the bot:",
    "Записаться на одну или несколько услуг, выбрать день и свободное время, посмотреть и отменить свои "
    "записи, узнать цены и адрес.":
        "Book one or several services, pick a day and a free time, view and cancel your bookings, check "
        "prices and the address.",
    "Получать заявки и подтверждать их одной кнопкой, смотреть расписание на сегодня и неделю, настраивать "
    "свой график и вести клиентов в кабинете мастера.":
        "Get requests and confirm them with one tap, see today's and the week's schedule, set up your working "
        "hours and manage clients in the specialist dashboard.",
    "Роль можно сменить в любой момент: кнопкой в меню или командой /role.":
        "You can switch roles at any time: with a menu button or the /role command.",
    "Язык и часовой пояс — в /settings.": "Language and time zone — in /settings.",
    "Режим мастера доступен только мастеру. Вы пользуетесь ботом как клиент.":
        "Specialist mode is only available to the specialist. You're using the bot as a client.",
    "Чем могу помочь?": "How can I help?",
    "Что умеет этот бот": "What this bot can do",
    "Бот принимает онлайн-запись к мастеру в Telegram. Клиенты записываются сами, без переписки в директе.":
        "The bot takes online bookings for a beauty specialist in Telegram. Clients book themselves, no back-and-forth "
        "messages.",
    "Две роли:": "Two roles:",
    "клиент и мастер — у каждой своё меню и свои функции. Переключиться можно командой /role.":
        "client and specialist — each has its own menu and features. Switch with the /role command.",
    "Для кого:": "Who it's for:",
    "мастера маникюра, барберы, бровисты, массажисты, косметологи и все, кто сейчас записывает клиентов "
    "вручную.":
        "nail artists, barbers, brow artists, massage therapists, cosmetologists and anyone who books clients "
        "by hand today.",
    "Возможности:": "Features:",
    "Клиент сам выбирает одну или несколько услуг, день и свободное время, оставляет имя и телефон.":
        "The client picks one or several services, a day and a free time, and leaves a name and phone number.",
    "Мастеру сразу приходит готовая запись с кнопками «Подтвердить» и «Отклонить».":
        "The specialist instantly gets the booking with “Confirm” and “Decline” buttons.",
    "Клиент получает уведомление о том, что запись подтверждена или отклонена.":
        "The client is notified when the booking is confirmed or declined.",
    "За 24 часа до визита бот напоминает клиенту, и тот отвечает «Приду» или «Отменить».":
        "24 hours before the visit the bot reminds the client, who answers “I'll be there” or “Cancel”.",
    "Занятое время скрыто, поэтому двойных записей не бывает.": "Booked time is hidden, so there are no double bookings.",
    "Клиент может посмотреть и отменить свои записи.": "Clients can view and cancel their bookings.",
    "В разделах «Услуги и цены» и «Как нас найти» есть адрес, график и контакты.":
        "“Services & prices” and “How to find us” show the address, working hours and contacts.",
    "У мастера есть панель с расписанием на сегодня и на неделю.":
        "The specialist has a panel with today's and the week's schedule.",
    "Мастер сам меняет график в боте: часы работы по дням, перерывы, выходные, отпуск, закрытые часы — "
    "клиенты видят только то время, когда можно записаться.":
        "The specialist edits the schedule right in the bot: hours by day, breaks, days off, vacations, closed "
        "hours — clients only see the time they can actually book.",
    "Мини-приложение прямо в Telegram: клиенту — запись в пару касаний, мастеру — кабинет с лентой записей, "
    "заявками, клиентами, графиком и записью клиента, который позвонил по телефону.":
        "A mini app right in Telegram: booking in a couple of taps for clients, and a dashboard for the specialist "
        "with a bookings feed, requests, clients, the schedule and booking someone who called by phone.",
    "Три языка — русский, украинский и английский — и любой часовой пояс.":
        "Three languages — Russian, Ukrainian and English — and any time zone.",
    "Что это даёт мастеру:": "What the specialist gets:",
    "меньше времени на переписку, меньше неявок благодаря напоминаниям, а запись работает 24/7 — даже когда "
    "мастер занят клиентом или спит.":
        "less time on messaging, fewer no-shows thanks to reminders, and booking works 24/7 — even when the "
        "specialist is with a client or asleep.",
    "График работы": "Working hours",
    "Шаг {n} из 4 · {title}": "Step {n} of 4 · {title}",
    "Отметьте одну или несколько услуг:": "Select one or several services:",
    "Услуги": "Services",
    "Выбрано:": "Selected:",
    "Нажмите «Далее», чтобы выбрать день.": "Tap “Next” to choose a day.",
    "Столько услуг не поместится в один визит — уберите что-нибудь":
        "That many services won't fit into one visit — remove something",
    "День": "Day",
    "Выберите удобный день. Показаны только дни, где есть свободное время:":
        "Choose a convenient day. Only days with free time are shown:",
    "В ближайшие дни нет свободного окна такой длины. Уберите одну из услуг или загляните позже.":
        "There's no free slot this long in the coming days. Remove one of the services or check back later.",
    "Время": "Time",
    "занятое скрыто": "booked time is hidden",
    "Ниже — только свободное время": "Only free times are shown below",
    "Нажмите на время начала визита. Визит займёт {duration}: например, {example}.":
        "Tap the start time of your visit. It will take {duration}: for example, {example}.",
    "На этот день всё уже занято. Выберите другой день.": "This day is fully booked. Please choose another day.",
    "Записать вас с этими данными?": "Book you with these details?",
    "Как вас зовут? Напишите имя сообщением.": "What's your name? Send it as a message.",
    "Контакты": "Contacts",
    "Напишите, пожалуйста, имя текстом — от 2 до 40 символов.": "Please type your name — 2 to 40 characters.",
    "Приятно познакомиться, {name}!": "Nice to meet you, {name}!",
    "Теперь номер телефона — нажмите кнопку «Отправить мой номер» внизу или напишите номер сообщением.":
        "Now your phone number — tap “Send my number” below or type the number as a message.",
    "Не похоже на номер телефона. Пример:": "That doesn't look like a phone number. Example:",
    "Всё верно?": "Is everything correct?",
    "Проверьте запись": "Check your booking",
    "Заявка отправлена!": "Request sent!",
    "Мастер подтвердит запись в ближайшее время — я сразу пришлю уведомление.":
        "The specialist will confirm the booking shortly — I'll notify you right away.",
    "Выберите, пожалуйста, другое:": "Please choose another one:",
    "Ой, это время только что заняли.": "Oops, this time was just taken.",
    "У вас уже {n} активные записи — это максимум.": "You already have {n} active bookings — that's the maximum.",
    "Отмените одну из них в «Моих записях», чтобы записаться снова.":
        "Cancel one of them in “My bookings” to book again.",
    "Запись не создана. Возвращайтесь, когда будет удобно!": "No booking was made. Come back whenever it suits you!",
    "Эта запись уже неактуальна. Начните заново:": "This booking flow is outdated. Start again:",
    "У вас пока нет предстоящих записей. Запишитесь — это займёт минуту":
        "You have no upcoming bookings yet. Book one — it takes a minute",
    "Отменить запись?": "Cancel the booking?",
    "Запись отменена. Время освободилось для других клиентов.":
        "Booking cancelled. The time is now free for other clients.",
    "Запись подтверждена!": "Booking confirmed!",
    "Напомню о визите за 24 часа. До встречи!": "I'll remind you 24 hours before. See you!",
    "Мастер не сможет принять вас в это время": "The specialist can't see you at this time",
    "Пожалуйста, выберите другое время — свободные окна ещё есть.":
        "Please choose another time — there are still free slots.",
    "Мастер отменил вашу запись": "The specialist cancelled your booking",
    "Извините за неудобство! Выберите, пожалуйста, другое время.":
        "Sorry for the inconvenience! Please choose another time.",
    "Напоминание о записи": "Booking reminder",
    "Ждём вас <b>{date} в {time}</b>": "We're expecting you <b>{date} at {time}</b>",
    "Пожалуйста, подтвердите визит:": "Please confirm your visit:",
    "Отлично, ждём вас!": "Great, see you then!",
    "{date} в {time}": "{date} at {time}",
    "Если планы изменятся — отменить запись можно в «Моих записях».":
        "If your plans change, you can cancel in “My bookings”.",
    "Демо: так эту заявку видит мастер. Нажмите «Подтвердить» или «Отклонить» и посмотрите, какое "
    "уведомление придёт клиенту.":
        "Demo: this is how the specialist sees the request. Tap “Confirm” or “Decline” and see which notification "
        "the client gets.",
    "Демо: такое уведомление получит мастер.": "Demo: this is the notification the specialist gets.",
    "Новая запись #{id}": "New booking #{id}",
    "Запись #{id}": "Booking #{id}",
    "Клиент отменил запись #{id}": "The client cancelled booking #{id}",
    "Время снова доступно для записи.": "The time is available for booking again.",
    "Клиент подтвердил визит": "The client confirmed the visit",

    # ── formatting ──
    "ч": "h",
    "мин": "min",
    "сегодня": "today",
    "завтра": "tomorrow",
    "Завтра": "Tomorrow",
    "перерыв {ranges}": "break {ranges}",
    "перерывы {ranges}": "breaks {ranges}",

    # ── mini app API ──
    "Неверная дата": "Invalid date",
    "Эта дата недоступна": "This date isn't available",
    "Неверный запрос": "Invalid request",
    "Откройте приложение из Telegram": "Open the app from Telegram",
    "Сессия устарела — закройте и снова откройте приложение": "Session expired — close and reopen the app",
    "Что-то пошло не так. Попробуйте ещё раз.": "Something went wrong. Please try again.",
    "Кабинет доступен только мастеру": "The dashboard is only available to the specialist",
    "Такого языка нет": "No such language",
    "Такой темы нет": "There is no such theme",
    "Такого часового пояса нет в списке": "This time zone isn't on the list",
    "Выберите время": "Choose a time",
    "Напишите имя — 2–40 букв": "Enter a name — 2–40 letters",
    "Проверьте номер телефона — например, +7 900 123-45-67": "Check the phone number — e.g. +7 900 123-45-67",
    "У вас уже {n} активные записи — это максимум. Отмените одну, чтобы записаться снова.":
        "You already have {n} active bookings — that's the maximum. Cancel one to book again.",
    "Это время только что заняли — выберите другое": "This time was just taken — choose another",
    "Это пример записи — им управлять нельзя": "This is a sample booking — it can't be managed",
    "Неизвестное действие": "Unknown action",
    "Запись уже изменилась — обновите экран": "The booking has changed — refresh the screen",
    "Выберите хотя бы одну услугу": "Choose at least one service",
    "Такой услуги нет": "No such service",
    "Укажите имя клиента": "Enter the client's name",
    "Проверьте номер телефона": "Check the phone number",
    "Это время уже занято — выберите другое": "This time is already taken — choose another",
    "Рабочий день — минимум 1 час, начало раньше конца":
        "A working day is at least 1 hour, and the start must be before the end",
    "Этот час вне рабочего времени": "This hour is outside working hours",
    "Это время — перерыв по графику": "This time is a regular break",
    "Сбросить можно только демо-копию графика": "Only the demo copy of the schedule can be reset",

    # ── demo studio data ──
    "Анна": "Anna",
    "маникюр, педикюр и брови": "manicure, pedicure and brows",
    "г. Москва, ул. Примерная, д. 1, офис 12": "1 Primernaya St, office 12, Moscow",
    "Вход со двора, второй этаж. Домофон 12.": "Entrance from the courtyard, second floor. Intercom 12.",
    "Маникюр без покрытия": "Manicure, no polish",
    "Обработка кутикулы, форма, уход.": "Cuticle care, shaping, nail care.",
    "Маникюр + гель-лак": "Manicure + gel polish",
    "Снятие, маникюр, покрытие в один тон.": "Removal, manicure, single-color polish.",
    "Наращивание ногтей": "Nail extensions",
    "Любая длина и форма, покрытие включено.": "Any length and shape, polish included.",
    "Педикюр с покрытием": "Pedicure with polish",
    "Аппаратный педикюр + гель-лак.": "Machine pedicure + gel polish.",
    "Коррекция и окрашивание бровей": "Brow shaping and tinting",
    "Подбор формы, коррекция, окрашивание.": "Shape selection, shaping, tinting.",
    "Ламинирование бровей": "Brow lamination",
    "Долговременная укладка, держится 4–6 недель.": "Long-lasting styling, holds for 4–6 weeks.",

    # ── time zone cities ──
    "Лос-Анджелес": "Los Angeles",
    "Нью-Йорк": "New York",
    "Лондон": "London",
    "Берлин": "Berlin",
    "Варшава": "Warsaw",
    "Калининград": "Kaliningrad",
    "Киев": "Kyiv",
    "Кишинёв": "Chișinău",
    "Минск": "Minsk",
    "Москва": "Moscow",
    "Стамбул": "Istanbul",
    "Самара": "Samara",
    "Тбилиси": "Tbilisi",
    "Ереван": "Yerevan",
    "Баку": "Baku",
    "Дубай": "Dubai",
    "Екатеринбург": "Yekaterinburg",
    "Ташкент": "Tashkent",
    "Алматы": "Almaty",
    "Омск": "Omsk",
    "Новосибирск": "Novosibirsk",
    "Красноярск": "Krasnoyarsk",
    "Иркутск": "Irkutsk",
    "Якутск": "Yakutsk",
    "Владивосток": "Vladivostok",
    "Магадан": "Magadan",
    "Камчатка": "Kamchatka",

    # ── demo sample client names ──
    "Мария": "Maria",
    "Ольга": "Olga",
    "Екатерина": "Ekaterina",
    "Светлана": "Svetlana",
    "Дарья": "Daria",
    "Ирина": "Irina",
    "Наталья": "Natalia",
    "Алина": "Alina",
    "Виктория": "Victoria",

    # ── reminders 2 h before, reviews, «time for your next visit» ──
    'Брови — идеально, форму подобрали с первого раза. Спасибо!': 'My brows are perfect — the shape was spot on the first time. Thank you!',
    'Будем рады видеть вас снова.': "We'd love to see you again.",
    'Демо: это сообщение клиент получит {when}.': 'Demo: the client will get this message {when}.',
    'За 2 часа — ещё одно короткое напоминание с адресом.': '2 hours before — one more short reminder with the address.',
    'Записаться снова': 'Book again',
    'Запишитесь в пару касаний: услуги уже выбраны, осталось выбрать удобное время.': 'Book in a couple of taps: the services are already selected, just pick a convenient time.',
    'Как прошёл визит?': 'How was your visit?',
    'Клиент недоволен — лучше написать ему и разобраться.': "The client is unhappy — it's best to message them and sort it out.",
    'Клиентам видны только оценки 4–5 с текстом.': 'Clients only see 4–5 star ratings with a comment.',
    'Напишите отзыв текстом — до 1000 символов. Или нажмите «Пропустить».': 'Please write your review as text — up to 1000 characters. Or tap “Skip”.',
    'Напишите пару слов о визите одним сообщением — отзыв увидят другие клиенты. Или нажмите «Пропустить».': 'Write a few words about your visit in one message — other clients will see your review. Or tap “Skip”.',
    'Напишите, что пошло не так, — мастер прочитает и постарается исправить. Этот отзыв увидит только мастер. Или нажмите «Пропустить».': 'Tell us what went wrong — the specialist will read it and try to fix it. Only the specialist will see this review. Or tap “Skip”.',
    'Не напоминать': "Don't remind me",
    'Новая оценка': 'New rating',
    'Опаздываете — позвоните: {phone}': 'Running late? Call: {phone}',
    'Новый отзыв · {name}': 'New review · {name}',
    'Отзывов пока нет. После визита бот попросит клиентов оценить работу мастера.': 'No reviews yet. After each visit the bot will ask clients to rate the specialist.',
    'Отзывы': 'Reviews',
    'Отзывы клиентов': 'Client reviews',
    'Отправляю сообщения после визита': 'Sending the after-visit messages',
    'Оцените, пожалуйста, работу мастера от 1 до 5 — это пара секунд, а мастеру очень важно.': 'Please rate the specialist from 1 to 5 — it takes a couple of seconds and means a lot to them.',
    'Очень аккуратный маникюр, покрытие держится уже три недели. Записываюсь снова!': 'Very neat manicure, the polish has lasted three weeks already. Booking again!',
    'Планы поменялись — нажмите «Отменить», мастер сразу узнает.': 'Plans changed? Tap “Cancel” and the specialist will know right away.',
    'Пора снова к мастеру?': 'Time for your next visit?',
    'После визита бот просит оценить работу мастера и оставить отзыв: хорошие видят другие клиенты, а о плохой оценке мастер узнаёт сразу.': 'After the visit the bot asks the client to rate the specialist and leave a review: other clients see the good ones, and the specialist learns about a bad rating right away.',
    'Пропустить': 'Skip',
    'С прошлого визита прошло {weeks}:': "It's been {weeks} since your last visit:",
    'Скоро ваш визит': 'Your visit is coming up',
    'Спасибо за отзыв!': 'Thank you for your review!',
    'Спасибо за оценку!': 'Thank you for your rating!',
    'Спасибо за честную оценку': 'Thank you for your honest rating',
    'Спасибо!': 'Thank you!',
    'Тест: напоминания': 'Test: reminders',
    'Тест: после визита': 'Test: after the visit',
    'Удобно, что записалась в Telegram за минуту и пришло напоминание. Педикюр отличный.': 'Love that I booked in Telegram in a minute and got a reminder. Great pedicure.',
    'Хорошо, больше не буду напоминать. Записаться можно в любой момент — кнопка ниже.': "OK, I won't remind you anymore. You can book any time — button below.",
    'Через 3–6 недель (у каждой услуги свой срок) бот сам напоминает: «Пора снова к мастеру» — и записывает на те же услуги в пару касаний.': 'After 3–6 weeks (each service has its own interval) the bot reminds the client: “Time for your next visit” — and books the same services in a couple of taps.',
    'видите только вы': 'only you can see this',
    'за 2 часа до визита': '2 hours before the visit',
    'неделя|недели|недель': 'week|weeks|weeks',
    'оценка|оценки|оценок': 'rating|ratings|ratings',
    'через несколько недель, когда пора обновить': "a few weeks later, when it's time for a refresh",
    'через пару часов после визита': 'a couple of hours after the visit',
}
