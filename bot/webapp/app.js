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

  // ── форматирование ────────────────────────────────────────────────────

  const WD = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс'];
  const WD_FULL = ['Понедельник', 'Вторник', 'Среда', 'Четверг', 'Пятница', 'Суббота', 'Воскресенье'];
  const WD_PLURAL = ['по понедельникам', 'по вторникам', 'по средам', 'по четвергам', 'по пятницам', 'по субботам', 'по воскресеньям'];
  const MONTHS = ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня', 'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря'];
  const MONTHS_SHORT = ['янв', 'фев', 'мар', 'апр', 'мая', 'июн', 'июл', 'авг', 'сен', 'окт', 'ноя', 'дек'];

  const pad = (n) => String(n).padStart(2, '0');
  const hm = (m) => `${pad(Math.floor(m / 60))}:${pad(m % 60)}`;
  const toDate = (iso) => new Date(iso + 'T00:00:00Z');
  const weekday = (iso) => (toDate(iso).getUTCDay() + 6) % 7;
  const dayNum = (iso) => toDate(iso).getUTCDate();
  const addDays = (iso, n) => { const d = toDate(iso); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
  const diffDays = (a, b) => Math.round((toDate(a) - toDate(b)) / 864e5);
  const money = (n) => `${Number(n).toLocaleString('ru-RU')} ₽`;

  function plural(n, one, few, many, withNum = true) {
    const m10 = n % 10, m100 = n % 100;
    const w = m10 === 1 && m100 !== 11 ? one : (m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14) ? few : many);
    return withNum ? `${n} ${w}` : w;
  }
  function dur(m) {
    const h = Math.floor(m / 60), r = m % 60;
    if (!h) return `${r} мин`;
    return r ? `${h} ч ${r} мин` : `${h} ч`;
  }
  function relDay(iso) {
    const diff = diffDays(iso, S.boot.today);
    return diff === 0 ? 'Сегодня' : diff === 1 ? 'Завтра' : diff === -1 ? 'Вчера' : null;
  }
  function dayLong(iso) {
    const rel = relDay(iso);
    const d = toDate(iso);
    const base = `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]}`;
    return rel ? `${rel}, ${base}` : `${WD_FULL[weekday(iso)]}, ${base}`;
  }
  function dayShort(iso) {
    const rel = relDay(iso);
    const d = toDate(iso);
    const base = `${d.getUTCDate()} ${MONTHS_SHORT[d.getUTCMonth()]}`;
    return rel ? `${rel}, ${base}` : `${WD[weekday(iso)]}, ${base}`;
  }
  const dm = (iso) => { const d = toDate(iso); return `${d.getUTCDate()} ${MONTHS_SHORT[d.getUTCMonth()]}`; };
  const whenShort = (iso, start) => `${relDay(iso) || dm(iso)}, ${hm(start)}`;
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
    document.documentElement.dataset.scheme = scheme;
    if (!tg) return;
    try {
      if (has('6.1')) { tg.setHeaderColor('secondary_bg_color'); tg.setBackgroundColor('secondary_bg_color'); }
      if (has('7.10')) tg.setBottomBarColor('bg_color');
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
      throw new ApiError('Нет связи с сервером. Проверьте интернет.', 0);
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new ApiError(data.error || 'Что-то пошло не так', res.status, data.code);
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

  const STATUS = {
    pending: ['Ждёт ответа', 'amber'],
    confirmed: ['Подтверждена', 'green'],
    declined: ['Отклонена', 'red'],
    cancelled: ['Отменена', 'red'],
  };
  function statusChip(b) {
    if (b.status === 'confirmed' && b.answer === 'coming') return `<span class="chip green">${icon('check', 'ic-xs')}Придёт</span>`;
    if (b.status === 'cancelled' && b.cancelled_by === 'client') return '<span class="chip red">Отменил клиент</span>';
    const [label, color] = STATUS[b.status] || [b.status, ''];
    return `<span class="chip ${color}">${label}</span>`;
  }

  // ── загрузка данных ───────────────────────────────────────────────────

  async function loadBoot() {
    S.boot = await api('/bootstrap');
    S.bootAt = Date.now();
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
    if (!quiet || !(e instanceof ApiError) || e.status !== 0) toast(e.message || 'Ошибка', 'error');
  }

  // ── каркас ────────────────────────────────────────────────────────────

  const MODES = {
    master: {
      first: 'home',
      tabs: [['home', 'calendar', 'Записи'], ['requests', 'inbox', 'Заявки'], ['clients', 'users', 'Клиенты'], ['schedule', 'clock', 'График']],
    },
    client: {
      first: 'book',
      tabs: [['book', 'calendar', 'Запись'], ['my', 'check', 'Мои записи'], ['salon', 'pin', 'Салон']],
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
    bar.style.gridTemplateColumns = `repeat(${tabs.length}, 1fr)`;
    bar.innerHTML = tabs.map(([id, ic, label]) => {
      const [n, cls] = badges[id] || [0];
      return `<button class="tab ${S.tab === id ? 'active' : ''}" data-act="tab" data-tab="${id}" aria-label="${label}">
        ${icon(ic)}${n ? `<span class="badge ${cls}">${n}</span>` : ''}<span>${label}</span>
      </button>`;
    }).join('');
  }

  const VIEWS = {
    home: viewHome, requests: viewRequests, clients: viewClients, schedule: viewSchedule,
    book: viewBook, my: viewMy, salon: viewSalon,
  };

  function render({ keepScroll = true } = {}) {
    const y = window.scrollY;
    $('#view').innerHTML = S.mode ? VIEWS[S.tab]() : viewPicker();
    if (keepScroll) window.scrollTo(0, y);
    afterRender();
    syncBackButton();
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
        <p>Приложение открывается из бота: кнопка «Приложение» рядом с полем ввода.</p>
      </div></div>`;
  }

  // ── роль: клиент или мастер ───────────────────────────────────────────

  function viewPicker() {
    const b = S.boot;
    const item = (text) => `<li>${icon('check', 'ic-xs')}<span>${text}</span></li>`;
    return `<section class="page picker">
      <div class="picker-head">
        <div class="picker-logo">${icon('spark')}</div>
        <div class="hero-kicker">${esc(b.salon.name)}</div>
        <h1 class="hero-title">Здравствуйте, ${esc(b.user.first_name)}!</h1>
        <p class="hero-sub">${b.demo ? 'Это демо онлайн-записи. Попробуйте его с двух сторон — кто вы?' : 'Выберите, в каком режиме открыть приложение.'}</p>
      </div>
      <button class="role-card press" data-act="pick-role" data-role="client">
        <span class="role-ic">${icon('user')}</span>
        <span class="role-main">
          <span class="role-title">Я клиент</span>
          <ul class="role-list">${item('Услуги, день и время — за минуту')}${item('Мои записи и отмена')}${item('Цены, адрес и график')}</ul>
        </span>
        <span class="chev">${icon('chevron')}</span>
      </button>
      <button class="role-card master press" data-act="pick-role" data-role="master">
        <span class="role-ic">${icon('briefcase')}</span>
        <span class="role-main">
          <span class="role-title">Я мастер</span>
          <ul class="role-list">${item('Заявки: подтвердить или отклонить')}${item('Расписание и свободные окна')}${item('Клиенты и рабочий график')}</ul>
        </span>
        <span class="chev">${icon('chevron')}</span>
      </button>
      <p class="picker-foot">Роль можно сменить в любой момент — кнопкой вверху экрана или командой /role в боте.</p>
    </section>`;
  }

  // шапка экрана: подпись слева, переключатель роли (и другие кнопки) справа, заголовок — во всю ширину
  function heroTop(kicker, extra = '') {
    return `<div class="hero-top"><div class="hero-kicker">${kicker}</div><div class="hero-actions">${roleSwitch()}${extra}</div></div>`;
  }

  function roleSwitch() {
    if (!S.boot.can_master) return '';
    const to = S.mode === 'master' ? 'client' : 'master';
    return `<button class="role-pill press" data-act="switch-role" data-role="${to}">
      ${icon(to === 'master' ? 'briefcase' : 'user', 'ic-sm')}${to === 'master' ? 'Я мастер' : 'Я клиент'}</button>`;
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
      ? 'Вы мастер: здесь все записи, а изменения графика видят все клиенты.'
      : 'Демо: вы видите свои тестовые записи и примеры. График — ваша личная копия, другие её не видят.';
    return `<div class="note">${icon('spark', 'ic-sm')}<div>${text}</div></div>`;
  }

  // ── экран «Записи» ────────────────────────────────────────────────────

  function greeting() {
    const h = Math.floor(nowMin() / 60);
    return h < 5 ? 'Доброй ночи' : h < 12 ? 'Доброе утро' : h < 18 ? 'Добрый день' : 'Добрый вечер';
  }

  function viewHome() {
    const st = S.boot.stats;
    const loading = !S.days.length;
    return `
      <section class="page">
        <header class="hero stack">
          ${heroTop(esc(S.boot.salon.name), `<button class="icon-btn sm press" data-act="refresh" aria-label="Обновить">${icon('refresh', 'ic-sm')}</button>`)}
          <h1 class="hero-title">${greeting()}, ${esc(S.boot.user.first_name)}</h1>
        </header>
        ${demoNote() ? `<div style="margin-bottom:12px">${demoNote()}</div>` : ''}
        <div class="stats">
          <button class="stat stat-accent press" data-act="pick-day" data-day="${S.boot.today}">
            <span class="stat-label">Сегодня</span>
            <span class="stat-value num">${st.today}</span>
            <span class="stat-sub">${plural(st.today, 'запись', 'записи', 'записей', false)}</span>
          </button>
          <div class="stat">
            <span class="stat-label">7 дней</span>
            <span class="stat-value small num">${money(st.week_revenue)}</span>
            <span class="stat-sub">${plural(st.week, 'запись', 'записи', 'записей')}</span>
          </div>
          <button class="stat press ${st.pending ? 'stat-warn' : ''}" data-act="tab" data-tab="requests">
            <span class="stat-label">Заявки</span>
            <span class="stat-value num">${st.pending}</span>
            <span class="stat-sub">${st.pending ? 'ждут ответа' : 'всё разобрано'}</span>
          </button>
        </div>
        <div class="strip" id="strip">${loading ? skeletonStrip() : S.days.map(dayChip).join('')}</div>
        <div id="day">${loading ? skeletonDay() : viewDay()}</div>
      </section>
      <button class="fab" data-act="new-booking">${icon('plus')}<span>Запись</span></button>`;
  }

  const skeletonStrip = () => Array.from({ length: 7 }, () => '<div class="dchip sk" style="box-shadow:none"></div>').join('');
  const skeletonDay = () => `<div class="dayhead"><div class="sk" style="width:180px;height:24px"></div></div>
    <div class="timeline">${[78, 56, 78].map((h) => `<div class="sk" style="height:${h}px;margin-left:54px"></div>`).join('')}</div>`;

  function dayChip(d) {
    const n = d.bookings.length;
    const dots = Array.from({ length: Math.min(n, 3) }, () => '<i></i>').join('') + (d.blocked.length && !n ? '<i class="warn"></i>' : '');
    const cls = [d.day === S.day ? 'sel' : '', d.day_off ? 'off' : '', d.weekend && !d.day_off ? 'weekend' : ''].join(' ');
    const rel = relDay(d.day);
    return `<button class="dchip ${cls}" data-act="pick-day" data-day="${d.day}">
      <span class="dchip-wd">${rel === 'Сегодня' ? 'сег' : WD[weekday(d.day)]}</span>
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
    if (d.hours) sub = `${hm(d.hours[0])}–${hm(d.hours[1])} · ${plural(n, 'запись', 'записи', 'записей')}${n ? ' · ' + money(d.revenue) : ''}`;
    else sub = d.day_off ? 'День закрыт для записи' : 'Выходной по графику';
    const head = `<div class="dayhead">
        <div><h2>${dayLong(d.day)}</h2><p>${sub}</p></div>
        <button class="pill-btn press" data-act="edit-day" data-day="${d.day}">${icon('sliders', 'ic-sm')}Часы</button>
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
          ? emptyState('lock', 'День закрыт', 'Клиенты не видят этот день при записи.', `<button class="btn soft press" data-act="day-open" data-day="${d.day}">Открыть для записи</button>`, 'gray')
          : emptyState('moon', 'Выходной', `${WD_FULL[weekday(d.day)]} — выходной по графику. Можно сделать рабочим днём.`, `<button class="btn soft press" data-act="edit-day" data-day="${d.day}">Настроить день</button>`, 'gray'));
      }
      return head + emptyState('check', 'Рабочий день закончился', 'Свободного времени на сегодня больше нет.', '', 'green');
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
        <span>Свободно до ${hm(it.e)}</span>
        <span class="free-dur">${dur(it.e - it.s)}</span>
      </button>`;
    }
    if (it.kind === 'closed') {
      return `<button class="closed press" data-act="edit-day" data-day="${d.day}">${icon('lock', 'ic-sm')}Закрыто ${hm(it.s)}–${hm(it.e)}</button>`;
    }
    if (it.kind === 'break') {
      return `<button class="closed brk press" data-act="goto-tab" data-tab="schedule">${icon('coffee', 'ic-sm')}Перерыв ${hm(it.s)}–${hm(it.e)}</button>`;
    }
    const who = S.boot.demo && !S.boot.is_admin ? 'запись другого тестера' : 'занято';
    return `<div class="busy">${icon('user', 'ic-sm')}${hm(it.s)}–${hm(it.e)} · ${who}</div>`;
  }

  function bookingCard(b) {
    const tags = [statusChip(b)];
    if (b.sample) tags.push('<span class="chip">пример</span>');
    if (b.manual) tags.push('<span class="chip accent">добавлена вами</span>');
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
    const head = `<header class="hero stack">${heroTop('Кабинет мастера')}
        <h1 class="hero-title">Заявки</h1>
        <p class="hero-sub">${list && list.length ? 'Подтвердите или отклоните — клиент сразу получит уведомление в Telegram.' : 'Новые записи от клиентов появятся здесь.'}</p>
      </header>`;
    if (list == null) return `<section class="page">${head}${[1, 2].map(() => '<div class="sk" style="height:150px;margin-bottom:10px"></div>').join('')}</section>`;
    if (!list.length) {
      return `<section class="page">${head}${emptyState('party', 'Все заявки разобраны', 'Когда клиент запишется, заявка придёт сюда и сообщением в бот.', '', 'green')}</section>`;
    }
    return `<section class="page">${head}${list.map(requestCard).join('')}</section>`;
  }

  function requestCard(b) {
    const d = toDate(b.day);
    const rel = relDay(b.day);
    const when = rel || `${WD[weekday(b.day)]}, ${d.getUTCDate()} ${MONTHS_SHORT[d.getUTCMonth()]}`;
    const actions = b.can_manage
      ? `<div class="btn-row">
          <button class="btn sm danger" data-act="decline" data-id="${b.id}">${icon('x', 'ic-sm')}Отклонить</button>
          <button class="btn sm success" data-act="confirm" data-id="${b.id}">${icon('check', 'ic-sm')}Подтвердить</button>
        </div>`
      : '<div class="note">' + icon('info', 'ic-sm') + '<div>Это пример заявки для демо — им управлять нельзя.</div></div>';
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
    const head = `<header class="hero stack">${heroTop('Кабинет мастера')}
        <h1 class="hero-title">Клиенты</h1>
        <p class="hero-sub">${list ? (list.length ? `${plural(list.length, 'клиент', 'клиента', 'клиентов')} · контакты и история визитов` : 'Пока никого') : 'Загружаю…'}</p>
      </header>`;
    if (list == null) return `<section class="page">${head}<div class="sk" style="height:300px"></div></section>`;
    if (!list.length) {
      return `<section class="page">${head}${emptyState('users', 'Клиентов пока нет', 'Каждый, кто запишется через бота или кого вы добавите вручную, появится здесь.')}</section>`;
    }
    return `<section class="page">${head}
      <div class="search"><label>${icon('search', 'ic-sm')}<input id="q" type="search" placeholder="Имя или телефон" value="${esc(S.query)}" autocomplete="off" enterkeyhint="search"></label></div>
      <div id="client-list">${clientRows()}</div>
    </section>`;
  }

  function clientRows() {
    const q = S.query.trim().toLowerCase();
    const qd = q.replace(/\D/g, '');
    const list = S.clients.filter((c) => !q || c.name.toLowerCase().includes(q) || (qd && c.phone.replace(/\D/g, '').includes(qd)));
    if (!list.length) return emptyState('search', 'Никого не нашёл', 'Попробуйте часть имени или последние цифры телефона.', '', 'gray');
    return `<div class="group">${list.map((c) => {
      const next = c.next ? `<span class="chip accent">${whenShort(c.next.day, c.next.start)}</span>` : `<span class="chev">${icon('chevron', 'ic-sm')}</span>`;
      const sub = [c.sample ? '' : c.phone, c.visits ? plural(c.visits, 'визит', 'визита', 'визитов') : 'нет визитов'].filter(Boolean).join(' · ');
      return `<button class="row press" data-act="open-client" data-key="${esc(c.key)}">
        ${avatar(c.name)}
        <div class="row-main"><div class="row-title">${esc(c.name)}${c.sample ? ' <span class="chip">пример</span>' : ''}</div><div class="row-sub">${esc(sub)}</div></div>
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
    const head = `<header class="hero stack">${heroTop('Кабинет мастера')}
        <h1 class="hero-title">График</h1>
        <p class="hero-sub">Клиенты видят только рабочее и незакрытое время. Изменения действуют сразу.</p>
      </header>`;
    if (!sc) return `<section class="page">${head}<div class="sk" style="height:380px"></div></section>`;

    const sandbox = sc.sandbox ? `<div class="note" style="margin-bottom:4px">${icon('spark', 'ic-sm')}<div>
        Демо: это ваша копия графика — изменения видите только вы. Запишитесь в боте как клиент и проверьте, что закрытое время пропало.
        <div class="note-action"><button class="btn sm soft press" style="width:auto" data-act="sched-reset">${icon('refresh', 'ic-sm')}Вернуть исходный график</button></div>
      </div></div>` : '';

    const weekly = sc.weekly.map((h, wd) => {
      const controls = h
        ? `<div class="wk-times">
            <span class="sel-wrap"><select data-change="wk-open" data-wd="${wd}" aria-label="Начало">${timeOptions(300, h[1] - 60, h[0])}</select></span>
            <span class="dash">–</span>
            <span class="sel-wrap"><select data-change="wk-close" data-wd="${wd}" aria-label="Конец">${timeOptions(h[0] + 60, 1440, h[1])}</select></span>
          </div>`
        : '<span class="wk-off">Выходной</span>';
      const breaks = h ? (sc.breaks[wd] || []).map(([s, e]) => `<button class="brk-chip press" data-act="brk-remove" data-wd="${wd}" data-s="${s}" data-e="${e}" aria-label="Убрать перерыв ${hm(s)}–${hm(e)}">
          ${icon('coffee', 'ic-xs')}<span class="num">${hm(s)}–${hm(e)}</span>${icon('x', 'ic-xs x')}</button>`).join('') : '';
      const add = h && breakStarts(wd).length && (sc.breaks[wd] || []).length < 6
        ? `<button class="brk-add press" data-act="brk-new" data-wd="${wd}">${icon('plus', 'ic-xs')}Перерыв</button>` : '';
      return `<div class="wk-item"><div class="wk-row">
        <div class="wk-name ${h ? '' : 'off'}">${WD_FULL[wd]}</div>
        ${controls}
        <label class="switch" aria-label="Рабочий день"><input type="checkbox" data-change="wk-toggle" data-wd="${wd}" ${h ? 'checked' : ''}><span></span></label>
      </div>${h ? `<div class="wk-breaks">${breaks}${add}</div>` : ''}</div>`;
    }).join('');

    return `<section class="page">${head}${sandbox}
      <div class="sec-title">Рабочие часы и перерывы</div>
      <div class="group">${weekly}</div>
      <p class="sec-note">${icon('coffee', 'ic-xs')}В перерыв клиенты не могут записаться. Он повторяется каждую неделю; нажмите на перерыв, чтобы убрать его.</p>
      <div class="sec-title">Закрыть дни и часы <span class="hint">нажмите на дату</span></div>
      <div class="card cal">${calendar(sc.days)}</div>
      <div class="legend">
        <span><i style="background:var(--red-soft);box-shadow:inset 0 0 0 1.5px var(--red)"></i>закрыт</span>
        <span><i style="background:var(--amber);border-radius:50%"></i>закрыты часы</span>
        <span><i style="background:var(--accent);border-radius:50%"></i>есть записи</span>
        <span><i style="border:1px dashed var(--hint)"></i>выходной</span>
      </div>
    </section>`;
  }

  function calendar(days) {
    const cells = WD.map((w) => `<div class="cal-wd">${w}</div>`);
    const lead = weekday(days[0].day);
    for (let i = 0; i < lead; i++) cells.push('<div class="cal-cell blank"></div>');
    let prevMonth = null;
    for (const d of days) {
      const dt = toDate(d.day);
      const kind = d.day_off ? 'off' : d.weekend ? 'weekend' : '';
      const marks = (d.bookings ? '<i></i>' : '') + (d.blocked.length && !d.day_off && !d.weekend ? '<i class="warn"></i>' : '');
      const month = prevMonth !== null && dt.getUTCMonth() !== prevMonth ? `<span class="cal-month">${MONTHS_SHORT[dt.getUTCMonth()]}</span>` : '';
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
      <div class="sheet-head"><h2 class="sheet-title">${title}</h2><button class="sheet-close" data-act="close-sheet" aria-label="Закрыть">${icon('x')}</button></div>
      <div class="sheet-body">${body}</div>
      <div class="sheet-foot">${foot}</div>`;
    $('#sheets').append(backdrop, el);
    const sheet = {
      el, backdrop, onClose,
      set(part, html) { $(`.sheet-${part}`, el).innerHTML = html; },
      close: () => closeSheet(sheet),
    };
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
    setTimeout(() => { sheet.el.remove(); sheet.backdrop.remove(); }, 320);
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
      <a class="cbtn press ${c.phone ? '' : 'disabled'}" href="${c.phone ? phoneHref(c.phone) : '#'}">${icon('phone')}Позвонить</a>
      <button class="cbtn press ${tgLink ? '' : 'disabled'}" data-act="open-tg" data-url="${esc(tgLink)}">${icon('send')}Написать</button>
      <button class="cbtn press ${c.phone ? '' : 'disabled'}" data-act="copy" data-text="${esc(c.phone)}">${icon('copy')}Номер</button>
    </div>`;
  }

  function openBooking(id) {
    const b = S.bookings.get(id);
    if (!b) return;
    haptic.tap();
    const future = b.day > S.boot.today || (b.day === S.boot.today && b.end > nowMin());
    const notes = [];
    if (b.sample) notes.push('Это пример записи для демо — управлять им нельзя.');
    if (b.answer === 'coming') notes.push('Клиент ответил на напоминание: «Приду».');
    if (b.manual) notes.push('Вы добавили эту запись сами — клиенту бот ничего не присылает.');
    else if (b.telegram && !b.sample) notes.push('Клиент записался через бота — о решении ему придёт сообщение.');

    const body = `
      <div class="profile">${avatar(b.name, 'lg')}<div><div class="profile-name">${esc(b.name)}</div>
        <div class="profile-sub">${esc(b.phone || 'без телефона')}${b.username ? ' · @' + esc(b.username) : ''}</div></div></div>
      ${b.sample ? '' : contactButtons(b)}
      <div class="group">
        ${infoRow('calendar', 'Когда', `${dayLong(b.day)}<br>${hm(b.start)}–${hm(b.end)}`)}
        ${infoRow('scissors', 'Услуги', esc(b.title))}
        ${infoRow('wallet', 'Стоимость', `${money(b.price)} · ${dur(b.duration)}`)}
        ${infoRow('info', 'Статус', statusChip(b))}
      </div>
      ${notes.map((n) => `<div class="note" style="margin-top:10px">${icon('info', 'ic-sm')}<div>${n}</div></div>`).join('')}`;

    let foot = '';
    if (b.can_manage && b.status === 'pending') {
      foot = `<div class="btn-row">
        <button class="btn danger" data-act="decline" data-id="${b.id}">Отклонить</button>
        <button class="btn success" data-act="confirm" data-id="${b.id}">${icon('check', 'ic-sm')}Подтвердить</button></div>`;
    } else if (b.can_manage && b.status === 'confirmed' && future) {
      foot = `<button class="btn danger" data-act="cancel" data-id="${b.id}">Отменить запись</button>`;
    }
    openSheet({ title: `Запись #${b.id}`, body, foot });
  }

  function infoRow(ic, label, value) {
    return `<div class="row icon-left"><span class="row-ic">${icon(ic, 'ic-sm')}</span>
      <div class="row-main"><div class="row-sub" style="margin:0">${label}</div><div class="row-title" style="font-weight:600">${value}</div></div></div>`;
  }

  async function bookingAction(id, action, btn) {
    const b = S.bookings.get(id);
    const questions = {
      decline: 'Отклонить заявку? Клиент получит уведомление и сможет выбрать другое время.',
      cancel: 'Отменить запись? Время освободится, клиент получит уведомление.',
    };
    if (questions[action] && !(await confirmDialog(questions[action]))) return;
    if (btn) btn.classList.add('loading');
    try {
      const data = await api(`/bookings/${id}/${action}`, { method: 'POST' });
      remember([data.booking]);
      S.boot.stats = data.stats;
      haptic.ok();
      toast({ confirm: 'Запись подтверждена', decline: 'Заявка отклонена', cancel: 'Запись отменена' }[action]);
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
        <div class="profile-sub">${esc(c.phone || 'без телефона')}${c.username ? ' · @' + esc(c.username) : ''}</div></div></div>
      ${c.sample ? '' : contactButtons(c)}
      <div class="tiles">
        <div class="tile"><b class="num">${c.visits}</b><span>${plural(c.visits, 'визит', 'визита', 'визитов', false)}</span></div>
        <div class="tile"><b class="num">${money(c.spent)}</b><span>сумма</span></div>
        <div class="tile"><b>${c.next ? relDay(c.next.day) || dm(c.next.day) : c.last ? dm(c.last) : '—'}</b><span>${c.next ? `визит в ${hm(c.next.start)}` : 'последний визит'}</span></div>
      </div>
      <div class="sec-title">История</div>
      <div class="group">${history}</div>`;
    const foot = c.sample ? '' : `<button class="btn primary" data-act="rebook" data-key="${esc(c.key)}">${icon('plus', 'ic-sm')}Записать снова</button>`;
    openSheet({ title: 'Клиент', body, foot });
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
    if (!d) return emptyState('calendar', 'Дата вне графика', 'Можно настроить ближайшие две недели.', '', 'gray');
    const wd = weekday(day);
    if (d.weekend) {
      return emptyState('moon', 'Выходной по графику', `${WD_FULL[wd]} у вас нерабочий день. Включите, если работаете ${WD_PLURAL[wd]}.`,
        `<button class="btn primary press" data-act="wk-enable" data-wd="${wd}">Работать ${WD_PLURAL[wd]}</button>`, 'gray');
    }
    const open = !d.day_off;
    const hoursText = `${hm(d.hours[0])}–${hm(d.hours[1])}`;
    let html = `<div class="group"><div class="row">
        <div class="row-main"><div class="row-title">Принимать записи</div>
        <div class="row-sub">${open ? hoursText : 'Клиенты не видят этот день'}${d.bookings ? ' · ' + plural(d.bookings, 'запись', 'записи', 'записей') : ''}</div></div>
        <label class="switch"><input type="checkbox" data-change="day-open" data-day="${day}" ${open ? 'checked' : ''}><span></span></label>
      </div></div>`;
    if (open) {
      html += `<div class="sec-title">Закрыть часы <span class="hint">нажмите на час</span></div>
        ${d.breaks.length ? `<div class="note note-warn" style="margin-bottom:10px">${icon('coffee', 'ic-sm')}<div>${d.breaks.length === 1 ? 'Перерыв' : 'Перерывы'} по графику: <b class="num">${d.breaks.map(([s, e]) => `${hm(s)}–${hm(e)}`).join(', ')}</b>. Меняются во вкладке «График».</div></div>` : ''}
        <div class="hours-grid">${d.chunks.map((m) => {
          if (d.break_chunks.includes(m)) {
            return `<button class="hour brk" data-act="brk-hour" aria-label="${hm(m)} — перерыв">${icon('coffee', 'ic-xs')}<span>${hm(m)}</span></button>`;
          }
          const closed = d.blocked.includes(m), booked = d.booked.includes(m);
          return `<button class="hour ${closed ? 'closed' : ''}" data-act="toggle-hour" data-day="${day}" data-start="${m}" aria-pressed="${closed}">
            ${closed ? icon('lock', 'ic-xs') : ''}<span>${hm(m)}</span>${booked ? '<i class="booked-dot"></i>' : ''}</button>`;
        }).join('')}</div>
        <div class="legend"><span><i style="background:var(--red)"></i>закрыто для записи</span>${d.break_chunks.length ? '<span><i style="background:var(--amber-soft);box-shadow:inset 0 0 0 1.5px var(--amber)"></i>перерыв</span>' : ''}<span><i style="background:var(--accent);border-radius:50%"></i>есть запись — она останется в силе</span></div>`;
    }
    if (d.day_off && d.bookings) {
      html += `<div class="note note-warn" style="margin-top:12px">${icon('info', 'ic-sm')}<div>На этот день уже есть записи — закрытие их не отменяет.</div></div>`;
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
    const working = S.schedule.weekly.map((x, i) => (x ? WD[i] : null)).filter(Boolean);
    const body = `
      <p class="hero-sub" style="margin:0 4px 12px">${WD_FULL[wd]}: работаете ${hm(h[0])}–${hm(h[1])}. На время перерыва клиенты не смогут записаться — например, обед.</p>
      <div class="group">
        <div class="row"><div class="row-main"><div class="row-title">Начало</div></div>
          <span class="sel-wrap"><select id="brk-s" data-change="brk-s" data-wd="${wd}" aria-label="Начало перерыва">${starts.map((m) => `<option value="${m}" ${m === start ? 'selected' : ''}>${hm(m)}</option>`).join('')}</select></span></div>
        <div class="row"><div class="row-main"><div class="row-title">Конец</div></div>
          <span class="sel-wrap"><select id="brk-e" data-change="brk-e" aria-label="Конец перерыва"></select></span></div>
      </div>
      ${working.length > 1 ? `<div class="group" style="margin-top:12px"><div class="row">
        <div class="row-main"><div class="row-title">Во все рабочие дни</div><div class="row-sub">${working.join(', ')}</div></div>
        <label class="switch"><input type="checkbox" id="brk-all"><span></span></label></div></div>` : ''}`;
    const sheet = openSheet({ title: 'Новый перерыв', body, foot: `<button class="btn primary" id="brk-save" data-act="brk-save" data-wd="${wd}">Добавить</button>` });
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
    $('#brk-save').textContent = `Добавить перерыв ${hm(s)}–${hm(e)}`;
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
      toast(all ? `Перерыв ${hm(start)}–${hm(end)} — во все рабочие дни` : `Перерыв ${hm(start)}–${hm(end)} добавлен`);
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
    if (!(await confirmDialog(`Убрать перерыв ${hm(start)}–${hm(end)} (${WD_FULL[wd].toLowerCase()})? Это время снова станет доступно для записи.`))) return;
    scheduleCall('/schedule/breaks/remove', { wd, start, end }, { method: 'POST', okText: 'Перерыв убран' });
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
      <div class="sec-title">Услуги</div>
      <div class="svc-list" id="nb-svc">${nbServices()}</div>
      <div class="sec-title">День</div>
      <div class="strip" id="nb-days" style="margin-top:0">${days.map((d) => `<button class="dchip sm ${d === nb.day ? 'sel' : ''} ${closedDays.has(d) ? 'weekend' : ''}" data-act="nb-day" data-day="${d}">
          <span class="dchip-wd">${relDay(d) === 'Сегодня' ? 'сег' : WD[weekday(d)]}</span><span class="dchip-num num">${dayNum(d)}</span></button>`).join('')}</div>
      <div class="sec-title">Время <span class="hint" id="nb-dur"></span></div>
      <div id="nb-times"></div>
      <div class="sec-title">Клиент</div>
      <div class="group fields">
        <input class="field" id="nb-name" placeholder="Имя" autocomplete="off" value="${esc(pre.name || '')}" maxlength="60">
        <input class="field" id="nb-phone" type="tel" inputmode="tel" placeholder="Телефон (необязательно)" value="${esc(pre.phone || '')}" maxlength="25">
      </div>
      <p class="hero-sub" style="font-size:13px;margin:8px 4px 0">Запись сразу станет подтверждённой, а это время пропадёт у клиентов в боте.</p>`;
    const sheet = openSheet({ title: 'Новая запись', body, foot: '<button class="btn primary" data-act="nb-save" id="nb-save" disabled>Записать</button>' });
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
    const t = nbTotals();
    $('#nb-dur').textContent = t.n ? `визит ${dur(t.duration)}` : '';
    if (!t.n) box.innerHTML = '<div class="muted-box">Сначала отметьте услуги — покажу свободное время под их длительность</div>';
    else if (nb.loading && !nb.slots) box.innerHTML = '<div class="times">' + Array.from({ length: 8 }, () => '<div class="sk" style="height:44px"></div>').join('') + '</div>';
    else if (!nb.slots || !nb.slots.length) box.innerHTML = '<div class="muted-box">На этот день свободного времени нет — выберите другой день</div>';
    else {
      box.innerHTML = '<div class="times">' + nb.slots.map((m) => `<button class="time ${m === nb.start ? 'sel' : ''}" data-act="nb-time" data-start="${m}">${hm(m)}</button>`).join('') + '</div>';
    }
    nbUpdateFoot();
  }

  function nbUpdateFoot() {
    const btn = $('#nb-save');
    if (!btn || !S.nb) return;
    const t = nbTotals();
    const name = ($('#nb-name') || {}).value || '';
    const ok = t.n && S.nb.start != null && S.nb.slots && S.nb.slots.includes(S.nb.start) && name.trim().length >= 2;
    btn.disabled = !ok;
    btn.innerHTML = t.n && S.nb.start != null ? `Записать на ${hm(S.nb.start)} · ${money(t.price)}` : 'Записать';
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
      toast('Запись добавлена');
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
      Демо: запишитесь, а потом нажмите «Я мастер» вверху — увидите свою заявку в кабинете мастера.</div></div>`;
  }

  // ── «Запись»: шаг 1 — услуги ──────────────────────────────────────────

  function viewBook() {
    return C.step === 'time' && C.services.size ? viewBookTime() : viewBookServices();
  }

  function viewBookServices() {
    const t = clTotals();
    return `<section class="page">
        <header class="hero stack">
          ${heroTop(`Здравствуйте, ${esc(S.boot.user.first_name)}`)}
          <h1 class="hero-title">Запись к мастеру</h1>
          <p class="hero-sub">Отметьте услуги — можно несколько. Подберу свободное время под весь визит.</p>
        </header>
        ${clientNote()}
        <div class="steps"><span class="on">Услуги</span><i></i><span>Время</span><i></i><span>Контакты</span></div>
        <div class="svc-list" id="cl-svc">${S.boot.services.map(clServiceCard).join('')}</div>
      </section>
      <div class="cta-bar ${t.n ? 'show' : ''}" id="cl-cta">${clCta()}</div>`;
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
    const t = clTotals();
    if (!t.n) return '';
    return `<button class="btn primary cta" data-act="cl-next">
        <span>Выбрать время</span>
        <span class="cta-sum">${plural(t.n, 'услуга', 'услуги', 'услуг')} · ${dur(t.duration)} · ${money(t.price)}</span>
      </button>`;
  }

  function clToggleService(el) {
    const s = S.boot.services.find((x) => x.id === el.dataset.id);
    if (!s) return;
    if (C.services.has(s.id)) {
      C.services.delete(s.id);
    } else {
      const t = clTotals();
      if (S.boot.longest_day && t.duration + s.duration > S.boot.longest_day) {
        haptic.warn();
        return toast('Столько услуг не поместится в один визит', 'error');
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
    const t = clTotals();
    const sl = C.slots;
    const head = `<header class="hero hero-step">
        <button class="icon-btn press" data-act="cl-back" aria-label="Назад">${icon('back')}</button>
        <div><div class="hero-kicker">Шаг 2 из 3</div><h1 class="hero-title">День и время</h1></div>
      </header>
      <button class="picked press" data-act="cl-back">
        <div class="picked-main"><div class="picked-title">${esc(t.title)}</div><div class="picked-sub">${dur(t.duration)} · ${money(t.price)}</div></div>
        <span class="picked-edit">Изменить</span>
      </button>`;
    if (!sl) {
      return `<section class="page">${head}<div class="strip">${skeletonStrip()}</div>
        <div class="times" style="margin-top:22px">${Array.from({ length: 8 }, () => '<div class="sk" style="height:44px"></div>').join('')}</div></section>`;
    }
    const open = sl.days.filter((d) => d.starts.length);
    if (!open.length) {
      return `<section class="page">${head}${emptyState('calendar', 'Свободного времени нет',
        'На ближайшие две недели под этот визит всё занято. Попробуйте выбрать меньше услуг или напишите мастеру.',
        '<button class="btn soft press" data-act="cl-back">Изменить услуги</button>', 'gray')}</section>`;
    }
    const day = sl.days.find((d) => d.day === C.day) || open[0];
    return `<section class="page">${head}
        <div class="strip" id="strip">${sl.days.map(clDayChip).join('')}</div>
        <div id="cl-day">${clDayTimes(day, t)}</div>
      </section>`;
  }

  function clDayChip(d) {
    const n = d.starts.length;
    const dots = n ? Array.from({ length: n >= 8 ? 3 : n >= 4 ? 2 : 1 }, () => '<i></i>').join('') : '';
    const cls = [d.day === C.day ? 'sel' : '', n ? '' : 'disabled', d.off ? 'weekend' : ''].join(' ');
    return `<button class="dchip ${cls}" data-act="cl-day" data-day="${d.day}">
        <span class="dchip-wd">${relDay(d.day) === 'Сегодня' ? 'сег' : WD[weekday(d.day)]}</span>
        <span class="dchip-num num">${dayNum(d.day)}</span>
        <span class="dchip-dots">${dots}</span>
      </button>`;
  }

  function clDayTimes(d, t = clTotals()) {
    const groups = [['Утро', 0, 720], ['День', 720, 1020], ['Вечер', 1020, 1440]];
    const blocks = groups.map(([label, a, b]) => {
      const list = d.starts.filter((m) => m >= a && m < b);
      if (!list.length) return '';
      return `<div class="tgroup"><div class="tgroup-label">${label}</div><div class="times">${list.map((m) =>
        `<button class="time press" data-act="cl-time" data-start="${m}">${hm(m)}</button>`).join('')}</div></div>`;
    }).join('');
    return `<div class="dayhead"><div><h2>${dayLong(d.day)}</h2>
        <p>${plural(d.starts.length, 'вариант', 'варианта', 'вариантов')} начала · визит ${dur(t.duration)}</p></div></div>${blocks}`;
  }

  // ── шаг 3 — подтверждение ─────────────────────────────────────────────

  function openClientConfirm(start) {
    haptic.tap();
    C.start = start;
    const t = clTotals();
    const p = S.boot.profile || {};
    const d = toDate(C.day);
    const body = `
      <div class="ticket">
        <div class="ticket-date"><b class="num">${d.getUTCDate()}</b><span>${MONTHS_SHORT[d.getUTCMonth()]}</span></div>
        <div><div class="ticket-when">${dayLong(C.day)}</div><div class="ticket-time">${hm(start)}–${hm(start + t.duration)}</div></div>
      </div>
      <div class="group">
        ${infoRow('scissors', 'Услуги', esc(t.title))}
        ${infoRow('wallet', 'Стоимость', `${money(t.price)} · ${dur(t.duration)}`)}
        ${infoRow('pin', 'Адрес', esc(S.boot.salon.address))}
      </div>
      <div class="sec-title">Ваши контакты</div>
      <div class="group fields">
        <input class="field" id="cl-name" placeholder="Имя" autocomplete="given-name" maxlength="40" value="${esc(p.name || S.boot.user.first_name || '')}">
        <input class="field" id="cl-phone" type="tel" inputmode="tel" autocomplete="tel" maxlength="25" placeholder="Телефон, например +7 900 123-45-67" value="${esc(p.phone || '')}">
      </div>
      <p class="fine">Мастер подтвердит запись — уведомление придёт в чат с ботом. За сутки до визита бот напомнит о записи.</p>`;
    const sheet = openSheet({
      title: 'Шаг 3 из 3 · Подтверждение',
      body,
      foot: `<button class="btn primary" id="cl-send" data-act="cl-send">Записаться на ${hm(start)} · ${money(t.price)}</button>`,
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
        <h3>Заявка отправлена</h3>
        <p>Мастер подтвердит запись — пришлю уведомление в чат с ботом.</p>
      </div>
      <div class="group">
        ${infoRow('calendar', 'Когда', `${dayLong(b.day)}, ${hm(b.start)}–${hm(b.end)}`)}
        ${infoRow('scissors', 'Услуги', esc(b.title))}
        ${infoRow('wallet', 'Стоимость', money(b.price))}
      </div>`;
    openSheet({
      title: '',
      body,
      foot: `<div class="btn-row"><button class="btn soft" data-act="close-sheet">Готово</button>
        <button class="btn primary" data-act="goto-tab" data-tab="my">Мои записи</button></div>`,
    });
  }

  // ── «Мои записи» ──────────────────────────────────────────────────────

  const CLIENT_STATUS = {
    pending: ['Ждёт подтверждения', 'amber'],
    confirmed: ['Подтверждена', 'green'],
    declined: ['Мастер не сможет', 'red'],
    cancelled: ['Отменена', 'red'],
  };
  function clientStatus(b) {
    if (b.status === 'confirmed' && b.answer === 'coming') return `<span class="chip green">${icon('check', 'ic-xs')}Вы придёте</span>`;
    if (b.status === 'cancelled') return `<span class="chip red">${b.cancelled_by === 'master' ? 'Отменил мастер' : 'Вы отменили'}</span>`;
    const [label, color] = CLIENT_STATUS[b.status] || [b.status, ''];
    return `<span class="chip ${color}">${label}</span>`;
  }

  function viewMy() {
    const m = S.my;
    const head = `<header class="hero stack">${heroTop(esc(S.boot.salon.name))}
        <h1 class="hero-title">Мои записи</h1>
        <p class="hero-sub">${m && m.upcoming.length ? 'Мастер подтвердит заявку — пришлю уведомление в чат с ботом.' : 'Здесь будут ваши визиты и их статус.'}</p>
      </header>`;
    if (!m) return `<section class="page">${head}${[1, 2].map(() => '<div class="sk" style="height:150px;margin-bottom:10px"></div>').join('')}</section>`;
    const bookBtn = '<button class="btn primary press" data-act="goto-tab" data-tab="book">Записаться</button>';
    if (!m.upcoming.length && !m.history.length) {
      return `<section class="page">${head}${emptyState('calendar', 'Записей пока нет', 'Выберите услуги, день и свободное время — это займёт минуту.', bookBtn)}</section>`;
    }
    const upcoming = m.upcoming.length
      ? m.upcoming.map(myCard).join('')
      : `<div class="card">${emptyState('calendar', 'Предстоящих визитов нет', 'Запишитесь снова — мастер будет рад.', bookBtn)}</div>`;
    const history = m.history.length ? `<div class="sec-title">История</div><div class="group">${m.history.map((b) => `
        <div class="row">
          <div class="row-main"><div class="row-title">${dayShort(b.day)}, ${hm(b.start)}</div><div class="row-sub">${esc(b.title)}</div></div>
          ${clientStatus(b)}
          <button class="mini-btn press" data-act="cl-repeat" data-id="${b.id}" aria-label="Записаться снова">${icon('repeat', 'ic-sm')}</button>
        </div>`).join('')}</div>` : '';
    return `<section class="page">${head}${upcoming}${history}</section>`;
  }

  function myCard(b) {
    const d = toDate(b.day);
    const hint = b.status === 'pending'
      ? 'Мастер ещё не ответил — как только подтвердит, придёт сообщение в чат.'
      : 'Запись подтверждена. За сутки бот напомнит о визите.';
    return `<article class="card my" id="my-${b.id}">
        <div class="my-top">
          <div class="my-date ${b.status}"><b class="num">${d.getUTCDate()}</b><span>${MONTHS_SHORT[d.getUTCMonth()]}</span></div>
          <div class="my-main">
            <div class="my-when">${relDay(b.day) || WD_FULL[weekday(b.day)]}, ${hm(b.start)}–${hm(b.end)}</div>
            <div class="my-title">${esc(b.title)}</div>
            <div class="my-meta"><b>${money(b.price)}</b>${clientStatus(b)}</div>
          </div>
        </div>
        <div class="my-hint">${icon(b.status === 'pending' ? 'clock' : 'check', 'ic-xs')}<span>${hint}</span></div>
        <div class="btn-row">
          <button class="btn sm soft" data-act="cl-route">${icon('route', 'ic-sm')}Маршрут</button>
          <button class="btn sm danger" data-act="cl-cancel" data-id="${b.id}">Отменить</button>
        </div>
      </article>`;
  }

  async function clCancel(id, btn) {
    const b = S.my && S.my.upcoming.find((x) => x.id === id);
    const when = b ? `${dayShort(b.day).toLowerCase()} в ${hm(b.start)}` : '';
    if (!(await confirmDialog(`Отменить запись${when ? ' на ' + when : ''}? Мастер получит уведомление, время освободится.`))) return;
    btn.classList.add('loading');
    try {
      await api(`/client/bookings/${id}/cancel`, { method: 'POST' });
      haptic.ok();
      toast('Запись отменена');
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
        <header class="hero stack">${heroTop(`Мастер ${esc(s.master)}`)}
          <h1 class="hero-title">${esc(s.name)}</h1>
          <p class="hero-sub">${esc(s.tagline.charAt(0).toUpperCase() + s.tagline.slice(1))}</p>
        </header>
        <div class="contacts">
          <a class="cbtn press" href="${phoneHref(s.phone)}">${icon('phone')}Позвонить</a>
          <button class="cbtn press" data-act="cl-route">${icon('route')}Маршрут</button>
          <button class="cbtn press ${tgUrl ? '' : 'disabled'}" data-act="open-tg" data-url="${esc(tgUrl)}">${icon('send')}Написать</button>
        </div>
        <div class="group">
          ${infoRow('pin', 'Адрес', `${esc(s.address)}${s.directions ? `<div class="row-note">${esc(s.directions)}</div>` : ''}`)}
          ${infoRow('phone', 'Телефон', esc(s.phone))}
          ${s.instagram ? `<button class="row icon-left press" data-act="open-link" data-url="https://instagram.com/${esc(s.instagram)}"><span class="row-ic">${icon('insta', 'ic-sm')}</span>
            <div class="row-main"><div class="row-sub" style="margin:0">Instagram</div><div class="row-title" style="font-weight:600">@${esc(s.instagram)}</div></div></button>` : ''}
        </div>
        <div class="sec-title">График работы</div>
        <div class="group">${s.schedule.map((line) => {
          const [days, rest] = line.split(': ');
          const [, hours, brk] = rest.match(/^(.*?)(?:, (перерывы? .*))?$/);
          return `<div class="row"><div class="row-main"><div class="row-title">${esc(days)}</div>${brk ? `<div class="row-note">${esc(brk[0].toUpperCase() + brk.slice(1))}</div>` : ''}</div>
            <span class="row-value ${hours === 'выходной' ? '' : 'strong'} num">${esc(hours)}</span></div>`;
        }).join('')}</div>
        <div class="sec-title">Услуги и цены <span class="hint">нажмите, чтобы записаться</span></div>
        <div class="group">${services}</div>
      </section>`;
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
      try { await loadBoot(); await loadDays(); render(); renderTabbar(); toast('Обновлено'); }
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
    'copy': async (el) => { await copyText(el.dataset.text); haptic.ok(); toast('Номер скопирован'); },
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
    'day-open': (el) => scheduleCall('/schedule/day', { day: el.dataset.day, off: false }, { okText: 'День открыт для записи' }),
    'toggle-hour': (el) => {
      const closed = !el.classList.contains('closed');
      el.classList.toggle('closed', closed);   // сразу, не дожидаясь сервера
      haptic.select();
      scheduleCall('/schedule/hour', { day: el.dataset.day, start: Number(el.dataset.start), closed });
    },
    'brk-new': (el) => openBreakSheet(Number(el.dataset.wd)),
    'brk-save': (el) => breakSave(el),
    'brk-remove': (el) => breakRemove(el),
    'brk-hour': () => { haptic.select(); toast('Это перерыв по графику — он меняется во вкладке «График»'); },
    'wk-enable': (el) => scheduleCall('/schedule/weekly', { wd: Number(el.dataset.wd), hours: [600, 1140] }, { okText: 'Готово: 10:00–19:00, время можно поменять в «Графике»' }),
    'sched-reset': async () => {
      if (!(await confirmDialog('Вернуть исходный график? Ваши изменения в демо-копии пропадут.'))) return;
      scheduleCall('/schedule/reset', null, { method: 'POST', okText: 'Исходный график восстановлен' });
    },
  };

  const CHANGES = {
    'brk-s': (el) => breakFillEnds(Number(el.dataset.wd), Number(el.value), Number(el.value) + 60),
    'brk-e': () => breakUpdateFoot(),
    'wk-toggle': (el) => {
      const wd = Number(el.dataset.wd);
      scheduleCall('/schedule/weekly', { wd, hours: el.checked ? [600, 1140] : null }, { okText: el.checked ? `${WD_FULL[wd]} — рабочий день` : `${WD_FULL[wd]} — выходной` });
    },
    'wk-open': (el) => {
      const wd = Number(el.dataset.wd);
      scheduleCall('/schedule/weekly', { wd, hours: [Number(el.value), S.schedule.weekly[wd][1]] }, { okText: 'Сохранено' });
    },
    'wk-close': (el) => {
      const wd = Number(el.dataset.wd);
      scheduleCall('/schedule/weekly', { wd, hours: [S.schedule.weekly[wd][0], Number(el.value)] }, { okText: 'Сохранено' });
    },
    'day-open': (el) => {
      const off = !el.checked;
      scheduleCall('/schedule/day', { day: el.dataset.day, off }, { okText: off ? 'День закрыт для записи' : 'День открыт для записи' });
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
    if (!tg || !tg.initData) return fatal('Откройте приложение из Telegram');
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
