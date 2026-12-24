/* Мини-приложение записи — Telegram Mini App. Две роли, как в боте:
   клиент записывается и смотрит свои записи, мастер работает в кабинете.
   Без сборки и фреймворков: состояние в объектах S и C, экраны — функции, которые возвращают HTML. */
(() => {
  'use strict';

  const tg = window.Telegram && window.Telegram.WebApp;
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const esc = (v) => String(v == null ? '' : v).replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const has = (ver) => !!(tg && tg.isVersionAtLeast && tg.isVersionAtLeast(ver));

  // ── язык ──────────────────────────────────────────────────────────────
  // Исходные строки — русские: t('Записаться'). Перевод ищется в window.I18N[язык] (i18n.js) по этому
  // тексту; если его там нет — показывается русский. Подстановки — через {имя}: t('Мастер {name}', { name }).
  // Одинаковый русский текст с разным смыслом различаем пометкой после «##»: t('День##время суток').

  const LANGS = ['ru', 'uk', 'en'];
  const langFromCode = (code) => {
    const c = String(code || '').toLowerCase();
    return c.startsWith('uk') ? 'uk' : c.startsWith('en') ? 'en' : 'ru';
  };
  // до ответа сервера — язык приложения Telegram, потом — выбор человека из bootstrap
  let LANG = langFromCode((tg && tg.initDataUnsafe && tg.initDataUnsafe.user && tg.initDataUnsafe.user.language_code) || navigator.language);

  function t(s, vars) {
    const dict = window.I18N && window.I18N[LANG];
    const out = (dict && dict[s]) || s.split('##')[0];
    return vars ? out.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? vars[k] : m)) : out;
  }

  // форма слова для числа; формы — через «|»: plural(5, t('запись|записи|записей')) → «5 записей» / «5 записів» / «5 bookings»
  function plural(n, forms, withNum = true) {
    const [one, few, many] = forms.split('|');
    let w;
    if (LANG === 'en') w = n === 1 ? one : many;
    else {
      const m10 = n % 10, m100 = n % 100;
      w = m10 === 1 && m100 !== 11 ? one : (m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14) ? few : many);
    }
    return withNum ? `${n} ${w}` : w;
  }

  function setLang(lang) {
    LANG = LANGS.includes(lang) ? lang : 'ru';
    document.documentElement.lang = LANG;
    document.title = t('Запись к мастеру');
  }

  // ── форматирование ────────────────────────────────────────────────────

  // дни недели и месяцы переводятся списком целиком (через «|»)
  const WD = () => t('Пн|Вт|Ср|Чт|Пт|Сб|Вс').split('|');
  const WD_FULL = () => t('Понедельник|Вторник|Среда|Четверг|Пятница|Суббота|Воскресенье').split('|');
  const WD_PLURAL = () => t('по понедельникам|по вторникам|по средам|по четвергам|по пятницам|по субботам|по воскресеньям').split('|');
  const MONTHS = () => t('января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря').split('|');
  const MONTHS_SHORT = () => t('янв|фев|мар|апр|мая|июн|июл|авг|сен|окт|ноя|дек').split('|');

  const pad = (n) => String(n).padStart(2, '0');
  const hm = (m) => `${pad(Math.floor(m / 60))}:${pad(m % 60)}`;
  const range = (s, e) => `${hm(s)}–${hm(e)}`;
  const toDate = (iso) => new Date(iso + 'T00:00:00Z');
  const weekday = (iso) => (toDate(iso).getUTCDay() + 6) % 7;
  const dayNum = (iso) => toDate(iso).getUTCDate();
  const addDays = (iso, n) => { const d = toDate(iso); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
  const diffDays = (a, b) => Math.round((toDate(a) - toDate(b)) / 864e5);
  const money = (n) => `${Number(n).toLocaleString({ uk: 'uk-UA', en: 'en-US' }[LANG] || 'ru-RU')} ₽`;

  function dur(m) {
    const h = Math.floor(m / 60), r = m % 60;
    if (!h) return t('{m} мин', { m: r });
    return r ? t('{h} ч {m} мин', { h, m: r }) : t('{h} ч', { h });
  }
  function relDay(iso) {
    const diff = diffDays(iso, S.boot.today);
    return diff === 0 ? t('Сегодня') : diff === 1 ? t('Завтра') : diff === -1 ? t('Вчера') : null;
  }
  // порядок числа и месяца тоже берётся из перевода: «4 декабря» / «December 4», «4 дек» / «Dec 4»
  const dmLong = (iso) => { const d = toDate(iso); return t('{d} {month}', { d: d.getUTCDate(), month: MONTHS()[d.getUTCMonth()] }); };
  const dm = (iso) => { const d = toDate(iso); return t('{d} {mon}', { d: d.getUTCDate(), mon: MONTHS_SHORT()[d.getUTCMonth()] }); };
  const dayLong = (iso) => `${relDay(iso) || WD_FULL()[weekday(iso)]}, ${dmLong(iso)}`;
  const dayShort = (iso) => `${relDay(iso) || WD()[weekday(iso)]}, ${dm(iso)}`;
  const whenShort = (iso, start) => `${relDay(iso) || dm(iso)}, ${hm(start)}`;
  // со строчной буквы посреди фразы («чт, 4 дек»); в английском дни недели и месяцы пишутся с заглавной
  const lc = (s) => (LANG === 'en' ? s.replace(/^(Today|Tomorrow|Yesterday)\b/, (w) => w.toLowerCase()) : s.toLowerCase());
  const phoneHref = (p) => 'tel:' + String(p || '').replace(/[^\d+]/g, '');
  const initials = (name) => String(name || '?').trim().split(/\s+/).slice(0, 2).map((w) => w[0]).join('').toUpperCase();
  const AVATAR = [['#ff8a65', '#f4511e'], ['#ba68c8', '#8e24aa'], ['#4fc3f7', '#039be5'], ['#81c784', '#43a047'],
    ['#ffb74d', '#fb8c00'], ['#f06292', '#d81b60'], ['#7986cb', '#3949ab'], ['#4db6ac', '#00897b']];
  function avatar(name, cls = '') {
    let h = 0;
    for (const ch of String(name)) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
    const [a, b] = AVATAR[h % AVATAR.length];
    return `<div class="avatar ${cls}" style="background:linear-gradient(135deg,${a},${b})">${esc(initials(name))}</div>`;
  }

  // ── иконки ────────────────────────────────────────────────────────────

  const I = {
    calendar: '<rect x="3" y="4.5" width="18" height="16.5" rx="3.5"/><path d="M3 9.5h18M8 2.5v4M16 2.5v4"/>',
    inbox: '<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>',
    users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    phone: '<path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.8 19.8 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.12 4.18 2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72c.13.96.36 1.9.7 2.81a2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.91.34 1.85.57 2.81.7A2 2 0 0 1 22 16.92z"/>',
    send: '<path d="m22 2-7 20-4-9-9-4z"/><path d="M22 2 11 13"/>',
    copy: '<rect x="9" y="9" width="12" height="12" rx="2.5"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
    check: '<path d="M20 6 9 17l-5-5"/>',
    x: '<path d="M18 6 6 18M6 6l12 12"/>',
    lock: '<rect x="4" y="11" width="16" height="10" rx="2.5"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
    chevron: '<path d="m9 18 6-6-6-6"/>',
    refresh: '<path d="M21 12a9 9 0 1 1-2.64-6.36L21 8"/><path d="M21 3v5h-5"/>',
    sliders: '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/>',
    scissors: '<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M20 4 8.12 15.88M14.47 14.48 20 20M8.12 8.12 12 12"/>',
    wallet: '<path d="M19 7V5a2 2 0 0 0-2-2H5a2 2 0 0 0 0 4h14a2 2 0 0 1 2 2v3m0 4v3a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5"/><path d="M21 12h-4a2 2 0 0 0 0 4h4z"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 16v-4M12 8h.01"/>',
    moon: '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
    spark: '<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"/><path d="M19 3v4M21 5h-4"/>',
    party: '<path d="M5.8 11.3 2 22l10.7-3.79"/><path d="M4 3h.01M22 8h.01M15 2h.01M22 20h.01M22 2l-2.24.75a2.9 2.9 0 0 0-1.96 3.12c.1.86-.57 1.63-1.45 1.63h-.38c-.86 0-1.6.6-1.76 1.44L14 10"/><path d="m11 13 4.5 4.5c.55.55.42 1.48-.27 1.85L13 20.5"/><path d="M9.5 10.5 7 7"/>',
    user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    briefcase: '<rect x="3" y="7" width="18" height="13" rx="2.5"/><path d="M8 7V5.5A2.5 2.5 0 0 1 10.5 3h3A2.5 2.5 0 0 1 16 5.5V7M3 13h18"/>',
    pin: '<path d="M12 21s-7-6.1-7-11.5a7 7 0 0 1 14 0C19 14.9 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/>',
    back: '<path d="m15 18-6-6 6-6"/>',
    repeat: '<path d="m17 2 4 4-4 4"/><path d="M3 11v-1a4 4 0 0 1 4-4h14"/><path d="m7 22-4-4 4-4"/><path d="M21 13v1a4 4 0 0 1-4 4H3"/>',
    route: '<path d="M3 11 22 2l-9 19-2-8z"/>',
    insta: '<rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><path d="M17.5 6.5h.01"/>',
    coffee: '<path d="M10 2v2M14 2v2M6 2v2"/><path d="M16 8a1 1 0 0 1 1 1v8a4 4 0 0 1-4 4H7a4 4 0 0 1-4-4V9a1 1 0 0 1 1-1h14a4 4 0 1 1 0 8h-1"/>',
    gear: '<path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"/><circle cx="12" cy="12" r="3"/>',
  };
  const icon = (name, cls = '') =>
    `<svg class="ic ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${I[name] || ''}</svg>`;

  // ── Telegram: тактильный отклик, диалоги, тема ────────────────────────

  const haptic = {
    tap: () => has('6.1') && tg.HapticFeedback.impactOccurred('light'),
    select: () => has('6.1') && tg.HapticFeedback.selectionChanged(),
    ok: () => has('6.1') && tg.HapticFeedback.notificationOccurred('success'),
    warn: () => has('6.1') && tg.HapticFeedback.notificationOccurred('warning'),
    err: () => has('6.1') && tg.HapticFeedback.notificationOccurred('error'),
  };

  function confirmDialog(text) {
    return new Promise((resolve) => {
      if (has('6.2')) tg.showConfirm(text, (ok) => resolve(!!ok));
      else resolve(window.confirm(text));
    });
  }

  let toastTimer = null;
  function toast(text, kind = '') {
    const el = $('#toast');
    el.textContent = text;
    el.className = `toast show ${kind}`;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.className = `toast ${kind}`; }, 2300);
  }

  function applyTheme() {
    const scheme = (tg && tg.colorScheme) || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
    const root = document.documentElement;
    root.dataset.scheme = scheme;
    // слабый Android (Telegram пишет это в User-Agent) или «Понижение прозрачности» — без размытия
    if (/Telegram-Android[^)]*;\s*LOW\)/.test(navigator.userAgent) || matchMedia('(prefers-reduced-transparency: reduce)').matches) root.dataset.glass = 'off';
    if (!tg) return;
    try {
      if (has('6.1')) { tg.setHeaderColor('secondary_bg_color'); tg.setBackgroundColor('secondary_bg_color'); }
      if (has('7.10')) tg.setBottomBarColor('secondary_bg_color');
    } catch (e) { /* старые клиенты Telegram */ }
  }

  function openLink(url) {
    if (has('6.1')) tg.openLink(url); else window.open(url, '_blank');
  }

  async function copyText(text) {
    try {
      await navigator.clipboard.writeText(text);
    } catch (e) {
      const ta = document.createElement('textarea');
      ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select();
      try { document.execCommand('copy'); } catch (e2) { /* нечего делать */ }
      ta.remove();
    }
  }

  // ── API ───────────────────────────────────────────────────────────────

  class ApiError extends Error {
    constructor(message, status, code) { super(message); this.status = status; this.code = code; }
  }

  async function api(path, { method = 'GET', body } = {}) {
    let res;
    try {
      res = await fetch('/api' + path, {
        method,
        headers: { 'Content-Type': 'application/json', 'X-Telegram-Init-Data': (tg && tg.initData) || '' },
        body: body ? JSON.stringify(body) : undefined,
      });
    } catch (e) {
      throw new ApiError(t('Нет связи с сервером. Проверьте интернет.'), 0);
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new ApiError(data.error || t('Что-то пошло не так'), res.status, data.code);
    return data;
  }

  // ── состояние ─────────────────────────────────────────────────────────

  const S = {
    boot: null, bootAt: 0,
    mode: null,            // client | master | null — ещё не выбрана
    tab: 'home',
    my: null,              // записи клиента: { upcoming, history }
    day: null,
    days: [], daysStale: true,
    pending: null,
    clients: null, query: '',
    schedule: null,
    bookings: new Map(),   // id -> запись, чтобы открывать карточку откуда угодно
  };

  const nowMin = () => S.boot.now_min + Math.floor((Date.now() - S.bootAt) / 60000);
  const remember = (list) => { for (const b of list || []) S.bookings.set(b.id, b); };

  const STATUS = () => ({
    pending: [t('Ждёт ответа'), 'amber'],
    confirmed: [t('Подтверждена'), 'green'],
    declined: [t('Отклонена'), 'red'],
    cancelled: [t('Отменена'), 'red'],
  });
  // визит прошёл; для заявки без ответа важно начало: после него подтверждать уже нечего
  const isOver = (b) => b.day < S.boot.today || (b.day === S.boot.today && (b.status === 'pending' ? b.start : b.end) <= nowMin());
  const overLabel = (b, noAnswer) => !isOver(b) ? '' : b.status === 'pending' ? noAnswer : b.status === 'confirmed' ? t('Визит прошёл') : '';
  function statusChip(b) {
    const over = overLabel(b, t('Без ответа'));
    if (over) return `<span class="chip">${over}</span>`;
    if (b.status === 'confirmed' && b.answer === 'coming') return `<span class="chip green">${icon('check', 'ic-xs')}${t('Придёт')}</span>`;
    if (b.status === 'cancelled' && b.cancelled_by === 'client') return `<span class="chip red">${t('Отменил клиент')}</span>`;
    const [label, color] = STATUS()[b.status] || [b.status, ''];
    return `<span class="chip ${color}">${label}</span>`;
  }

  // ── загрузка данных ───────────────────────────────────────────────────

  async function loadBoot() {
    S.boot = await api('/bootstrap');
    S.bootAt = Date.now();
    setLang(S.boot.lang || LANG);
    if (!S.day) S.day = S.boot.today;
  }
  async function loadDays() {
    const data = await api(`/days?from=${S.boot.today}&count=${S.boot.booking_days}`);
    S.days = data.days;
    S.boot.stats = data.stats;
    S.daysStale = false;
    for (const d of S.days) remember(d.bookings);
  }
  async function loadPending() {
    const data = await api('/pending');
    S.pending = data.bookings;
    S.boot.stats.pending = S.pending.length;
    remember(S.pending);
  }
  async function loadClients() {
    const data = await api('/clients');
    S.clients = data.clients;
    for (const c of S.clients) remember(c.history);
  }
  // график поменялся — обновляем и строки графика во вкладке «Салон»
  function setSchedule(sc) {
    S.schedule = sc;
    if (sc.lines && S.boot.salon) S.boot.salon.schedule = sc.lines;
    if (sc.rows && S.boot.salon) S.boot.salon.schedule_rows = sc.rows;
  }

  async function loadSchedule() {
    setSchedule(await api('/schedule'));
  }
  async function loadMy() {
    S.my = await api('/client/bookings');
  }

  const LOADERS = {
    home: loadDays, requests: loadPending, clients: loadClients, schedule: loadSchedule,
    book: loadClientSlots, my: loadMy, salon: async () => {},
  };

  async function refreshTab(tab = S.tab, { quiet = true } = {}) {
    if (!S.mode || !LOADERS[tab]) return;
    try {
      await LOADERS[tab]();
      if (tab === S.tab) render();
      renderTabbar();
    } catch (e) {
      handleError(e, quiet);
    }
  }

  function handleError(e, quiet = false) {
    if (e && (e.status === 401 || e.code === 'forbidden')) return fatal(e.message, e.status === 403 ? 'lock' : 'info');
    haptic.err();
    if (!quiet || !(e instanceof ApiError) || e.status !== 0) toast(e.message || t('Ошибка'), 'error');
  }

  // ── каркас ────────────────────────────────────────────────────────────

  const MODES = {
    master: {
      first: 'home',
      tabs: [['home', 'calendar', () => t('Записи')], ['requests', 'inbox', () => t('Заявки')], ['clients', 'users', () => t('Клиенты')], ['schedule', 'clock', () => t('График')]],
    },
    client: {
      first: 'book',
      tabs: [['book', 'calendar', () => t('Запись')], ['my', 'check', () => t('Мои записи')], ['salon', 'pin', () => t('Салон')]],
    },
  };

  function renderTabbar() {
    const bar = $('#tabbar');
    if (!S.boot || !S.mode) { bar.hidden = true; return; }
    bar.hidden = false;
    const tabs = MODES[S.mode].tabs;
    const badges = {
      requests: S.mode === 'master' && S.boot.stats ? [S.boot.stats.pending, ''] : [0],
      my: S.mode === 'client' && S.my ? [S.my.upcoming.length, 'soft'] : [0],
    };
    // кнопки создаём один раз на режим и язык: тогда «линза» плавно перетекает между вкладками
    const key = `${S.mode}-${LANG}`;
    if (bar.dataset.key !== key) {
      bar.dataset.key = key;
      bar.style.setProperty('--n', tabs.length);
      bar.innerHTML = '<i class="lens"></i>' + tabs.map(([id, ic, tabLabel]) =>
        `<button class="tab" data-act="tab" data-tab="${id}" aria-label="${tabLabel()}">${icon(ic)}<b class="badge" hidden></b><span>${tabLabel()}</span></button>`).join('');
    }
    bar.style.setProperty('--i', tabs.findIndex(([id]) => id === S.tab));
    for (const el of bar.querySelectorAll('.tab')) {
      const [n, cls] = badges[el.dataset.tab] || [0];
      const badge = $('.badge', el);
      el.classList.toggle('active', el.dataset.tab === S.tab);
      badge.hidden = !n;
      badge.textContent = n || '';
      badge.className = `badge ${cls || ''}`;
    }
  }

  // линзу можно вести пальцем вдоль панели — вкладка откроется там, где палец отпустили
  function enableTabDrag() {
    const bar = $('#tabbar');
    let from = null, at = 0;
    const count = () => MODES[S.mode].tabs.length;
    const mark = (i) => bar.querySelectorAll('.tab').forEach((el, k) => el.classList.toggle('active', k === i));
    const stop = (open) => {
      if (from == null) return;
      const dragged = bar.classList.contains('drag');
      from = null;
      bar.classList.remove('drag');
      if (!dragged) return;
      const next = MODES[S.mode].tabs[Math.round(at)][0];
      if (open && next !== S.tab) switchTab(next); else renderTabbar();
    };
    bar.addEventListener('pointerdown', (e) => { from = e.clientX; });
    bar.addEventListener('pointermove', (e) => {
      if (from == null || (!bar.classList.contains('drag') && Math.abs(e.clientX - from) < 10)) return;
      if (!bar.classList.contains('drag')) { bar.classList.add('drag'); bar.setPointerCapture(e.pointerId); }
      const box = bar.getBoundingClientRect();
      const was = Math.round(at);
      at = Math.min(count() - 1, Math.max(0, (e.clientX - box.left) / (box.width / count()) - 0.5));
      bar.style.setProperty('--i', at);
      if (Math.round(at) !== was) haptic.select();
      mark(Math.round(at));
    });
    bar.addEventListener('pointerup', () => stop(true));
    bar.addEventListener('pointercancel', () => stop(false));
  }

  const VIEWS = {
    home: viewHome, requests: viewRequests, clients: viewClients, schedule: viewSchedule,
    book: viewBook, my: viewMy, salon: viewSalon,
  };

  function render({ keepScroll = true } = {}) {
    const y = window.scrollY;
    const view = $('#view');
    const enter = enterFrom(!!$('.sk', view));
    if (enter) view.dataset.enter = enter; else delete view.dataset.enter;
    view.innerHTML = S.mode ? VIEWS[S.tab]() : viewPicker();
    if (keepScroll) window.scrollTo(0, y);
    afterRender();
    syncBackButton();
  }

  // откуда приезжает экран: справа или слева — по порядку вкладок; '' — то же место, просто новые данные
  let shown = null;
  function enterFrom(wasLoading) {
    const step = S.tab === 'book' && C.step === 'time' ? 0.5 : 0;
    const now = { mode: S.mode, at: S.mode ? MODES[S.mode].tabs.findIndex(([id]) => id === S.tab) + step : 0 };
    const was = shown;
    shown = now;
    if (!was || was.mode !== now.mode) return 'fade';
    if (was.at !== now.at) return now.at > was.at ? 'right' : 'left';
    return wasLoading ? 'fade' : '';
  }

  function afterRender() {
    const strip = $('#strip');
    const sel = strip && $('.dchip.sel', strip);
    if (sel && !strip.dataset.scrolled) {
      strip.scrollLeft = sel.offsetLeft - (strip.clientWidth - sel.clientWidth) / 2;
      strip.dataset.scrolled = '1';
    }
  }

  function switchTab(tab) {
    if (tab === S.tab) { window.scrollTo({ top: 0, behavior: 'smooth' }); return; }
    S.tab = tab;
    haptic.select();
    renderTabbar();
    render({ keepScroll: false });
    window.scrollTo(0, 0);
    refreshTab(tab);
  }

  function fatal(message, ic = 'info') {
    $('#tabbar').hidden = true;
    $('#view').innerHTML = `
      <div class="fatal"><div class="empty">
        <div class="empty-ic ${ic === 'lock' ? 'gray' : ''}">${icon(ic)}</div>
        <h3>${esc(message)}</h3>
        <p>${t('Приложение открывается из бота: кнопка «Приложение» рядом с полем ввода.')}</p>
      </div></div>`;
  }

  // ── роль: клиент или мастер ───────────────────────────────────────────

  function viewPicker() {
    const b = S.boot;
    const item = (text) => `<li>${icon('check', 'ic-xs')}<span>${text}</span></li>`;
    return `<section class="page picker">
      ${langSwitch()}
      <div class="picker-head">
        <div class="picker-logo">${icon('spark')}</div>
        <div class="hero-kicker">${esc(b.salon.name)}</div>
        <h1 class="hero-title">${t('Здравствуйте, {name}!', { name: esc(b.user.first_name) })}</h1>
        <p class="hero-sub">${b.demo ? t('Это демо онлайн-записи. Попробуйте его с двух сторон — кто вы?') : t('Выберите, в каком режиме открыть приложение.')}</p>
      </div>
      <button class="role-card press" data-act="pick-role" data-role="client">
        <span class="role-ic">${icon('user')}</span>
        <span class="role-main">
          <span class="role-title">${t('Я клиент')}</span>
          <ul class="role-list">${item(t('Услуги, день и время — за минуту'))}${item(t('Мои записи и отмена'))}${item(t('Цены, адрес и график'))}</ul>
        </span>
        <span class="chev">${icon('chevron')}</span>
      </button>
      <button class="role-card master press" data-act="pick-role" data-role="master">
        <span class="role-ic">${icon('briefcase')}</span>
        <span class="role-main">
          <span class="role-title">${t('Я мастер')}</span>
          <ul class="role-list">${item(t('Заявки: подтвердить или отклонить'))}${item(t('Расписание и свободные окна'))}${item(t('Клиенты и рабочий график'))}</ul>
        </span>
        <span class="chev">${icon('chevron')}</span>
      </button>
      <p class="picker-foot">${t('Роль можно сменить в любой момент — кнопкой вверху экрана или командой /role в боте.')}</p>
    </section>`;
  }

  // язык прямо на экране выбора роли: три кнопки, подписи — на своих языках
  function langSwitch() {
    const langs = S.boot.langs || [];
    if (langs.length < 2) return '';
    return `<div class="lang-seg" role="group" aria-label="${t('Язык')}">${langs.map((l) =>
      `<button class="press ${l.code === LANG ? 'on' : ''}" data-act="set-lang" data-lang="${esc(l.code)}" lang="${esc(l.code)}" aria-pressed="${l.code === LANG}">${esc(l.name)}</button>`).join('')}</div>`;
  }

  // шапка экрана: подпись слева, переключатель роли (и другие кнопки) справа, заголовок — во всю ширину
  function heroTop(kicker, extra = '') {
    return `<div class="hero-top"><div class="hero-kicker">${kicker}</div><div class="hero-actions">${roleSwitch()}${extra}<button class="icon-btn sm press" data-act="settings" aria-label="${t('Настройки')}">${icon('gear', 'ic-sm')}</button></div></div>`;
  }

  function roleSwitch() {
    if (!S.boot.can_master) return '';
    const to = S.mode === 'master' ? 'client' : 'master';
    return `<button class="role-pill press" data-act="switch-role" data-role="${to}">
      ${icon(to === 'master' ? 'briefcase' : 'user', 'ic-sm')}${to === 'master' ? t('Я мастер') : t('Я клиент')}</button>`;
  }

  async function setMode(mode, { sync = true } = {}) {
    if (sync) {
      try { await api('/role', { method: 'PUT', body: { role: mode } }); } catch (e) { return handleError(e); }
    }
    S.boot.role = mode;
    S.mode = mode;
    S.tab = MODES[mode].first;
    document.documentElement.dataset.mode = mode;
    while (stack.length) closeSheet();
    renderTabbar();
    render({ keepScroll: false });
    window.scrollTo(0, 0);
    if (mode === 'master') {
      if (!S.boot.stats) await loadBoot().catch(() => {});
      await refreshTab('home');
      loadPending().then(renderTabbar).catch(() => {});
    } else {
      await refreshTab(S.tab);
      loadMy().then(renderTabbar).catch(() => {});
    }
  }

  function demoNote() {
    if (!S.boot.demo) return '';
    const text = S.boot.is_admin
      ? t('Вы мастер: здесь все записи, а изменения графика видят все клиенты.')
      : t('Демо: вы видите свои тестовые записи и примеры. График — ваша личная копия, другие её не видят.');
    return `<div class="note">${icon('spark', 'ic-sm')}<div>${text}</div></div>`;
  }

  // ── экран «Записи» ────────────────────────────────────────────────────

  function greeting() {
    const h = Math.floor(nowMin() / 60);
    return h < 5 ? t('Доброй ночи') : h < 12 ? t('Доброе утро') : h < 18 ? t('Добрый день') : t('Добрый вечер');
  }

  function viewHome() {
    const st = S.boot.stats;
    const loading = !S.days.length;
    return `
      <section class="page">
        <header class="hero stack">
          ${heroTop(esc(S.boot.salon.name), `<button class="icon-btn sm press" data-act="refresh" aria-label="${t('Обновить')}">${icon('refresh', 'ic-sm')}</button>`)}
          <h1 class="hero-title">${greeting()}, ${esc(S.boot.user.first_name)}</h1>
        </header>
        ${demoNote() ? `<div style="margin-bottom:12px">${demoNote()}</div>` : ''}
        <div class="stats">
          <button class="stat stat-accent press" data-act="pick-day" data-day="${S.boot.today}">
            <span class="stat-label">${t('Сегодня')}</span>
            <span class="stat-value num">${st.today}</span>
            <span class="stat-sub">${plural(st.today, t('запись|записи|записей'), false)}</span>
          </button>
          <div class="stat">
            <span class="stat-label">${t('7 дней')}</span>
            <span class="stat-value small num">${money(st.week_revenue)}</span>
            <span class="stat-sub">${plural(st.week, t('запись|записи|записей'))}</span>
          </div>
          <button class="stat press ${st.pending ? 'stat-warn' : ''}" data-act="tab" data-tab="requests">
            <span class="stat-label">${t('Заявки')}</span>
            <span class="stat-value num">${st.pending}</span>
            <span class="stat-sub">${st.pending ? t('ждут ответа') : t('всё разобрано')}</span>
          </button>
        </div>
        <div class="strip" id="strip">${loading ? skeletonStrip() : S.days.map(dayChip).join('')}</div>
        <div id="day">${loading ? skeletonDay() : viewDay()}</div>
      </section>
      <button class="fab" data-act="new-booking">${icon('plus')}<span>${t('Запись##новая')}</span></button>`;
  }

  const skeletonStrip = () => Array.from({ length: 7 }, () => '<div class="dchip sk" style="box-shadow:none"></div>').join('');
  const skeletonDay = () => `<div class="dayhead"><div class="sk" style="width:180px;height:24px"></div></div>
    <div class="timeline">${[78, 56, 78].map((h) => `<div class="sk" style="height:${h}px;margin-left:54px"></div>`).join('')}</div>`;

  function dayChip(d) {
    const n = d.bookings.length;
    const dots = Array.from({ length: Math.min(n, 3) }, () => '<i></i>').join('') + (d.blocked.length && !n ? '<i class="warn"></i>' : '');
    const cls = [d.day === S.day ? 'sel' : '', d.day_off ? 'off' : '', d.weekend && !d.day_off ? 'weekend' : ''].join(' ');
    return `<button class="dchip ${cls}" data-act="pick-day" data-day="${d.day}">
      <span class="dchip-wd">${d.day === S.boot.today ? t('сег') : WD()[weekday(d.day)]}</span>
      <span class="dchip-num num">${dayNum(d.day)}</span>
      <span class="dchip-dots">${dots}</span>
    </button>`;
  }

  function mergeRanges(list) {
    const out = [];
    for (const [s, e] of [...list].sort((a, b) => a[0] - b[0])) {
      const last = out[out.length - 1];
      if (last && s <= last[1]) last[1] = Math.max(last[1], e); else out.push([s, e]);
    }
    return out;
  }

  function viewDay() {
    const d = S.days.find((x) => x.day === S.day) || S.days[0];
    if (!d) return '';
    const n = d.bookings.length;
    let sub;
    if (d.hours) sub = `${hm(d.hours[0])}–${hm(d.hours[1])} · ${plural(n, t('запись|записи|записей'))}${n ? ' · ' + money(d.revenue) : ''}`;
    else sub = d.day_off ? t('День закрыт для записи') : t('Выходной по графику');
    const head = `<div class="dayhead">
        <div><h2>${dayLong(d.day)}</h2><p>${sub}</p></div>
        <button class="pill-btn press" data-act="edit-day" data-day="${d.day}">${icon('sliders', 'ic-sm')}${t('Часы')}</button>
      </div>`;

    const items = [];
    for (const b of d.bookings) items.push({ s: b.start, kind: 'bk', b });
    for (const [s, e] of d.free) items.push({ s, e, kind: 'free' });
    for (const [s, e] of mergeRanges(d.blocked)) items.push({ s, e, kind: 'closed' });
    for (const [s, e] of d.breaks || []) items.push({ s, e, kind: 'break' });
    for (const [s, e] of mergeRanges(d.busy_other)) items.push({ s, e, kind: 'busy' });
    items.sort((a, b) => a.s - b.s || (a.kind === 'bk' ? -1 : 1));

    if (!items.length) {
      if (!d.hours) {
        return head + (d.day_off
          ? emptyState('lock', t('День закрыт'), t('Клиенты не видят этот день при записи.'), `<button class="btn soft press" data-act="day-open" data-day="${d.day}">${t('Открыть для записи')}</button>`, 'gray')
          : emptyState('moon', t('Выходной'), t('{day} — выходной по графику. Можно сделать рабочим днём.', { day: WD_FULL()[weekday(d.day)] }), `<button class="btn soft press" data-act="edit-day" data-day="${d.day}">${t('Настроить день')}</button>`, 'gray'));
      }
      return head + emptyState('check', t('Рабочий день закончился'), t('Свободного времени на сегодня больше нет.'), '', 'green');
    }

    const isToday = d.day === S.boot.today;
    const now = nowMin();
    let nowShown = !isToday || !d.hours || now < d.hours[0] - 30 || now > d.hours[1];
    const rows = [];
    for (const it of items) {
      if (!nowShown && it.s >= now) {
        rows.push(`<div class="now-line"><span>${hm(now)}</span><i></i></div>`);
        nowShown = true;
      }
      rows.push(`<div class="tl-row"><div class="tl-time">${hm(it.s)}</div><div>${timelineItem(it, d)}</div></div>`);
    }
    if (!nowShown) rows.push(`<div class="now-line"><span>${hm(now)}</span><i></i></div>`);
    return head + `<div class="timeline">${rows.join('')}</div>`;
  }

  function timelineItem(it, d) {
    if (it.kind === 'bk') return bookingCard(it.b);
    if (it.kind === 'free') {
      return `<button class="free press" data-act="new-booking" data-day="${d.day}" data-start="${it.s}">
        <span class="free-plus">${icon('plus', 'ic-sm')}</span>
        <span>${t('Свободно до {time}', { time: hm(it.e) })}</span>
        <span class="free-dur">${dur(it.e - it.s)}</span>
      </button>`;
    }
    if (it.kind === 'closed') {
      return `<button class="closed press" data-act="edit-day" data-day="${d.day}">${icon('lock', 'ic-sm')}${t('Закрыто {range}', { range: range(it.s, it.e) })}</button>`;
    }
    if (it.kind === 'break') {
      return `<button class="closed brk press" data-act="goto-tab" data-tab="schedule">${icon('coffee', 'ic-sm')}${t('Перерыв {range}', { range: range(it.s, it.e) })}</button>`;
    }
    const who = S.boot.demo && !S.boot.is_admin ? t('запись другого тестера') : t('занято');
    return `<div class="busy">${icon('user', 'ic-sm')}${hm(it.s)}–${hm(it.e)} · ${who}</div>`;
  }

  function bookingCard(b) {
    const tags = [statusChip(b)];
    if (b.sample) tags.push(`<span class="chip">${t('пример')}</span>`);
    if (b.manual) tags.push(`<span class="chip accent">${t('добавлена вами')}</span>`);
    return `<button class="bk press ${b.status} ${b.sample ? 'sample' : ''}" data-act="open-booking" data-id="${b.id}">
      <div class="bk-top"><span class="bk-name">${esc(b.name)}</span><span class="bk-price">${money(b.price)}</span></div>
      <div class="bk-title">${esc(b.title)}</div>
      <div class="bk-meta"><span class="bk-time">${hm(b.start)}–${hm(b.end)}</span>${tags.join('')}</div>
    </button>`;
  }

  function emptyState(ic, title, text, action = '', tone = '') {
    return `<div class="empty"><div class="empty-ic ${tone}">${icon(ic)}</div><h3>${title}</h3><p>${text}</p>${action}</div>`;
  }

  // ── экран «Заявки» ────────────────────────────────────────────────────

  function viewRequests() {
    const list = S.pending;
    const head = `<header class="hero stack">${heroTop(t('Кабинет мастера'))}
        <h1 class="hero-title">${t('Заявки')}</h1>
        <p class="hero-sub">${list && list.length ? t('Подтвердите или отклоните — клиент сразу получит уведомление в Telegram.') : t('Новые записи от клиентов появятся здесь.')}</p>
      </header>`;
    if (list == null) return `<section class="page">${head}${[1, 2].map(() => '<div class="sk" style="height:150px;margin-bottom:10px"></div>').join('')}</section>`;
    if (!list.length) {
      return `<section class="page">${head}${emptyState('party', t('Все заявки разобраны'), t('Когда клиент запишется, заявка придёт сюда и сообщением в бот.'), '', 'green')}</section>`;
    }
    return `<section class="page">${head}${list.map(requestCard).join('')}</section>`;
  }

  function requestCard(b) {
    const when = relDay(b.day) || `${WD()[weekday(b.day)]}, ${dm(b.day)}`;
    const actions = b.can_manage
      ? `<div class="btn-row">
          <button class="btn sm danger" data-act="decline" data-id="${b.id}">${icon('x', 'ic-sm')}${t('Отклонить')}</button>
          <button class="btn sm success" data-act="confirm" data-id="${b.id}">${icon('check', 'ic-sm')}${t('Подтвердить')}</button>
        </div>`
      : `<div class="note">${icon('info', 'ic-sm')}<div>${t('Это пример заявки для демо — им управлять нельзя.')}</div></div>`;
    return `<article class="card req" id="req-${b.id}">
      <div class="req-head press" data-act="open-booking" data-id="${b.id}">
        <div class="req-when"><b>${hm(b.start)}</b><span>${when}</span></div>
        <div class="req-main">
          <div class="req-name">${esc(b.name)}</div>
          <div class="req-title">${esc(b.title)}</div>
          <div class="req-meta"><b>${money(b.price)}</b><span>${dur(b.duration)}</span>${b.phone ? `<span>${esc(b.phone)}</span>` : ''}</div>
        </div>
      </div>
      ${actions}
    </article>`;
  }

  // ── экран «Клиенты» ───────────────────────────────────────────────────

  function viewClients() {
    const list = S.clients;
    const head = `<header class="hero stack">${heroTop(t('Кабинет мастера'))}
        <h1 class="hero-title">${t('Клиенты')}</h1>
        <p class="hero-sub">${list ? (list.length ? t('{clients} · контакты и история визитов', { clients: plural(list.length, t('клиент|клиента|клиентов')) }) : t('Пока никого')) : t('Загружаю…')}</p>
      </header>`;
    if (list == null) return `<section class="page">${head}<div class="sk" style="height:300px"></div></section>`;
    if (!list.length) {
      return `<section class="page">${head}${emptyState('users', t('Клиентов пока нет'), t('Каждый, кто запишется через бота или кого вы добавите вручную, появится здесь.'))}</section>`;
    }
    return `<section class="page">${head}
      <div class="search"><label>${icon('search', 'ic-sm')}<input id="q" type="search" placeholder="${t('Имя или телефон')}" value="${esc(S.query)}" autocomplete="off" enterkeyhint="search"></label></div>
      <div id="client-list">${clientRows()}</div>
    </section>`;
  }

  function clientRows() {
    const q = S.query.trim().toLowerCase();
    const qd = q.replace(/\D/g, '');
    const list = S.clients.filter((c) => !q || c.name.toLowerCase().includes(q) || (qd && c.phone.replace(/\D/g, '').includes(qd)));
    if (!list.length) return emptyState('search', t('Никого не нашёл'), t('Попробуйте часть имени или последние цифры телефона.'), '', 'gray');
    return `<div class="group">${list.map((c) => {
      const next = c.next ? `<span class="chip accent">${whenShort(c.next.day, c.next.start)}</span>` : `<span class="chev">${icon('chevron', 'ic-sm')}</span>`;
      const sub = [c.sample ? '' : c.phone, c.visits ? plural(c.visits, t('визит|визита|визитов')) : t('нет визитов')].filter(Boolean).join(' · ');
      return `<button class="row press" data-act="open-client" data-key="${esc(c.key)}">
        ${avatar(c.name)}
        <div class="row-main"><div class="row-title">${esc(c.name)}${c.sample ? ` <span class="chip">${t('пример')}</span>` : ''}</div><div class="row-sub">${esc(sub)}</div></div>
        ${next}
      </button>`;
    }).join('')}</div>`;
  }

  // ── экран «График» ────────────────────────────────────────────────────

  function timeOptions(from, to, selected) {
    const out = [];
    for (let m = from; m <= to; m += 30) out.push(`<option value="${m}" ${m === selected ? 'selected' : ''}>${hm(m)}</option>`);
    return out.join('');
  }

  function viewSchedule() {
    const sc = S.schedule;
    const head = `<header class="hero stack">${heroTop(t('Кабинет мастера'))}
        <h1 class="hero-title">${t('График')}</h1>
        <p class="hero-sub">${t('Клиенты видят только рабочее и незакрытое время. Изменения действуют сразу.')}</p>
      </header>`;
    if (!sc) return `<section class="page">${head}<div class="sk" style="height:380px"></div></section>`;

    const sandbox = sc.sandbox ? `<div class="note" style="margin-bottom:4px">${icon('spark', 'ic-sm')}<div>
        ${t('Демо: это ваша копия графика — изменения видите только вы. Запишитесь в боте как клиент и проверьте, что закрытое время пропало.')}
        <div class="note-action"><button class="btn sm soft press" style="width:auto" data-act="sched-reset">${icon('refresh', 'ic-sm')}${t('Вернуть исходный график')}</button></div>
      </div></div>` : '';

    const weekly = sc.weekly.map((h, wd) => {
      const controls = h
        ? `<div class="wk-times">
            <span class="sel-wrap"><select data-change="wk-open" data-wd="${wd}" aria-label="${t('Начало')}">${timeOptions(300, h[1] - 60, h[0])}</select></span>
            <span class="dash">–</span>
            <span class="sel-wrap"><select data-change="wk-close" data-wd="${wd}" aria-label="${t('Конец')}">${timeOptions(h[0] + 60, 1440, h[1])}</select></span>
          </div>`
        : `<span class="wk-off">${t('Выходной')}</span>`;
      const breaks = h ? (sc.breaks[wd] || []).map(([s, e]) => `<button class="brk-chip press" data-act="brk-remove" data-wd="${wd}" data-s="${s}" data-e="${e}" aria-label="${t('Убрать перерыв {range}', { range: range(s, e) })}">
          ${icon('coffee', 'ic-xs')}<span class="num">${hm(s)}–${hm(e)}</span>${icon('x', 'ic-xs x')}</button>`).join('') : '';
      const add = h && breakStarts(wd).length && (sc.breaks[wd] || []).length < 6
        ? `<button class="brk-add press" data-act="brk-new" data-wd="${wd}">${icon('plus', 'ic-xs')}${t('Перерыв')}</button>` : '';
      return `<div class="wk-item"><div class="wk-row">
        <div class="wk-name ${h ? '' : 'off'}">${WD_FULL()[wd]}</div>
        ${controls}
        <label class="switch" aria-label="${t('Рабочий день')}"><input type="checkbox" data-change="wk-toggle" data-wd="${wd}" ${h ? 'checked' : ''}><span></span></label>
      </div>${h ? `<div class="wk-breaks">${breaks}${add}</div>` : ''}</div>`;
    }).join('');

    return `<section class="page">${head}${sandbox}
      <div class="sec-title">${t('Рабочие часы и перерывы')}</div>
      <div class="group">${weekly}</div>
      <p class="sec-note">${icon('coffee', 'ic-xs')}${t('В перерыв клиенты не могут записаться. Он повторяется каждую неделю; нажмите на перерыв, чтобы убрать его.')}</p>
      <div class="sec-title">${t('Закрыть дни и часы')} <span class="hint">${t('нажмите на дату')}</span></div>
      <div class="card cal">${calendar(sc.days)}</div>
      <div class="legend">
        <span><i style="background:var(--red-soft);box-shadow:inset 0 0 0 1.5px var(--red)"></i>${t('закрыт')}</span>
        <span><i style="background:var(--amber);border-radius:50%"></i>${t('закрыты часы')}</span>
        <span><i style="background:var(--accent);border-radius:50%"></i>${t('есть записи')}</span>
        <span><i style="border:1px dashed var(--hint)"></i>${t('выходной')}</span>
      </div>
    </section>`;
  }

  function calendar(days) {
    const cells = WD().map((w) => `<div class="cal-wd">${w}</div>`);
    const lead = weekday(days[0].day);
    for (let i = 0; i < lead; i++) cells.push('<div class="cal-cell blank"></div>');
    let prevMonth = null;
    for (const d of days) {
      const dt = toDate(d.day);
      const kind = d.day_off ? 'off' : d.weekend ? 'weekend' : '';
      const marks = (d.bookings ? '<i></i>' : '') + (d.blocked.length && !d.day_off && !d.weekend ? '<i class="warn"></i>' : '');
      const month = prevMonth !== null && dt.getUTCMonth() !== prevMonth ? `<span class="cal-month">${MONTHS_SHORT()[dt.getUTCMonth()]}</span>` : '';
      prevMonth = dt.getUTCMonth();
      cells.push(`<button class="cal-cell ${kind} ${d.day === S.boot.today ? 'today' : ''}" data-act="edit-day" data-day="${d.day}">
        ${month}<span>${dt.getUTCDate()}</span><span class="cal-marks">${marks}</span></button>`);
    }
    return `<div class="cal-grid">${cells.join('')}</div>`;
  }

  // ── нижние листы ──────────────────────────────────────────────────────

  const stack = [];

  function openSheet({ title, body, foot = '', onClose }) {
    const backdrop = document.createElement('div');
    backdrop.className = 'sheet-backdrop';
    const el = document.createElement('div');
    el.className = 'sheet';
    el.setAttribute('role', 'dialog');
    el.innerHTML = `
      <div class="sheet-grab"><i></i></div>
      <div class="sheet-head"><h2 class="sheet-title">${title}</h2><button class="sheet-close" data-act="close-sheet" aria-label="${t('Закрыть')}">${icon('x')}</button></div>
      <div class="sheet-body">${body}</div>
      <div class="sheet-foot">${foot}</div>`;
    $('#sheets').append(backdrop, el);
    const sheet = {
      el, backdrop, onClose,
      set(part, html) { $(`.sheet-${part}`, el).innerHTML = html; },
      close: () => closeSheet(sheet),
    };
    if (stack.length) stack[stack.length - 1].el.classList.add('behind');
    stack.push(sheet);
    backdrop.addEventListener('click', () => closeSheet(sheet));
    enableDrag(sheet);
    document.body.classList.add('sheet-open');
    requestAnimationFrame(() => { backdrop.classList.add('open'); el.classList.add('open'); });
    syncBackButton();
    return sheet;
  }

  function closeSheet(sheet = stack[stack.length - 1]) {
    const i = stack.indexOf(sheet);
    if (i < 0) return;
    stack.splice(i, 1);
    sheet.el.classList.remove('open');
    sheet.backdrop.classList.remove('open');
    setTimeout(() => { sheet.el.remove(); sheet.backdrop.remove(); }, 420);
    if (stack.length) stack[stack.length - 1].el.classList.remove('behind');
    if (!stack.length) document.body.classList.remove('sheet-open');
    syncBackButton();
    if (sheet.onClose) sheet.onClose();
  }

  function syncBackButton() {
    if (!has('6.1')) return;
    if (stack.length || clCanGoBack()) tg.BackButton.show(); else tg.BackButton.hide();
  }

  function onBack() {
    if (stack.length) closeSheet();
    else if (clCanGoBack()) clBack();
  }

  function enableDrag(sheet) {
    let startY = null, dy = 0;
    const handles = [$('.sheet-grab', sheet.el), $('.sheet-head', sheet.el)];
    const onMove = (e) => {
      if (startY == null) return;
      dy = Math.max(0, e.touches[0].clientY - startY);
      sheet.el.style.transform = `translateY(${dy}px)`;
    };
    const onEnd = () => {
      if (startY == null) return;
      sheet.el.classList.remove('dragging');
      sheet.el.style.transform = '';
      if (dy > 90) closeSheet(sheet);
      startY = null; dy = 0;
    };
    for (const h of handles) {
      h.addEventListener('touchstart', (e) => { startY = e.touches[0].clientY; dy = 0; sheet.el.classList.add('dragging'); }, { passive: true });
      h.addEventListener('touchmove', onMove, { passive: true });
      h.addEventListener('touchend', onEnd);
      h.addEventListener('touchcancel', onEnd);
    }
  }

  // ── карточка записи ───────────────────────────────────────────────────

  function contactButtons(c) {
    const tgLink = c.username ? `https://t.me/${c.username}` : '';
    return `<div class="contacts">
      <a class="cbtn press ${c.phone ? '' : 'disabled'}" href="${c.phone ? phoneHref(c.phone) : '#'}">${icon('phone')}${t('Позвонить')}</a>
      <button class="cbtn press ${tgLink ? '' : 'disabled'}" data-act="open-tg" data-url="${esc(tgLink)}">${icon('send')}${t('Написать')}</button>
      <button class="cbtn press ${c.phone ? '' : 'disabled'}" data-act="copy" data-text="${esc(c.phone)}">${icon('copy')}${t('Номер')}</button>
    </div>`;
  }

  function openBooking(id) {
    const b = S.bookings.get(id);
    if (!b) return;
    haptic.tap();
    const future = b.day > S.boot.today || (b.day === S.boot.today && b.end > nowMin());
    const notes = [];
    if (b.sample) notes.push(t('Это пример записи для демо — управлять им нельзя.'));
    const missed = b.status === 'pending' && isOver(b);
    if (missed) notes.push(t('На заявку не ответили до начала визита — подтвердить её уже нельзя.'));
    if (b.answer === 'coming') notes.push(t('Клиент ответил на напоминание: «Приду».'));
    if (b.manual) notes.push(t('Вы добавили эту запись сами — клиенту бот ничего не присылает.'));
    else if (b.telegram && !b.sample && !missed) notes.push(t('Клиент записался через бота — о решении ему придёт сообщение.'));

    const body = `
      <div class="profile">${avatar(b.name, 'lg')}<div><div class="profile-name">${esc(b.name)}</div>
        <div class="profile-sub">${esc(b.phone || t('без телефона'))}${b.username ? ' · @' + esc(b.username) : ''}</div></div></div>
      ${b.sample ? '' : contactButtons(b)}
      <div class="group">
        ${infoRow('calendar', t('Когда'), `${dayLong(b.day)}<br>${hm(b.start)}–${hm(b.end)}`)}
        ${infoRow('scissors', t('Услуги'), esc(b.title))}
        ${infoRow('wallet', t('Стоимость'), `${money(b.price)} · ${dur(b.duration)}`)}
        ${infoRow('info', t('Статус'), statusChip(b))}
      </div>
      ${notes.map((n) => `<div class="note" style="margin-top:10px">${icon('info', 'ic-sm')}<div>${n}</div></div>`).join('')}`;

    let foot = '';
    if (b.can_manage && b.status === 'pending' && !missed) {
      foot = `<div class="btn-row">
        <button class="btn danger" data-act="decline" data-id="${b.id}">${t('Отклонить')}</button>
        <button class="btn success" data-act="confirm" data-id="${b.id}">${icon('check', 'ic-sm')}${t('Подтвердить')}</button></div>`;
    } else if (b.can_manage && b.status === 'confirmed' && future) {
      foot = `<button class="btn danger" data-act="cancel" data-id="${b.id}">${t('Отменить запись')}</button>`;
    }
    openSheet({ title: t('Запись #{id}', { id: b.id }), body, foot });
  }

  function infoRow(ic, label, value) {
    return `<div class="row icon-left"><span class="row-ic">${icon(ic, 'ic-sm')}</span>
      <div class="row-main"><div class="row-sub" style="margin:0">${label}</div><div class="row-title" style="font-weight:600">${value}</div></div></div>`;
  }

  async function bookingAction(id, action, btn) {
    const b = S.bookings.get(id);
    const questions = {
      decline: t('Отклонить заявку? Клиент получит уведомление и сможет выбрать другое время.'),
      cancel: t('Отменить запись? Время освободится, клиент получит уведомление.'),
    };
    if (questions[action] && !(await confirmDialog(questions[action]))) return;
    if (btn) btn.classList.add('loading');
    try {
      const data = await api(`/bookings/${id}/${action}`, { method: 'POST' });
      remember([data.booking]);
      S.boot.stats = data.stats;
      haptic.ok();
      toast({ confirm: t('Запись подтверждена'), decline: t('Заявка отклонена'), cancel: t('Запись отменена') }[action]);
      const card = $(`#req-${id}`);
      if (card) card.classList.add('leaving');
      if (stack.length) closeSheet();
      if (S.pending) S.pending = S.pending.filter((x) => x.id !== id || data.booking.status === 'pending');
      S.daysStale = true;
      if (S.clients) S.clients = null;
      setTimeout(() => { render(); renderTabbar(); refreshTab(S.tab); }, card ? 280 : 0);
    } catch (e) {
      if (btn) btn.classList.remove('loading');
      handleError(e);
      if (e.status === 409) refreshTab(S.tab);
    }
    return b;
  }

  // ── карточка клиента ──────────────────────────────────────────────────

  function openClient(key) {
    const c = (S.clients || []).find((x) => x.key === key);
    if (!c) return;
    haptic.tap();
    const history = c.history.map((b) => `<button class="row press" data-act="open-booking" data-id="${b.id}">
        <div class="row-main"><div class="row-title">${dayShort(b.day)}, ${hm(b.start)}</div><div class="row-sub">${esc(b.title)}</div></div>
        ${statusChip(b)}</button>`).join('');
    const body = `
      <div class="profile">${avatar(c.name, 'lg')}<div><div class="profile-name">${esc(c.name)}</div>
        <div class="profile-sub">${esc(c.phone || t('без телефона'))}${c.username ? ' · @' + esc(c.username) : ''}</div></div></div>
      ${c.sample ? '' : contactButtons(c)}
      <div class="tiles">
        <div class="tile"><b class="num">${c.visits}</b><span>${plural(c.visits, t('визит|визита|визитов'), false)}</span></div>
        <div class="tile"><b class="num">${money(c.spent)}</b><span>${t('сумма')}</span></div>
        <div class="tile"><b>${c.next ? relDay(c.next.day) || dm(c.next.day) : c.last ? dm(c.last) : '—'}</b><span>${c.next ? t('визит в {time}', { time: hm(c.next.start) }) : t('последний визит')}</span></div>
      </div>
      <div class="sec-title">${t('История')}</div>
      <div class="group">${history}</div>`;
    const foot = c.sample ? '' : `<button class="btn primary" data-act="rebook" data-key="${esc(c.key)}">${icon('plus', 'ic-sm')}${t('Записать снова')}</button>`;
    openSheet({ title: t('Клиент'), body, foot });
  }

  // ── редактор дня ──────────────────────────────────────────────────────

  async function openDayEditor(day) {
    haptic.tap();
    if (!S.schedule) {
      try { await loadSchedule(); } catch (e) { return handleError(e); }
    }
    const sheet = openSheet({ title: dayLong(day), body: dayEditorBody(day), onClose: () => { if (S.tab === 'home' && S.daysStale) refreshTab('home'); } });
    sheet.day = day;
    S.daySheet = sheet;
  }

  function dayEditorBody(day) {
    const d = S.schedule.days.find((x) => x.day === day);
    if (!d) return emptyState('calendar', t('Дата вне графика'), t('Можно настроить ближайшие две недели.'), '', 'gray');
    const wd = weekday(day);
    if (d.weekend) {
      return emptyState('moon', t('Выходной по графику'), t('{day} у вас нерабочий день. Включите, если работаете {days}.', { day: WD_FULL()[wd], days: WD_PLURAL()[wd] }),
        `<button class="btn primary press" data-act="wk-enable" data-wd="${wd}">${t('Работать {days}', { days: WD_PLURAL()[wd] })}</button>`, 'gray');
    }
    const open = !d.day_off;
    const hoursText = range(d.hours[0], d.hours[1]);
    const brk = `<b class="num">${d.breaks.map(([s, e]) => range(s, e)).join(', ')}</b>`;
    let html = `<div class="group"><div class="row">
        <div class="row-main"><div class="row-title">${t('Принимать записи')}</div>
        <div class="row-sub">${open ? hoursText : t('Клиенты не видят этот день')}${d.bookings ? ' · ' + plural(d.bookings, t('запись|записи|записей')) : ''}</div></div>
        <label class="switch"><input type="checkbox" data-change="day-open" data-day="${day}" ${open ? 'checked' : ''}><span></span></label>
      </div></div>`;
    if (open) {
      html += `<div class="sec-title">${t('Закрыть часы')} <span class="hint">${t('нажмите на час')}</span></div>
        ${d.breaks.length ? `<div class="note note-warn" style="margin-bottom:10px">${icon('coffee', 'ic-sm')}<div>${d.breaks.length === 1 ? t('Перерыв по графику: {ranges}. Меняются во вкладке «График».', { ranges: brk }) : t('Перерывы по графику: {ranges}. Меняются во вкладке «График».', { ranges: brk })}</div></div>` : ''}
        <div class="hours-grid">${d.chunks.map((m) => {
          if (d.break_chunks.includes(m)) {
            return `<button class="hour brk" data-act="brk-hour" aria-label="${t('{time} — перерыв', { time: hm(m) })}">${icon('coffee', 'ic-xs')}<span>${hm(m)}</span></button>`;
          }
          const closed = d.blocked.includes(m), booked = d.booked.includes(m);
          return `<button class="hour ${closed ? 'closed' : ''}" data-act="toggle-hour" data-day="${day}" data-start="${m}" aria-pressed="${closed}">
            ${closed ? icon('lock', 'ic-xs') : ''}<span>${hm(m)}</span>${booked ? '<i class="booked-dot"></i>' : ''}</button>`;
        }).join('')}</div>
        <div class="legend"><span><i style="background:var(--red)"></i>${t('закрыто для записи')}</span>${d.break_chunks.length ? `<span><i style="background:var(--amber-soft);box-shadow:inset 0 0 0 1.5px var(--amber)"></i>${t('перерыв')}</span>` : ''}<span><i style="background:var(--accent);border-radius:50%"></i>${t('есть запись — она останется в силе')}</span></div>`;
    }
    if (d.day_off && d.bookings) {
      html += `<div class="note note-warn" style="margin-top:12px">${icon('info', 'ic-sm')}<div>${t('На этот день уже есть записи — закрытие их не отменяет.')}</div></div>`;
    }
    return html;
  }

  function refreshDaySheet() {
    const sheet = S.daySheet;
    if (sheet && stack.includes(sheet)) sheet.set('body', dayEditorBody(sheet.day));
  }

  async function scheduleCall(path, body, { method = 'PUT', okText = '' } = {}) {
    try {
      setSchedule(await api(path, { method, body }));
      S.daysStale = true;
      if (okText) toast(okText);
      haptic.ok();
      refreshDaySheet();
      if (S.tab === 'schedule') render();
      if (S.tab === 'home' && !stack.length) refreshTab('home');
      return true;
    } catch (e) {
      handleError(e);
      refreshDaySheet();
      if (S.tab === 'schedule') render();
      return false;
    }
  }

  // ── перерывы ──────────────────────────────────────────────────────────

  // Когда может начаться перерыв: рабочее время дня недели вне уже заданных перерывов (шаг 30 минут)
  function breakStarts(wd) {
    const h = S.schedule.weekly[wd];
    if (!h) return [];
    const br = S.schedule.breaks[wd] || [];
    const out = [];
    for (let m = h[0]; m < h[1]; m += 30) if (!br.some(([s, e]) => s <= m && m < e)) out.push(m);
    return out;
  }

  // До скольки: до следующего перерыва или конца дня; перерыв на весь день не даём — это выходной
  function breakEnds(wd, start) {
    const h = S.schedule.weekly[wd];
    const next = (S.schedule.breaks[wd] || []).map(([s]) => s).filter((s) => s > start);
    const limit = Math.min(h[1], ...next);
    const out = [];
    for (let m = start + 30; m <= limit; m += 30) if (!(start === h[0] && m === h[1])) out.push(m);
    return out;
  }

  function openBreakSheet(wd) {
    haptic.tap();
    const starts = breakStarts(wd);
    if (!starts.length) return;
    const start = starts.includes(780) ? 780 : (starts.find((m) => m >= 720) ?? starts[0]);
    const h = S.schedule.weekly[wd];
    const working = S.schedule.weekly.map((x, i) => (x ? WD()[i] : null)).filter(Boolean);
    const body = `
      <p class="hero-sub" style="margin:0 4px 12px">${t('{day}: работаете {hours}. На время перерыва клиенты не смогут записаться — например, обед.', { day: WD_FULL()[wd], hours: range(h[0], h[1]) })}</p>
      <div class="group">
        <div class="row"><div class="row-main"><div class="row-title">${t('Начало')}</div></div>
          <span class="sel-wrap"><select id="brk-s" data-change="brk-s" data-wd="${wd}" aria-label="${t('Начало перерыва')}">${starts.map((m) => `<option value="${m}" ${m === start ? 'selected' : ''}>${hm(m)}</option>`).join('')}</select></span></div>
        <div class="row"><div class="row-main"><div class="row-title">${t('Конец')}</div></div>
          <span class="sel-wrap"><select id="brk-e" data-change="brk-e" aria-label="${t('Конец перерыва')}"></select></span></div>
      </div>
      ${working.length > 1 ? `<div class="group" style="margin-top:12px"><div class="row">
        <div class="row-main"><div class="row-title">${t('Во все рабочие дни')}</div><div class="row-sub">${working.join(', ')}</div></div>
        <label class="switch"><input type="checkbox" id="brk-all"><span></span></label></div></div>` : ''}`;
    const sheet = openSheet({ title: t('Новый перерыв'), body, foot: `<button class="btn primary" id="brk-save" data-act="brk-save" data-wd="${wd}">${t('Добавить')}</button>` });
    breakFillEnds(wd, start, start + 60);
    return sheet;
  }

  function breakFillEnds(wd, start, want) {
    const ends = breakEnds(wd, start);
    const pick = ends.includes(want) ? want : ends[0];
    $('#brk-e').innerHTML = ends.map((m) => `<option value="${m}" ${m === pick ? 'selected' : ''}>${hm(m)}</option>`).join('');
    breakUpdateFoot();
  }

  function breakUpdateFoot() {
    const s = Number($('#brk-s').value), e = Number($('#brk-e').value);
    $('#brk-save').textContent = t('Добавить перерыв {range}', { range: range(s, e) });
  }

  async function breakSave(el) {
    const wd = Number(el.dataset.wd);
    const start = Number($('#brk-s').value), end = Number($('#brk-e').value);
    const all = !!($('#brk-all') || {}).checked;
    el.classList.add('loading');
    try {
      setSchedule(await api('/schedule/breaks', { method: 'POST', body: { wd, start, end, all } }));
      S.daysStale = true;
      haptic.ok();
      toast(all ? t('Перерыв {range} — во все рабочие дни', { range: range(start, end) }) : t('Перерыв {range} добавлен', { range: range(start, end) }));
      closeSheet();
      if (S.tab === 'schedule') render();
    } catch (e) {
      el.classList.remove('loading');
      handleError(e);
    }
  }

  async function breakRemove(el) {
    const wd = Number(el.dataset.wd), start = Number(el.dataset.s), end = Number(el.dataset.e);
    haptic.tap();
    if (!(await confirmDialog(t('Убрать перерыв {range} ({day})? Это время снова станет доступно для записи.', { range: range(start, end), day: lc(WD_FULL()[wd]) })))) return;
    scheduleCall('/schedule/breaks/remove', { wd, start, end }, { method: 'POST', okText: t('Перерыв убран') });
  }

  // ── новая запись ──────────────────────────────────────────────────────

  function openNewBooking(pre = {}) {
    haptic.tap();
    const nb = {
      services: new Set(pre.services || []),
      day: pre.day || S.day || S.boot.today,
      start: pre.start != null ? pre.start : null,
      slots: null, loading: false,
    };
    S.nb = nb;
    const days = Array.from({ length: S.boot.booking_days }, (_, i) => addDays(S.boot.today, i));
    const closedDays = new Set(S.days.filter((d) => !d.hours).map((d) => d.day));
    const body = `
      <div class="sec-title">${t('Услуги')}</div>
      <div class="svc-list" id="nb-svc">${nbServices()}</div>
      <div class="sec-title">${t('День')}</div>
      <div class="strip" id="nb-days" style="margin-top:0">${days.map((d) => `<button class="dchip sm ${d === nb.day ? 'sel' : ''} ${closedDays.has(d) ? 'weekend' : ''}" data-act="nb-day" data-day="${d}">
          <span class="dchip-wd">${d === S.boot.today ? t('сег') : WD()[weekday(d)]}</span><span class="dchip-num num">${dayNum(d)}</span></button>`).join('')}</div>
      <div class="sec-title">${t('Время')} <span class="hint" id="nb-dur"></span></div>
      <div id="nb-times"></div>
      <div class="sec-title">${t('Клиент')}</div>
      <div class="group fields">
        <input class="field" id="nb-name" placeholder="${t('Имя')}" autocomplete="off" value="${esc(pre.name || '')}" maxlength="60">
        <input class="field" id="nb-phone" type="tel" inputmode="tel" placeholder="${t('Телефон (необязательно)')}" value="${esc(pre.phone || '')}" maxlength="25">
      </div>
      <p class="hero-sub" style="font-size:13px;margin:8px 4px 0">${t('Запись сразу станет подтверждённой, а это время пропадёт у клиентов в боте.')}</p>`;
    const sheet = openSheet({ title: t('Новая запись'), body, foot: `<button class="btn primary" data-act="nb-save" id="nb-save" disabled>${t('Записать')}</button>` });
    const strip = $('#nb-days', sheet.el);
    const sel = $('.dchip.sel', strip);
    if (sel) strip.scrollLeft = sel.offsetLeft - (strip.clientWidth - sel.clientWidth) / 2;
    sheet.el.addEventListener('input', nbUpdateFoot);
    nbLoadSlots();
  }

  function nbServices() {
    return S.boot.services.map((s) => `<button class="svc ${S.nb.services.has(s.id) ? 'sel' : ''}" data-act="nb-svc" data-id="${s.id}">
        <div class="svc-main"><div class="svc-title">${esc(s.title)}</div><div class="svc-sub">${money(s.price)} · ${dur(s.duration)}</div></div>
        <span class="svc-check">${icon('check', 'ic-xs')}</span></button>`).join('');
  }

  function nbTotals() {
    const chosen = S.boot.services.filter((s) => S.nb.services.has(s.id));
    return { price: chosen.reduce((a, s) => a + s.price, 0), duration: chosen.reduce((a, s) => a + s.duration, 0), n: chosen.length };
  }

  function nbRenderTimes() {
    const nb = S.nb;
    const box = $('#nb-times');
    if (!box) return;
    const tot = nbTotals();
    $('#nb-dur').textContent = tot.n ? t('визит {dur}', { dur: dur(tot.duration) }) : '';
    if (!tot.n) box.innerHTML = `<div class="muted-box">${t('Сначала отметьте услуги — покажу свободное время под их длительность')}</div>`;
    else if (nb.loading && !nb.slots) box.innerHTML = '<div class="times">' + Array.from({ length: 8 }, () => '<div class="sk" style="height:44px"></div>').join('') + '</div>';
    else if (!nb.slots || !nb.slots.length) box.innerHTML = `<div class="muted-box">${t('На этот день свободного времени нет — выберите другой день')}</div>`;
    else {
      box.innerHTML = '<div class="times">' + nb.slots.map((m) => `<button class="time ${m === nb.start ? 'sel' : ''}" data-act="nb-time" data-start="${m}">${hm(m)}</button>`).join('') + '</div>';
    }
    nbUpdateFoot();
  }

  function nbUpdateFoot() {
    const btn = $('#nb-save');
    if (!btn || !S.nb) return;
    const tot = nbTotals();
    const name = ($('#nb-name') || {}).value || '';
    const ok = tot.n && S.nb.start != null && S.nb.slots && S.nb.slots.includes(S.nb.start) && name.trim().length >= 2;
    btn.disabled = !ok;
    btn.innerHTML = tot.n && S.nb.start != null ? t('Записать на {time} · {price}', { time: hm(S.nb.start), price: money(tot.price) }) : t('Записать');
  }

  let nbSeq = 0;
  async function nbLoadSlots() {
    const nb = S.nb;
    if (!nb.services.size) { nb.slots = null; return nbRenderTimes(); }
    const seq = ++nbSeq;
    nb.loading = true;
    nbRenderTimes();
    try {
      const data = await api(`/slots?day=${nb.day}&services=${[...nb.services].join(',')}`);
      if (seq !== nbSeq) return;
      nb.slots = data.starts;
      if (nb.start != null && !nb.slots.includes(nb.start)) {
        // время из «свободного окна» не подходит под длительность — берём ближайшее после него
        const next = nb.slots.find((m) => m >= nb.start);
        nb.start = next != null ? next : null;
      }
    } catch (e) {
      handleError(e);
      nb.slots = [];
    } finally {
      if (seq === nbSeq) { nb.loading = false; nbRenderTimes(); }
    }
  }

  async function nbSave(btn) {
    const nb = S.nb;
    btn.classList.add('loading');
    try {
      const data = await api('/bookings', {
        method: 'POST',
        body: { services: [...nb.services], day: nb.day, start: nb.start, name: $('#nb-name').value, phone: $('#nb-phone').value },
      });
      remember([data.booking]);
      S.boot.stats = data.stats;
      haptic.ok();
      toast(t('Запись добавлена'));
      closeSheet();
      S.day = nb.day;
      S.daysStale = true;
      S.clients = null;
      if (S.tab !== 'home') switchTab('home'); else refreshTab('home');
    } catch (e) {
      btn.classList.remove('loading');
      handleError(e);
      if (e.status === 409) { nb.start = null; nbLoadSlots(); }
    }
  }

  // ══ клиент ═══════════════════════════════════════════════════════════

  const C = {
    step: 'services',      // services → time → (лист подтверждения)
    services: new Set(),
    slots: null,           // { days: [{ day, starts, off }], duration, price, title }
    day: null,
    start: null,
  };

  const clCanGoBack = () => S.mode === 'client' && S.tab === 'book' && C.step === 'time';

  function clTotals() {
    const chosen = S.boot.services.filter((s) => C.services.has(s.id));
    return {
      n: chosen.length,
      price: chosen.reduce((a, s) => a + s.price, 0),
      duration: chosen.reduce((a, s) => a + s.duration, 0),
      title: chosen.map((s) => s.title).join(' + '),
    };
  }

  function clientNote() {
    if (!S.boot.demo || !S.boot.can_master) return '';
    return `<div class="note" style="margin-bottom:14px">${icon('spark', 'ic-sm')}<div>
      ${t('Демо: запишитесь, а потом нажмите «Я мастер» вверху — увидите свою заявку в кабинете мастера.')}</div></div>`;
  }

  // ── «Запись»: шаг 1 — услуги ──────────────────────────────────────────

  function viewBook() {
    return C.step === 'time' && C.services.size ? viewBookTime() : viewBookServices();
  }

  function viewBookServices() {
    const tot = clTotals();
    return `<section class="page">
        <header class="hero stack">
          ${heroTop(t('Здравствуйте, {name}', { name: esc(S.boot.user.first_name) }))}
          <h1 class="hero-title">${t('Запись к мастеру')}</h1>
          <p class="hero-sub">${t('Отметьте услуги — можно несколько. Подберу свободное время под весь визит.')}</p>
        </header>
        ${clientNote()}
        <div class="steps"><span class="on">${t('Услуги')}</span><i></i><span>${t('Время')}</span><i></i><span>${t('Контакты')}</span></div>
        <div class="svc-list" id="cl-svc">${S.boot.services.map(clServiceCard).join('')}</div>
      </section>
      <div class="cta-bar ${tot.n ? 'show' : ''}" id="cl-cta">${clCta()}</div>`;
  }

  function clServiceCard(s) {
    return `<button class="svc svc-lg ${C.services.has(s.id) ? 'sel' : ''}" data-act="cl-svc" data-id="${s.id}">
        <span class="svc-emoji">${esc(s.emoji)}</span>
        <div class="svc-main">
          <div class="svc-title">${esc(s.title)}</div>
          ${s.description ? `<div class="svc-desc">${esc(s.description)}</div>` : ''}
          <div class="svc-price"><b>${money(s.price)}</b><span>${dur(s.duration)}</span></div>
        </div>
        <span class="svc-check">${icon('check', 'ic-xs')}</span>
      </button>`;
  }

  function clCta() {
    const tot = clTotals();
    if (!tot.n) return '';
    return `<button class="btn primary cta" data-act="cl-next">
        <span>${t('Выбрать время')}</span>
        <span class="cta-sum">${plural(tot.n, t('услуга|услуги|услуг'))} · ${dur(tot.duration)} · ${money(tot.price)}</span>
      </button>`;
  }

  function clToggleService(el) {
    const s = S.boot.services.find((x) => x.id === el.dataset.id);
    if (!s) return;
    if (C.services.has(s.id)) {
      C.services.delete(s.id);
    } else {
      const tot = clTotals();
      if (S.boot.longest_day && tot.duration + s.duration > S.boot.longest_day) {
        haptic.warn();
        return toast(t('Столько услуг не поместится в один визит'), 'error');
      }
      C.services.add(s.id);
    }
    C.slots = null;
    el.classList.toggle('sel', C.services.has(s.id));
    haptic.select();
    const cta = $('#cl-cta');
    cta.innerHTML = clCta();
    cta.classList.toggle('show', C.services.size > 0);
  }

  // ── «Запись»: шаг 2 — день и время ────────────────────────────────────

  function clGoTime() {
    if (!C.services.size) return;
    haptic.tap();
    C.step = 'time';
    render({ keepScroll: false });
    window.scrollTo(0, 0);
    refreshTab('book');
  }

  function clBack() {
    C.step = 'services';
    haptic.select();
    render({ keepScroll: false });
    window.scrollTo(0, 0);
  }

  let clSeq = 0;
  async function loadClientSlots() {
    if (S.mode !== 'client' || C.step !== 'time' || !C.services.size) return;
    const seq = ++clSeq;
    let data;
    try {
      data = await api(`/client/slots?services=${[...C.services].join(',')}`);
    } catch (e) {
      if (e.status !== 400) throw e;
      C.step = 'services';
      toast(e.message, 'error');
      return;
    }
    if (seq !== clSeq) return;
    C.slots = data;
    const open = data.days.filter((d) => d.starts.length);
    if (!open.some((d) => d.day === C.day)) C.day = open.length ? open[0].day : null;
  }

  function viewBookTime() {
    const tot = clTotals();
    const sl = C.slots;
    const head = `<header class="hero hero-step">
        <button class="icon-btn press" data-act="cl-back" aria-label="${t('Назад')}">${icon('back')}</button>
        <div><div class="hero-kicker">${t('Шаг 2 из 3')}</div><h1 class="hero-title">${t('День и время')}</h1></div>
      </header>
      <button class="picked press" data-act="cl-back">
        <div class="picked-main"><div class="picked-title">${esc(tot.title)}</div><div class="picked-sub">${dur(tot.duration)} · ${money(tot.price)}</div></div>
        <span class="picked-edit">${t('Изменить')}</span>
      </button>`;
    if (!sl) {
      return `<section class="page">${head}<div class="strip">${skeletonStrip()}</div>
        <div class="times" style="margin-top:22px">${Array.from({ length: 8 }, () => '<div class="sk" style="height:44px"></div>').join('')}</div></section>`;
    }
    const open = sl.days.filter((d) => d.starts.length);
    if (!open.length) {
      return `<section class="page">${head}${emptyState('calendar', t('Свободного времени нет'),
        t('На ближайшие две недели под этот визит всё занято. Попробуйте выбрать меньше услуг или напишите мастеру.'),
        `<button class="btn soft press" data-act="cl-back">${t('Изменить услуги')}</button>`, 'gray')}</section>`;
    }
    const day = sl.days.find((d) => d.day === C.day) || open[0];
    return `<section class="page">${head}
        <div class="strip" id="strip">${sl.days.map(clDayChip).join('')}</div>
        <div id="cl-day">${clDayTimes(day, tot)}</div>
      </section>`;
  }

  function clDayChip(d) {
    const n = d.starts.length;
    const dots = n ? Array.from({ length: n >= 8 ? 3 : n >= 4 ? 2 : 1 }, () => '<i></i>').join('') : '';
    const cls = [d.day === C.day ? 'sel' : '', n ? '' : 'disabled', d.off ? 'weekend' : ''].join(' ');
    return `<button class="dchip ${cls}" data-act="cl-day" data-day="${d.day}">
        <span class="dchip-wd">${d.day === S.boot.today ? t('сег') : WD()[weekday(d.day)]}</span>
        <span class="dchip-num num">${dayNum(d.day)}</span>
        <span class="dchip-dots">${dots}</span>
      </button>`;
  }

  function clDayTimes(d, tot = clTotals()) {
    const groups = [[t('Утро'), 0, 720], [t('День##время суток'), 720, 1020], [t('Вечер'), 1020, 1440]];
    const blocks = groups.map(([label, a, b]) => {
      const list = d.starts.filter((m) => m >= a && m < b);
      if (!list.length) return '';
      return `<div class="tgroup"><div class="tgroup-label">${label}</div><div class="times">${list.map((m) =>
        `<button class="time press" data-act="cl-time" data-start="${m}">${hm(m)}</button>`).join('')}</div></div>`;
    }).join('');
    return `<div class="dayhead"><div><h2>${dayLong(d.day)}</h2>
        <p>${t('{options} · визит {dur}', { options: plural(d.starts.length, t('вариант начала|варианта начала|вариантов начала')), dur: dur(tot.duration) })}</p></div></div>${blocks}`;
  }

  // ── шаг 3 — подтверждение ─────────────────────────────────────────────

  function openClientConfirm(start) {
    haptic.tap();
    C.start = start;
    const tot = clTotals();
    const p = S.boot.profile || {};
    const d = toDate(C.day);
    const body = `
      <div class="ticket">
        <div class="ticket-date"><b class="num">${d.getUTCDate()}</b><span>${MONTHS_SHORT()[d.getUTCMonth()]}</span></div>
        <div><div class="ticket-when">${dayLong(C.day)}</div><div class="ticket-time">${range(start, start + tot.duration)}</div></div>
      </div>
      <div class="group">
        ${infoRow('scissors', t('Услуги'), esc(tot.title))}
        ${infoRow('wallet', t('Стоимость'), `${money(tot.price)} · ${dur(tot.duration)}`)}
        ${infoRow('pin', t('Адрес'), esc(S.boot.salon.address))}
      </div>
      <div class="sec-title">${t('Ваши контакты')}</div>
      <div class="group fields">
        <input class="field" id="cl-name" placeholder="${t('Имя')}" autocomplete="given-name" maxlength="40" value="${esc(p.name || S.boot.user.first_name || '')}">
        <input class="field" id="cl-phone" type="tel" inputmode="tel" autocomplete="tel" maxlength="25" placeholder="${t('Телефон, например +7 900 123-45-67')}" value="${esc(p.phone || '')}">
      </div>
      <p class="fine">${t('Мастер подтвердит запись — уведомление придёт в чат с ботом. За сутки до визита бот напомнит о записи.')}</p>`;
    const sheet = openSheet({
      title: t('Шаг 3 из 3 · Подтверждение'),
      body,
      foot: `<button class="btn primary" id="cl-send" data-act="cl-send">${t('Записаться на {time} · {price}', { time: hm(start), price: money(tot.price) })}</button>`,
    });
    sheet.el.addEventListener('input', clValidate);
    clValidate();
  }

  function clValidate() {
    const btn = $('#cl-send');
    if (!btn) return;
    const name = ($('#cl-name') || {}).value || '';
    const digits = (($('#cl-phone') || {}).value || '').replace(/\D/g, '');
    btn.disabled = name.trim().length < 2 || digits.length < 10;
  }

  async function clSend(btn) {
    btn.classList.add('loading');
    try {
      const data = await api('/client/bookings', {
        method: 'POST',
        body: { services: [...C.services], day: C.day, start: C.start, name: $('#cl-name').value, phone: $('#cl-phone').value },
      });
      const b = data.booking;
      haptic.ok();
      S.boot.profile = { name: b.name, phone: b.phone };
      closeSheet();
      C.services.clear();
      C.step = 'services';
      C.slots = null;
      C.day = null;
      render({ keepScroll: false });
      showBooked(b);
      loadMy().then(renderTabbar).catch(() => {});
    } catch (e) {
      btn.classList.remove('loading');
      handleError(e);
      if (e.code === 'slot_taken') { closeSheet(); refreshTab('book'); }
      if (e.code === 'too_many') { closeSheet(); switchTab('my'); }
    }
  }

  function showBooked(b) {
    const body = `
      <div class="done">
        <div class="done-ic">${icon('check')}</div>
        <h3>${t('Заявка отправлена')}</h3>
        <p>${t('Мастер подтвердит запись — пришлю уведомление в чат с ботом.')}</p>
      </div>
      <div class="group">
        ${infoRow('calendar', t('Когда'), `${dayLong(b.day)}, ${hm(b.start)}–${hm(b.end)}`)}
        ${infoRow('scissors', t('Услуги'), esc(b.title))}
        ${infoRow('wallet', t('Стоимость'), money(b.price))}
      </div>`;
    openSheet({
      title: '',
      body,
      foot: `<div class="btn-row"><button class="btn soft" data-act="close-sheet">${t('Готово')}</button>
        <button class="btn primary" data-act="goto-tab" data-tab="my">${t('Мои записи')}</button></div>`,
    });
  }

  // ── «Мои записи» ──────────────────────────────────────────────────────

  const CLIENT_STATUS = () => ({
    pending: [t('Ждёт подтверждения'), 'amber'],
    confirmed: [t('Подтверждена'), 'green'],
    declined: [t('Мастер не сможет'), 'red'],
    cancelled: [t('Отменена'), 'red'],
  });
  function clientStatus(b) {
    const over = overLabel(b, t('Мастер не ответил'));
    if (over) return `<span class="chip">${over}</span>`;
    if (b.status === 'confirmed' && b.answer === 'coming') return `<span class="chip green">${icon('check', 'ic-xs')}${t('Вы придёте')}</span>`;
    if (b.status === 'cancelled') return `<span class="chip red">${b.cancelled_by === 'master' ? t('Отменил мастер') : t('Вы отменили')}</span>`;
    const [label, color] = CLIENT_STATUS()[b.status] || [b.status, ''];
    return `<span class="chip ${color}">${label}</span>`;
  }

  function viewMy() {
    const m = S.my;
    const head = `<header class="hero stack">${heroTop(esc(S.boot.salon.name))}
        <h1 class="hero-title">${t('Мои записи')}</h1>
        <p class="hero-sub">${m && m.upcoming.length ? t('Мастер подтвердит заявку — пришлю уведомление в чат с ботом.') : t('Здесь будут ваши визиты и их статус.')}</p>
      </header>`;
    if (!m) return `<section class="page">${head}${[1, 2].map(() => '<div class="sk" style="height:150px;margin-bottom:10px"></div>').join('')}</section>`;
    const bookBtn = `<button class="btn primary press" data-act="goto-tab" data-tab="book">${t('Записаться')}</button>`;
    if (!m.upcoming.length && !m.history.length) {
      return `<section class="page">${head}${emptyState('calendar', t('Записей пока нет'), t('Выберите услуги, день и свободное время — это займёт минуту.'), bookBtn)}</section>`;
    }
    const upcoming = m.upcoming.length
      ? m.upcoming.map(myCard).join('')
      : `<div class="card">${emptyState('calendar', t('Предстоящих визитов нет'), t('Запишитесь снова — мастер будет рад.'), bookBtn)}</div>`;
    const history = m.history.length ? `<div class="sec-title">${t('История')}</div><div class="group">${m.history.map((b) => `
        <div class="row">
          <div class="row-main"><div class="row-title">${dayShort(b.day)}, ${hm(b.start)}</div><div class="row-sub">${esc(b.title)}</div></div>
          ${clientStatus(b)}
          <button class="mini-btn press" data-act="cl-repeat" data-id="${b.id}" aria-label="${t('Записаться снова')}">${icon('repeat', 'ic-sm')}</button>
        </div>`).join('')}</div>` : '';
    return `<section class="page">${head}${upcoming}${history}</section>`;
  }

  function myCard(b) {
    const d = toDate(b.day);
    const hint = b.status === 'pending'
      ? t('Мастер ещё не ответил — как только подтвердит, придёт сообщение в чат.')
      : t('Запись подтверждена. За сутки бот напомнит о визите.');
    return `<article class="card my" id="my-${b.id}">
        <div class="my-top">
          <div class="my-date ${b.status}"><b class="num">${d.getUTCDate()}</b><span>${MONTHS_SHORT()[d.getUTCMonth()]}</span></div>
          <div class="my-main">
            <div class="my-when">${relDay(b.day) || WD_FULL()[weekday(b.day)]}, ${range(b.start, b.end)}</div>
            <div class="my-title">${esc(b.title)}</div>
            <div class="my-meta"><b>${money(b.price)}</b>${clientStatus(b)}</div>
          </div>
        </div>
        <div class="my-hint">${icon(b.status === 'pending' ? 'clock' : 'check', 'ic-xs')}<span>${hint}</span></div>
        <div class="btn-row">
          <button class="btn sm soft" data-act="cl-route">${icon('route', 'ic-sm')}${t('Маршрут')}</button>
          <button class="btn sm danger" data-act="cl-cancel" data-id="${b.id}">${t('Отменить')}</button>
        </div>
      </article>`;
  }

  async function clCancel(id, btn) {
    const b = S.my && S.my.upcoming.find((x) => x.id === id);
    const when = b ? t('{day} в {time}', { day: lc(dayShort(b.day)), time: hm(b.start) }) : '';
    const question = when
      ? t('Отменить запись на {when}? Мастер получит уведомление, время освободится.', { when })
      : t('Отменить запись? Мастер получит уведомление, время освободится.');
    if (!(await confirmDialog(question))) return;
    btn.classList.add('loading');
    try {
      await api(`/client/bookings/${id}/cancel`, { method: 'POST' });
      haptic.ok();
      toast(t('Запись отменена'));
      const card = $(`#my-${id}`);
      if (card) card.classList.add('leaving');
      await loadMy();
      setTimeout(() => { render(); renderTabbar(); }, card ? 280 : 0);
    } catch (e) {
      btn.classList.remove('loading');
      handleError(e);
      refreshTab('my');
    }
  }

  function clStartWith(ids) {
    C.services = new Set(ids.filter((id) => S.boot.services.some((s) => s.id === id)));
    C.slots = null;
    C.day = null;
    C.step = C.services.size ? 'time' : 'services';
    if (S.tab !== 'book') switchTab('book');
    else { render({ keepScroll: false }); refreshTab('book'); }
  }

  // ── «Салон» ───────────────────────────────────────────────────────────

  function viewSalon() {
    const s = S.boot.salon;
    const tgUrl = s.telegram ? `https://t.me/${s.telegram}` : '';
    const services = S.boot.services.map((x) => `
        <button class="row press" data-act="cl-quick" data-id="${x.id}">
          <span class="svc-emoji sm">${esc(x.emoji)}</span>
          <div class="row-main"><div class="row-title">${esc(x.title)}</div><div class="row-sub">${dur(x.duration)}${x.description ? ' · ' + esc(x.description) : ''}</div></div>
          <span class="row-value strong num">${money(x.price)}</span>
        </button>`).join('');
    return `<section class="page">
        <header class="hero stack">${heroTop(t('Мастер {name}', { name: esc(s.master) }))}
          <h1 class="hero-title">${esc(s.name)}</h1>
          <p class="hero-sub">${esc(s.tagline.charAt(0).toUpperCase() + s.tagline.slice(1))}</p>
        </header>
        <div class="contacts">
          <a class="cbtn press" href="${phoneHref(s.phone)}">${icon('phone')}${t('Позвонить')}</a>
          <button class="cbtn press" data-act="cl-route">${icon('route')}${t('Маршрут')}</button>
          <button class="cbtn press ${tgUrl ? '' : 'disabled'}" data-act="open-tg" data-url="${esc(tgUrl)}">${icon('send')}${t('Написать')}</button>
        </div>
        <div class="group">
          ${infoRow('pin', t('Адрес'), `${esc(s.address)}${s.directions ? `<div class="row-note">${esc(s.directions)}</div>` : ''}`)}
          ${infoRow('phone', t('Телефон'), esc(s.phone))}
          ${s.instagram ? `<button class="row icon-left press" data-act="open-link" data-url="https://instagram.com/${esc(s.instagram)}"><span class="row-ic">${icon('insta', 'ic-sm')}</span>
            <div class="row-main"><div class="row-sub" style="margin:0">Instagram</div><div class="row-title" style="font-weight:600">@${esc(s.instagram)}</div></div></button>` : ''}
        </div>
        ${reviewsBlock()}
        <div class="sec-title">${t('График работы')}</div>
        <div class="group">${salonRows(s).map((r) => `<div class="row"><div class="row-main"><div class="row-title">${esc(r.days)}</div>${r.note ? `<div class="row-note">${esc(r.note)}</div>` : ''}</div>
            <span class="row-value ${r.off ? '' : 'strong'} num">${esc(r.hours)}</span></div>`).join('')}</div>
        <div class="sec-title">${t('Услуги и цены')} <span class="hint">${t('нажмите, чтобы записаться')}</span></div>
        <div class="group">${services}</div>
      </section>`;
  }

  // отзывы клиентов: сервер присылает только оценки 4–5 с текстом
  function reviewsBlock() {
    const rv = S.boot.reviews;
    if (!rv || !rv.count || !rv.items.length) return '';
    const avg = LANG === 'en' ? rv.avg.toFixed(1) : rv.avg.toFixed(1).replace('.', ',');
    const starsOf = (n) => '★'.repeat(n) + '☆'.repeat(5 - n);
    const items = rv.items.map((r) => `
        <div class="row review"><div class="row-main">
          <div class="rv-head"><span class="rv-stars">${starsOf(r.rating)}</span><span class="rv-name">${esc(r.name)}</span>${r.day ? `<span class="rv-date">${dm(r.day)}</span>` : ''}</div>
          <div class="rv-text">${esc(r.text)}</div>
          ${r.title ? `<div class="row-note">${esc(r.title)}</div>` : ''}
        </div></div>`).join('');
    return `<div class="sec-title">${t('Отзывы')} <span class="hint">★ ${avg} · ${plural(rv.count, t('оценка|оценки|оценок'))}</span></div>
        <div class="group">${items}</div>`;
  }

  // строки графика: с сервера готовыми полями (schedule_rows); у старого сервера — разбираем текст
  // «Пн–Пт: 10:00–20:00, перерыв 13:00–14:00» без привязки к языку
  function salonRows(s) {
    if (Array.isArray(s.schedule_rows)) return s.schedule_rows;
    return (s.schedule || []).map((line) => {
      const i = line.indexOf(': ');
      const days = i < 0 ? line : line.slice(0, i), rest = i < 0 ? '' : line.slice(i + 2);
      const j = rest.indexOf(', ');
      const hours = j < 0 ? rest : rest.slice(0, j), note = j < 0 ? '' : rest.slice(j + 2);
      return { days, hours, note: note && note[0].toUpperCase() + note.slice(1), off: !/\d/.test(hours) };
    });
  }

  // ── настройки: язык и часовой пояс ────────────────────────────────────

  function settingsBody() {
    const b = S.boot;
    const langs = (b.langs || []).map((l) => `<button class="row press" data-act="set-lang" data-lang="${esc(l.code)}" aria-pressed="${l.code === LANG}">
        <div class="row-main"><div class="row-title" lang="${esc(l.code)}">${esc(l.name)}</div></div>
        <span class="set-check">${l.code === LANG ? icon('check', 'ic-sm') : ''}</span></button>`).join('');
    let html = `<div class="sec-title" style="margin-top:0">${t('Язык')}</div><div class="group">${langs}</div>`;
    if (S.mode === 'master' && (b.tz_options || []).length) {
      const cur = b.tz || {};
      // пояс из окружения может не входить в список — тогда показываем его первым
      const own = b.tz_options.some((o) => o.id === cur.id) ? '' : `<option value="" selected disabled>${esc(cur.label || '')}</option>`;
      const opts = b.tz_options.map((o) => `<option value="${esc(o.id)}" ${o.id === cur.id ? 'selected' : ''}>${esc(o.label)}</option>`).join('');
      html += `<div class="sec-title">${t('Часовой пояс')}</div>
        <div class="group"><label class="row set-tz"><span class="row-ic">${icon('clock', 'ic-sm')}</span>
          <select data-change="set-tz" aria-label="${t('Часовой пояс')}">${own}${opts}</select>
          <span class="chev">${icon('chevron', 'ic-sm')}</span></label></div>
        <p class="fine">${t('По этому поясу считаются рабочие часы, «сегодня» и напоминания клиентам.')}</p>`;
    }
    return html;
  }

  function openSettings() {
    haptic.tap();
    S.settingsSheet = openSheet({ title: t('Настройки'), body: settingsBody() });
  }

  function refreshSettingsSheet() {
    const sheet = S.settingsSheet;
    if (!sheet || !stack.includes(sheet)) return;
    $('.sheet-title', sheet.el).textContent = t('Настройки');
    $('.sheet-close', sheet.el).setAttribute('aria-label', t('Закрыть'));
    sheet.set('body', settingsBody());
  }

  // Язык или пояс поменялись: заново берём всё, что сервер присылает уже переведённым
  // (услуги, салон, названия в записях, строки графика) или считает по поясу («сегодня», часы).
  async function reloadAll({ newDay = false } = {}) {
    if (newDay) S.day = null;
    await loadBoot();
    S.days = []; S.daysStale = true;
    S.pending = null; S.clients = null; S.schedule = null; S.my = null;
    C.slots = null;
    renderTabbar();
    render({ keepScroll: false });
    if (!S.mode) return;
    await refreshTab(S.tab);
    if (S.mode === 'master' && S.tab !== 'requests') loadPending().then(renderTabbar).catch(() => {});
    if (S.mode === 'client' && S.tab !== 'my') loadMy().then(renderTabbar).catch(() => {});
  }

  async function saveSettings(body) {
    try {
      const res = await api('/settings', { method: 'PUT', body });
      if (res.lang) setLang(res.lang);
      await reloadAll({ newDay: 'tz' in body });
      haptic.ok();
      toast('tz' in body ? t('Часовой пояс: {tz}', { tz: (S.boot.tz || res.tz || {}).label || '' }) : t('Язык интерфейса изменён'));
    } catch (e) {
      haptic.err();
      toast(e.message || t('Ошибка'), 'error');
      if (!S.mode) render();   // вернуть отметку на переключателе языка
    }
    refreshSettingsSheet();
  }

  function setLanguage(lang, el) {
    if (!lang || lang === LANG) return haptic.select();
    haptic.select();
    // сразу отмечаем выбор, не дожидаясь сервера
    const box = el.parentElement;
    $$('[data-lang]', box).forEach((x) => {
      const on = x === el;
      x.classList.toggle('on', on);
      x.setAttribute('aria-pressed', on);
      const check = $('.set-check', x);
      if (check) check.innerHTML = on ? icon('check', 'ic-sm') : '';
    });
    saveSettings({ lang });
  }

  function openRoute() {
    const s = S.boot.salon;
    openLink(`https://yandex.ru/maps/?pt=${s.lon},${s.lat}&z=17&l=map`);
  }

  // ── события ───────────────────────────────────────────────────────────

  const ACTIONS = {
    'tab': (el) => switchTab(el.dataset.tab),
    'goto-tab': (el) => { while (stack.length) closeSheet(); switchTab(el.dataset.tab); },
    'pick-role': (el) => setMode(el.dataset.role),
    'switch-role': (el) => { haptic.tap(); setMode(el.dataset.role); },
    'open-link': (el) => openLink(el.dataset.url),
    'settings': () => openSettings(),
    'set-lang': (el) => setLanguage(el.dataset.lang, el),
    // клиент
    'cl-svc': (el) => clToggleService(el),
    'cl-next': () => clGoTime(),
    'cl-back': () => clBack(),
    'cl-day': (el) => {
      C.day = el.dataset.day;
      haptic.select();
      $$('.dchip', $('#strip')).forEach((c) => c.classList.toggle('sel', c.dataset.day === C.day));
      $('#cl-day').innerHTML = clDayTimes(C.slots.days.find((x) => x.day === C.day));
    },
    'cl-time': (el) => openClientConfirm(Number(el.dataset.start)),
    'cl-send': (el) => clSend(el),
    'cl-cancel': (el) => clCancel(Number(el.dataset.id), el),
    'cl-route': () => openRoute(),
    'cl-repeat': (el) => {
      const b = S.my.history.find((x) => x.id === Number(el.dataset.id));
      if (b) clStartWith(b.services);
    },
    'cl-quick': (el) => clStartWith([el.dataset.id]),
    // мастер
    'refresh': async (el) => {
      el.classList.add('spin');
      haptic.tap();
      try { await loadBoot(); await loadDays(); render(); renderTabbar(); toast(t('Обновлено')); }
      catch (e) { handleError(e); }
      finally { el.classList.remove('spin'); }
    },
    'pick-day': (el) => {
      S.day = el.dataset.day;
      haptic.select();
      $$('.dchip', $('#strip')).forEach((c) => c.classList.toggle('sel', c.dataset.day === S.day));
      $('#day').innerHTML = viewDay();
    },
    'open-booking': (el) => openBooking(Number(el.dataset.id)),
    'confirm': (el) => bookingAction(Number(el.dataset.id), 'confirm', el),
    'decline': (el) => bookingAction(Number(el.dataset.id), 'decline', el),
    'cancel': (el) => bookingAction(Number(el.dataset.id), 'cancel', el),
    'close-sheet': () => closeSheet(),
    'open-tg': (el) => {
      const url = el.dataset.url;
      if (!url) return;
      if (has('6.1')) tg.openTelegramLink(url); else window.open(url, '_blank');
    },
    'copy': async (el) => { await copyText(el.dataset.text); haptic.ok(); toast(t('Номер скопирован')); },
    'open-client': (el) => openClient(el.dataset.key),
    'rebook': (el) => {
      const c = S.clients.find((x) => x.key === el.dataset.key);
      const last = c.history.find((b) => b.status !== 'declined') || c.history[0];
      closeSheet();
      openNewBooking({ name: c.name, phone: c.phone, services: last ? last.services.filter((id) => S.boot.services.some((s) => s.id === id)) : [] });
    },
    'new-booking': (el) => openNewBooking({ day: el.dataset.day, start: el.dataset.start != null ? Number(el.dataset.start) : null }),
    'nb-svc': (el) => {
      const id = el.dataset.id;
      if (S.nb.services.has(id)) S.nb.services.delete(id); else S.nb.services.add(id);
      el.classList.toggle('sel');
      haptic.select();
      nbLoadSlots();
    },
    'nb-day': (el) => {
      S.nb.day = el.dataset.day;
      $$('.dchip', $('#nb-days')).forEach((c) => c.classList.toggle('sel', c === el));
      haptic.select();
      nbLoadSlots();
    },
    'nb-time': (el) => {
      S.nb.start = Number(el.dataset.start);
      $$('.time', $('#nb-times')).forEach((c) => c.classList.toggle('sel', c === el));
      haptic.select();
      nbUpdateFoot();
    },
    'nb-save': (el) => nbSave(el),
    'edit-day': (el) => openDayEditor(el.dataset.day),
    'day-open': (el) => scheduleCall('/schedule/day', { day: el.dataset.day, off: false }, { okText: t('День открыт для записи') }),
    'toggle-hour': (el) => {
      const closed = !el.classList.contains('closed');
      el.classList.toggle('closed', closed);   // сразу, не дожидаясь сервера
      haptic.select();
      scheduleCall('/schedule/hour', { day: el.dataset.day, start: Number(el.dataset.start), closed });
    },
    'brk-new': (el) => openBreakSheet(Number(el.dataset.wd)),
    'brk-save': (el) => breakSave(el),
    'brk-remove': (el) => breakRemove(el),
    'brk-hour': () => { haptic.select(); toast(t('Это перерыв по графику — он меняется во вкладке «График»')); },
    'wk-enable': (el) => scheduleCall('/schedule/weekly', { wd: Number(el.dataset.wd), hours: [600, 1140] }, { okText: t('Готово: 10:00–19:00, время можно поменять в «Графике»') }),
    'sched-reset': async () => {
      if (!(await confirmDialog(t('Вернуть исходный график? Ваши изменения в демо-копии пропадут.')))) return;
      scheduleCall('/schedule/reset', null, { method: 'POST', okText: t('Исходный график восстановлен') });
    },
  };

  const CHANGES = {
    'brk-s': (el) => breakFillEnds(Number(el.dataset.wd), Number(el.value), Number(el.value) + 60),
    'brk-e': () => breakUpdateFoot(),
    'wk-toggle': (el) => {
      const wd = Number(el.dataset.wd);
      scheduleCall('/schedule/weekly', { wd, hours: el.checked ? [600, 1140] : null }, { okText: el.checked ? t('{day} — рабочий день', { day: WD_FULL()[wd] }) : t('{day} — выходной', { day: WD_FULL()[wd] }) });
    },
    'wk-open': (el) => {
      const wd = Number(el.dataset.wd);
      scheduleCall('/schedule/weekly', { wd, hours: [Number(el.value), S.schedule.weekly[wd][1]] }, { okText: t('Сохранено') });
    },
    'wk-close': (el) => {
      const wd = Number(el.dataset.wd);
      scheduleCall('/schedule/weekly', { wd, hours: [S.schedule.weekly[wd][0], Number(el.value)] }, { okText: t('Сохранено') });
    },
    'set-tz': (el) => { if (el.value) saveSettings({ tz: el.value }); },
    'day-open': (el) => {
      const off = !el.checked;
      scheduleCall('/schedule/day', { day: el.dataset.day, off }, { okText: off ? t('День закрыт для записи') : t('День открыт для записи') });
    },
  };

  document.addEventListener('click', (e) => {
    const el = e.target.closest('[data-act]');
    if (!el || el.classList.contains('disabled')) return;
    const fn = ACTIONS[el.dataset.act];
    if (fn) { e.preventDefault(); fn(el, e); }
  });
  document.addEventListener('change', (e) => {
    const el = e.target.closest('[data-change]');
    if (el && CHANGES[el.dataset.change]) CHANGES[el.dataset.change](el, e);
  });
  document.addEventListener('input', (e) => {
    if (e.target.id === 'q') {
      S.query = e.target.value;
      const list = $('#client-list');
      if (list) list.innerHTML = clientRows();
    }
  });

  // ── запуск ────────────────────────────────────────────────────────────

  async function start() {
    applyTheme();
    setLang(LANG);
    enableTabDrag();
    if (!tg || !tg.initData) return fatal(t('Откройте приложение из Telegram'));
    tg.ready();
    tg.expand();
    if (has('7.7')) tg.disableVerticalSwipes();
    tg.onEvent('themeChanged', applyTheme);
    if (has('6.1')) tg.BackButton.onClick(onBack);

    try {
      await loadBoot();
    } catch (e) {
      return handleError(e);
    }
    // режим: из ссылки (?role=…), иначе роль, выбранная раньше в боте или здесь
    const want = new URLSearchParams(location.search).get('role');
    let mode = want === 'client' || (want === 'master' && S.boot.can_master) ? want : S.boot.role;
    if (!S.boot.can_master) mode = 'client';
    if (mode) await setMode(mode, { sync: mode !== S.boot.role });
    else { renderTabbar(); render({ keepScroll: false }); }

    // свежие данные, когда человек возвращается в приложение, и раз в минуту
    const refreshNow = () => { if (!stack.length) { loadBoot().then(() => refreshTab(S.tab)).catch(() => {}); } };
    document.addEventListener('visibilitychange', () => { if (!document.hidden) refreshNow(); });
    if (has('8.0')) tg.onEvent('activated', refreshNow);
    setInterval(() => { if (!document.hidden && !stack.length && !$('#q:focus')) refreshTab(S.tab); }, 60000);
  }

  start();
})();
