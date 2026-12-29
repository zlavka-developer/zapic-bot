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
  const money = (n, cur = S.boot.salon.currency || '₽') => `${Number(n).toLocaleString({ uk: 'uk-UA', en: 'en-US' }[LANG] || 'ru-RU')} ${cur}`;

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
  // Звонок. На айфоне Telegram пропускает номер в телефон, только если ссылка открывается «в новом окне», и айфон сам
  // спрашивает «Позвонить …?». На Android обычная ссылка открывает набор с готовым номером, а «новое окно» — пустую страницу
  const onAndroid = () => (tg && tg.platform && tg.platform !== 'unknown' ? /^android/.test(tg.platform) : /Android/.test(navigator.userAgent));
  const phoneHref = (p) => `href="tel:${String(p || '').replace(/[^\d+]/g, '')}"${onAndroid() ? '' : ' target="_blank"'}`;
  const initials = (name) => String(name || '?').trim().split(/\s+/).slice(0, 2).map((w) => w[0]).join('').toUpperCase();
  const avatar = (name, cls = '') => `<div class="avatar ${cls}">${esc(initials(name))}</div>`;

  // ── иконки ────────────────────────────────────────────────────────────

  const I = {
    warn: '<path d="M12 3.6L21.4 20H2.6Z"/><path d="M12 10v4.4M12 17.3v.1"/>',
    spark: '<path d="M12 2.5C13 8.6 15.4 11 21.5 12C15.4 13 13 15.4 12 21.5C11 15.4 8.6 13 2.5 12C8.6 11 11 8.6 12 2.5Z" fill="currentColor"/>',
    calendar: '<rect x="3" y="4.5" width="18" height="16.5" rx="3.5"/><path d="M3 9.5h18M8 2.5v4M16 2.5v4"/>',
    inbox: '<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>',
    users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    phone: '<path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.8 19.8 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.12 4.18 2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72c.13.96.36 1.9.7 2.81a2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.91.34 1.85.57 2.81.7A2 2 0 0 1 22 16.92z"/>',
    send: '<path d="m22 2-7 20-4-9-9-4z"/><path d="M22 2 11 13"/>',
    chart: '<path d="M5 20v-6M12 20V4M19 20v-10"/>',
    copy: '<rect x="9" y="9" width="12" height="12" rx="2.5"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
    check: '<path d="M20 6 9 17l-5-5"/>',
    x: '<path d="M18 6 6 18M6 6l12 12"/>',
    bell: '<path d="M6 9a6 6 0 0 1 12 0c0 6 2.5 7.5 2.5 7.5h-17S6 15 6 9z"/><path d="M10 20.5a2.2 2.2 0 0 0 4 0"/>',
    note: '<path d="M5 3.5h14A1.5 1.5 0 0 1 20.5 5v9.5l-6 6H5A1.5 1.5 0 0 1 3.5 19V5A1.5 1.5 0 0 1 5 3.5z"/><path d="M20.5 14.5h-4.5a1.5 1.5 0 0 0-1.5 1.5v4.5M7.5 8h9M7.5 12h5"/>',
    card: '<rect x="2.5" y="5" width="19" height="14" rx="3"/><path d="M2.5 10h19M6.5 15h4"/>',
    horn: '<path d="M3.5 10.2 20 5v13L3.5 13.8Z"/><path d="M7 14.8v1.7a2.6 2.6 0 0 0 5.1.6l.2-.7"/>',
    window: '<path d="M5 21V10a7 7 0 0 1 14 0v11"/><path d="M12 3v18M5 12.5h14M3 21h18"/>',
    paw: '<path d="M12 12.2c-2.8 0-5 2.7-5 5 0 1.7 1.2 2.6 2.6 2.6.9-.2 1.6-.5 2.4-.5s1.5.3 2.4.5c1.4 0 2.6-.9 2.6-2.6 0-2.3-2.2-5-5-5z" fill="currentColor"/><path d="M5 9.3v1.8M9.3 5v2.2M14.7 5v2.2M19 9.3v1.8" stroke-width="3.4"/>',
    coin: '<circle cx="12" cy="12" r="9.2"/><g transform="translate(5.4 5) scale(0.55)" fill="currentColor" stroke="none"><path d="M12 11.6c-3 0-5.6 3-5.6 5.6 0 2 1.4 3 3 3 1.1-.3 1.7-.6 2.6-.6s1.5.6 2.6.6c1.6 0 3-1 3-3 0-2.6-2.6-5.6-5.6-5.6z"/><circle cx="5" cy="11" r="2.3"/><circle cx="9.2" cy="6.7" r="2.5"/><circle cx="14.8" cy="6.7" r="2.5"/><circle cx="19" cy="11" r="2.3"/></g>',
    key: '<circle cx="8" cy="15.5" r="4.8"/><path d="m11.4 12.1 8.9-8.9M16.2 7.3l3.2 3.2"/>',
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
    share: '<path d="M12 15V3M8 6.5 12 3l4 3.5"/><path d="M7 10H6a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-7a2 2 0 0 0-2-2h-1"/>',
    briefcase: '<rect x="3" y="7" width="18" height="13" rx="2.5"/><path d="M8 7V5.5A2.5 2.5 0 0 1 10.5 3h3A2.5 2.5 0 0 1 16 5.5V7M3 13h18"/>',
    pin: '<path d="M12 21s-7-6.1-7-11.5a7 7 0 0 1 14 0C19 14.9 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/>',
    back: '<path d="m15 18-6-6 6-6"/>',
    chat: '<path d="M20.5 11.6a8.4 8.4 0 0 1-12.3 7.5l-4.7 1.4 1.4-4.6A8.4 8.4 0 1 1 20.5 11.6z"/>',
    dots: '<path d="M5 12h.01M12 12h.01M19 12h.01" stroke-width="3.4"/>',
    up: '<path d="M12 19.5v-15M5.5 11 12 4.5l6.5 6.5"/>',
    ban: '<circle cx="12" cy="12" r="9"/><path d="m5.7 5.7 12.6 12.6"/>',
    bin: '<path d="M4 6.5h16M9 6.5V4.2h6v2.3M6 6.5l1 13.3h10l1-13.3M10 10.5v5.5M14 10.5v5.5"/>',
    seen1: '<path d="m4.5 12.5 4.7 4.7L19.5 7"/>',
    seen2: '<path d="m1.5 12.5 4.7 4.7L16.5 7M11.5 16.2l1 1L22.8 7"/>',
    repeat: '<path d="m17 2 4 4-4 4"/><path d="M3 11v-1a4 4 0 0 1 4-4h14"/><path d="m7 22-4-4 4-4"/><path d="M21 13v1a4 4 0 0 1-4 4H3"/>',
    route: '<path d="M3 11 22 2l-9 19-2-8z"/>',
    insta: '<rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><path d="M17.5 6.5h.01"/>',
    coffee: '<path d="M10 2v2M14 2v2M6 2v2"/><path d="M16 8a1 1 0 0 1 1 1v8a4 4 0 0 1-4 4H7a4 4 0 0 1-4-4V9a1 1 0 0 1 1-1h14a4 4 0 1 1 0 8h-1"/>',
    link: '<path d="M10 13.5a4.5 4.5 0 0 0 6.7.5l2.8-2.8a4.6 4.6 0 0 0-6.5-6.5l-1.5 1.5"/><path d="M14 10.5a4.5 4.5 0 0 0-6.7-.5l-2.8 2.8a4.6 4.6 0 0 0 6.5 6.5l1.5-1.5"/>',
    gear: '<path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"/><circle cx="12" cy="12" r="3"/>',
  };
  const icon = (name, cls = '') =>
    `<svg class="ic ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${I[name] || ''}</svg>`;

  // залитые значки для панели вкладок и крупных строк
  const G = {
    key: '<path fill-rule="evenodd" d="M15.3 2.2a6.5 6.5 0 0 0-6.2 8.4l-6.4 6.4a1.3 1.3 0 0 0-.4.9v2.7a1.2 1.2 0 0 0 1.2 1.2h2.8a1.2 1.2 0 0 0 1.2-1.2v-1.4h1.4a1.2 1.2 0 0 0 1.2-1.2v-1.5l1.5-1.5a6.5 6.5 0 1 0 3.7-12.8zm1.7 3.1a2 2 0 1 1 0 4 2 2 0 0 1 0-4z"/>',
    calendar: '<path d="M7.75 2.25a1 1 0 0 1 1 1V4.5h6.5V3.25a1 1 0 1 1 2 0v1.29A4 4 0 0 1 21 8.5v.25H3V8.5a4 4 0 0 1 3.75-3.96V3.25a1 1 0 0 1 1-1zM3 10.5h18v6.75a4 4 0 0 1-4 4H7a4 4 0 0 1-4-4z"/>',
    inbox: '<path fill-rule="evenodd" d="M7.1 3.75h9.8a3 3 0 0 1 2.77 1.85l2.1 5.1c.15.37.23.76.23 1.15v5.4a3.5 3.5 0 0 1-3.5 3.5h-13A3.5 3.5 0 0 1 2 17.25v-5.4c0-.39.08-.78.23-1.15l2.1-5.1A3 3 0 0 1 7.1 3.75zm0 2a1 1 0 0 0-.92.62L4.2 11.25h3.3c.6 0 1.12.36 1.36.9a3.43 3.43 0 0 0 6.28 0c.24-.54.77-.9 1.36-.9h3.3l-1.98-4.88a1 1 0 0 0-.92-.62z"/>',
    users: '<circle cx="8.75" cy="7.75" r="3.75"/><path d="M1.75 18.4c0-3.2 3.1-5.4 7-5.4s7 2.2 7 5.4c0 1-.8 1.6-1.8 1.6H3.55c-1 0-1.8-.6-1.8-1.6z"/><path d="M15.2 11.1a3.25 3.25 0 1 0-1.1-6.1 5.7 5.7 0 0 1 1.1 6.1zM17.6 18.4c0-2.2-1-4-2.6-5.2.4-.1.8-.1 1.2-.1 3.4 0 6.05 1.9 6.05 4.7 0 .9-.7 1.45-1.6 1.45h-3.1c.05-.27.05-.56.05-.85z"/>',
    clock: '<path fill-rule="evenodd" d="M12 2.5a9.5 9.5 0 1 0 0 19 9.5 9.5 0 0 0 0-19zm.95 4.75a.95.95 0 0 0-1.9 0V12c0 .33.17.64.45.81l3.25 2a.95.95 0 0 0 1-1.62l-2.8-1.72z"/>',
    check: '<path fill-rule="evenodd" d="M12 2.5a9.5 9.5 0 1 0 0 19 9.5 9.5 0 0 0 0-19zm4.62 7.1a1 1 0 0 0-1.6-1.2l-4.1 5.42-2-2.03a1 1 0 0 0-1.43 1.4l2.83 2.88a1 1 0 0 0 1.51-.1z"/>',
    pin: '<path fill-rule="evenodd" d="M12 2a7.75 7.75 0 0 0-7.75 7.75c0 5.1 5.02 10.1 6.98 11.86.44.4 1.1.4 1.54 0 1.96-1.76 6.98-6.76 6.98-11.86A7.75 7.75 0 0 0 12 2zm0 10.6a2.9 2.9 0 1 0 0-5.8 2.9 2.9 0 0 0 0 5.8z"/>',
    user: '<circle cx="12" cy="7.5" r="4.25"/><path d="M3.75 19.2c0-3.6 3.7-6.1 8.25-6.1s8.25 2.5 8.25 6.1c0 1.2-.9 2.05-2.1 2.05H5.85c-1.2 0-2.1-.85-2.1-2.05z"/>',
    plus: '<path fill-rule="evenodd" d="M12 2.5a9.5 9.5 0 1 0 0 19 9.5 9.5 0 0 0 0-19zm1 5.25a1 1 0 1 0-2 0V11H7.75a1 1 0 1 0 0 2H11v3.25a1 1 0 1 0 2 0V13h3.25a1 1 0 1 0 0-2H13z"/>',
    briefcase: '<path d="M8 7V5.8a3 3 0 0 1 3-3h2a3 3 0 0 1 3 3V7h-1.9V5.8a1.1 1.1 0 0 0-1.1-1.1h-2a1.1 1.1 0 0 0-1.1 1.1V7zM5.6 6.6h12.8a3.6 3.6 0 0 1 3.6 3.6v1.7c-2.4 1.1-4.7 1.8-7.15 2.1a2.95 2.95 0 0 0-5.7 0C6.7 13.7 4.4 13 2 11.9v-1.7a3.6 3.6 0 0 1 3.6-3.6zM22 13.65v3.75a3.6 3.6 0 0 1-3.6 3.6H5.6A3.6 3.6 0 0 1 2 17.4v-3.75c2.3 1 4.6 1.65 7.175 1.95a2.95 2.95 0 0 0 5.65 0c2.575-.3 4.875-.95 7.175-1.95z"/><circle cx="12" cy="14.75" r="1.65"/>',
  };
  const glyph = (name, cls = '') => `<svg class="ic ${cls}" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">${G[name] || ''}</svg>`;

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

  // Оформление человек выбирает в настройках; копия лежит на телефоне, чтобы экран не мигал при запуске
  // mode: light или dark, пусто — ещё не выбирали, тогда как в Telegram; color: свой цвет, 'mono' — чёрный, пусто — синий,
  // null — не выбирали, тогда как у мастера. salon — кошка, которую выбрал мастер: white или mono (чёрный кот и чёрное
  // оформление), пусто — ни один мастер не открыт. Кошка у всех своя мастерская, а цвет каждый может поменять себе
  // ui — вид кнопок и меню: ios или android (android.css), пусто — тот, к которому привыкли на этом телефоне
  const LOOK = { mode: '', color: null, salon: '', ui: '' };
  try { keepLook(JSON.parse(localStorage.getItem('look') || '{}')); } catch (e) { /* хранилище закрыто */ }

  function keepLook({ mode, color, salon, ui }) {
    if (ui === '' || ui === 'ios' || ui === 'android') LOOK.ui = ui;
    if (mode === '' || mode === 'light' || mode === 'dark') LOOK.mode = mode;
    if (color === null || color === '' || /^(#[0-9a-f]{6}|mono)$/.test(color)) LOOK.color = color;
    if (salon === '' || salon === 'white' || salon === 'mono') LOOK.salon = salon;
  }
  const colorNow = () => LOOK.color ?? (LOOK.salon === 'mono' ? 'mono' : '');
  const isMono = () => colorNow() === 'mono';
  const isTom = () => (LOOK.salon ? LOOK.salon === 'mono' : isMono());
  const systemScheme = () => (tg && tg.colorScheme) || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  const phoneUi = () => (onAndroid() ? 'android' : 'ios');
  const currentUi = () => LOOK.ui || phoneUi();
  const currentScheme = () => LOOK.mode || (isMono() ? 'dark' : systemScheme());

  function setLook(look) {
    keepLook(look);
    try { localStorage.setItem('look', JSON.stringify(LOOK)); } catch (e) { /* хранилище закрыто */ }
    applyTheme();
  }

  // ── свой цвет: из одного выбранного получаем цвет кнопок, надписей на них, ссылок и вкладок ──

  const rgbOf = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const hexOf = (rgb) => '#' + rgb.map((v) => Math.round(v).toString(16).padStart(2, '0')).join('');
  const mix = (rgb, to, k) => rgb.map((v) => v + (to - v) * k);   // to: 255 — к белому, 0 — к чёрному
  const light = (rgb) => rgb.map((v) => v / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
    .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
  const contrast = (a, b) => { const [x, y] = [light(a), light(b)]; return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  // оттенок, насыщенность и светлота, всё от 0 до 1
  function hslOf(rgb) {
    const [r, g, b] = rgb.map((v) => v / 255), hi = Math.max(r, g, b), lo = Math.min(r, g, b), d = hi - lo, l = (hi + lo) / 2;
    const h = !d ? 0 : hi === r ? ((g - b) / d + 6) % 6 : hi === g ? (b - r) / d + 2 : (r - g) / d + 4;
    return [h / 6, d ? d / (1 - Math.abs(2 * l - 1)) : 0, l];
  }
  const fromHsl = (h, s, l) => [0, 8, 4].map((n) => { const k = (n + h * 12) % 12; return 255 * (l - s * Math.min(l, 1 - l) * Math.max(-1, Math.min(k - 3, 9 - k, 1))); });
  // делаем цвет темнее (step < 0) или светлее, пока он не станет достаточно заметным на карточке
  function visible(rgb, on, step, need) {
    let [h, s, l] = hslOf(rgb), out = rgb;
    while (contrast(out, on) < need && (step < 0 ? l > 0 : l < 1)) { l = Math.max(0, Math.min(1, l + step)); out = fromHsl(h, s, l); }
    return out;
  }

  // Вид «Андроид»: фон, меню и спокойные кнопки чуть окрашены в выбранный цвет; у чёрного оформления — серые.
  // Числа: насыщенность (не больше) и светлота
  const DROID_BLUE = '#0b57d0';
  const DROID = {
    light: { bg: [0.42, 0.957], nav: [0.42, 0.928], tonal: [0.78, 0.89], 'on-tonal': [0.75, 0.17], fill: [0.34, 0.905], outline: [0.09, 0.46] },
    dark: { bg: [0.12, 0.066], nav: [0.11, 0.125], card: [0.09, 0.125], 'card-2': [0.09, 0.185], tonal: [0.42, 0.25], 'on-tonal': [0.85, 0.89], fill: [0.1, 0.235], outline: [0.07, 0.58] },
  };
  function droidColors(hex, scheme) {
    const [h, s] = hex === 'mono' ? [0, 0] : hslOf(rgbOf(hex || DROID_BLUE));
    return Object.entries(DROID[scheme]).map(([name, [most, l]]) => `--${name}: ${hexOf(fromHsl(h, Math.min(s, most), l))};`).join(' ');
  }

  function paintColor(hex) {
    let el = $('#own-color');
    if (!el) { el = document.createElement('style'); el.id = 'own-color'; document.head.appendChild(el); }
    const droid = currentUi() === 'android';
    // синий на андроиде спокойнее, а в тёмной теме — светлый с тёмными буквами
    const blue = { light: `--accent: ${DROID_BLUE}; --tint: ${DROID_BLUE};`, dark: '--accent: #a8c7fa; --tint: #a8c7fa; --on-accent: #062e6f; --on-pass: #fff;' };
    const calm = droid ? ['light', 'dark'].map((scheme) => `[data-scheme="${scheme}"] { ${droidColors(hex, scheme)} ${hex ? '' : blue[scheme]} }`).join('\n') : '';
    el.textContent = !hex || hex === 'mono' ? calm :   // для синего и чёрного краски лежат в app.css и android.css
      [['light', [255, 255, 255], -0.02, 4, 1.5], ['dark', [28, 28, 30], 0.02, 4.5, 2]].map(([scheme, card, step, forText, forButton]) => {
      const button = visible(rgbOf(hex), card, step, forButton);
      const label = contrast(button, [255, 255, 255]) >= 2.8 ? '#fff' : hexOf(mix(button, 0, 0.84));
      // карточка со ссылкой: от этого цвета к соседнему (жёлтый — к оранжевому, а не к кислотному). Белые буквы
      // на ней должны читаться, белая кнопка — быть видна
      const white = [255, 255, 255], need = label === '#fff' ? 2.8 : 1.35;
      const from = visible(button, white, -0.02, need), [h, s, l] = hslOf(from);
      const to = visible(fromHsl((h + (h > 0.09 && h < 0.3 ? 0.95 : 1.08)) % 1, s, l + (1 - l) * (label === '#fff' ? 0.08 : 0.3)), white, -0.02, need);
      return `[data-scheme="${scheme}"] { --accent: ${hexOf(visible(button, card, step, forText))}; --tint: ${hexOf(button)}; --on-accent: ${label}; --pass: ${hexOf(from)}, ${hexOf(to)}; }`;
    }).join('\n') + calm;
  }

  function applyTheme() {
    const root = document.documentElement;
    root.dataset.scheme = currentScheme();
    root.dataset.ui = currentUi();
    root.dataset.tone = isMono() ? 'mono' : '';
    window.ZScene.mono(isMono());
    window.ZCat.mono(isTom());
    paintColor(colorNow());
    // слабый Android (Telegram пишет это в User-Agent) или «Понижение прозрачности» — без размытия
    if (/Telegram-Android[^)]*;\s*LOW\)/.test(navigator.userAgent) || matchMedia('(prefers-reduced-transparency: reduce)').matches) root.dataset.glass = 'off';
    headerNow = '';
    paintSky();
    if (!tg) return;
    const bg = pageColor();
    try {
      if (has('6.1')) tg.setBackgroundColor(bg);
      if (has('7.10')) tg.setBottomBarColor(currentUi() === 'android' ? getComputedStyle(document.documentElement).getPropertyValue('--nav').trim() : bg);
    } catch (e) { /* старые клиенты Telegram */ }
  }

  // Цвет вокруг карточки с кошкой — из того же пейзажа и только до её низа. Шапка Telegram в тон верху экрана:
  // пока листают вниз, цвет уезжает, и она ступеньками возвращается к обычному фону.
  let headerNow = '', skyTop = '', skyEnd = 0;
  const pageColor = () => getComputedStyle(document.documentElement).getPropertyValue('--bg').trim();
  function paintSky() {
    const sky = $('#sky'), card = $('#cw');
    skyTop = '';
    if (card) {
      const colors = window.ZScene.mood(card.dataset.scene, card.dataset.time, currentScheme());
      colors.forEach((c, i) => sky.style.setProperty(`--m${i}`, c));
      skyTop = colors[0];
      skyEnd = Math.round(card.getBoundingClientRect().bottom + window.scrollY);
      sky.style.height = `${skyEnd + 44}px`;
    }
    sky.classList.toggle('on', !!card);
    paintHeader();
  }
  function paintHeader() {
    const left = skyTop ? 1 - Math.min(1, Math.max(0, window.scrollY) / skyEnd) : 0;
    const top = left ? hexOf(rgbOf(skyTop).map((v, i) => mix([rgbOf(pageColor())[i]], v, Math.round(left * 10) / 10)[0])) : pageColor();
    if (!tg || !has('6.1') || top === headerNow) return;
    headerNow = top;
    try { tg.setHeaderColor(has('6.9') ? top : 'secondary_bg_color'); } catch (e) { /* старые клиенты Telegram */ }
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

  // Чей экран открыт, сервер помнит сам. X-Place — проверка: если человек тем временем перешёл к другому
  // мастеру (например, по ссылке в чате), сервер ответит «moved», и мы откроем то, что нужно.
  const ANY_PLACE = ['/bootstrap', '/place', '/signup', '/enter'];

  async function api(path, { method = 'GET', body, limit = 0 } = {}) {
    let res;
    const stop = limit ? new AbortController() : null, timer = stop && setTimeout(() => stop.abort(), limit);   // связь зависла — не ждём минуту
    const file = body instanceof Blob;   // картинку отправляем как есть
    const headers = { 'Content-Type': file ? 'image/jpeg' : 'application/json', 'X-Telegram-Init-Data': (tg && tg.initData) || '' };
    if (S.boot && S.boot.place != null && !ANY_PLACE.includes(path)) headers['X-Place'] = String(S.boot.place);
    try {
      res = await fetch('/api' + path, {
        method,
        headers,
        body: file ? body : body ? JSON.stringify(body) : undefined,
        signal: stop ? stop.signal : undefined,
      });
    } catch (e) {
      throw new ApiError(t('Нет связи с сервером. Проверьте интернет.'), 0);
    } finally { clearTimeout(timer); }
    const data = await res.json().catch(() => ({}));
    if (data.code === 'moved') setTimeout(reopen);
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
    chats: null, people: 'list',   // вкладка «Клиенты»: list — сами клиенты, chats — переписки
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
    if (b.no_show) return `<span class="chip red">${t('Не пришёл')}</span>`;
    const over = overLabel(b, t('Без ответа'));
    if (over) return `<span class="chip">${over}</span>`;
    if (b.status === 'confirmed' && b.answer === 'coming') return `<span class="chip green">${t('Придёт')}</span>`;
    if (b.status === 'cancelled' && b.cancelled_by === 'client') return `<span class="chip red">${t('Отменил клиент')}</span>`;
    if (b.status === 'cancelled' && b.cancelled_by === 'unpaid') return `<span class="chip red">${t('Нет предоплаты')}</span>`;
    const [label, color] = STATUS()[b.status] || [b.status, ''];
    return `<span class="chip ${color}">${label}</span>`;
  }

  // ── загрузка данных ───────────────────────────────────────────────────

  const salonCat = () => (S.boot.place ? S.boot.salon.look || 'white' : '');
  async function loadBoot() {
    S.boot = await api('/bootstrap');
    S.bootAt = Date.now();
    setLang(S.boot.lang || LANG);
    setLook({ mode: '', color: null, ui: '', salon: salonCat(), ...S.boot.look });
    if (!S.day) S.day = S.boot.today;
  }
  async function loadDays() {
    // с понедельника: в календаре видна вся неделя, и сколько клиентов уже было
    const past = weekday(S.boot.today);
    const data = await api(`/days?from=${addDays(S.boot.today, -past)}&count=${S.boot.booking_days + past}`);
    S.days = data.days;
    S.boot.stats = data.stats;
    S.daysStale = false;
    for (const d of S.days) remember(d.bookings);
  }
  async function loadPending() {
    const data = await api('/pending');
    S.pending = data.bookings;
    S.cancelled = data.cancelled.filter((b) => !sawIds.has(b.id));
    S.boot.cabinets = data.cabinets;
    if (S.boot.stats) S.boot.stats.pending = S.pending.length;
    remember(S.pending);
    remember(S.cancelled);
  }
  // новая заявка или отмена появляются сами за несколько секунд; экран трогаем, только если что-то пришло
  async function checkNews() {
    if (document.hidden || stack.length || W || S.mode !== 'master' || S.tab !== 'home' || !S.pending) return;
    const ids = () => [...[S.pending, S.cancelled].map((list) => list.map((b) => b.id).join()), ...cabinets().map((c) => c.pending)].join('|'), was = ids();
    try { await loadPending(); } catch (e) { return; }
    if (ids() !== was) refreshTab('home');
  }
  async function loadClients() {
    const [data, talks] = await Promise.all([api('/clients'), S.boot.place ? api('/chats') : { chats: [], unread: 0 }]);
    S.clients = data.clients;
    S.chats = talks.chats;
    S.boot.unread = talks.unread;
    for (const c of S.clients) remember(c.history);
  }
  // график поменялся — обновляем и строки графика во вкладке «Салон»
  function setSchedule(sc) {
    S.schedule = sc;
    S.scheduleSure = JSON.stringify(sc);
    if (sc.lines && S.boot.salon) S.boot.salon.schedule = sc.lines;
    if (sc.rows && S.boot.salon) S.boot.salon.schedule_rows = sc.rows;
  }

  async function loadSchedule() {
    await sending;
    const turn = schedTurn, sc = await api('/schedule');
    if (turn === schedTurn) setSchedule(sc);   // пока грузили, мастер уже что-то поменял
  }
  async function loadMy() {
    S.my = await api('/client/bookings');
    S.boot.paws = S.my.paws;
  }

  const LOADERS = {
    home: () => Promise.all([loadDays(), loadPending()]), clients: loadClients, schedule: loadSchedule, cabinet: loadBoot,
    book: loadClientSlots, my: loadMy, salon: async () => {},
  };

  async function refreshTab(tab = S.tab, { quiet = true } = {}) {
    if (!S.mode || W || !LOADERS[tab]) return;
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
      tabs: [['home', 'calendar', () => t('Записи')], ['clients', 'users', () => t('Клиенты')], ['schedule', 'clock', () => t('График')], ['cabinet', 'briefcase', () => (S.boot.account ? t('Кабинет') : t('Настройки'))]],
    },
    client: {
      first: 'book',
      tabs: [['book', 'calendar', () => t('Записаться')], ['my', 'check', () => t('Мои записи')], ['salon', 'pin', () => t('Контакты')]],
    },
  };

  function renderTabbar() {
    const bar = $('#tabbar');
    if (!S.boot || !S.mode || W) { bar.hidden = true; return; }
    bar.hidden = false;
    const tabs = MODES[S.mode].tabs;
    const badges = {
      home: S.mode === 'master' && S.boot.stats ? [S.boot.stats.pending, ''] : [0],
      my: S.mode === 'client' && S.my ? [S.my.upcoming.length, 'soft'] : [0],
      clients: [S.boot.unread], salon: [S.boot.unread_mine],   // непрочитанные сообщения
    };
    // кнопки создаём один раз на режим и язык: тогда «линза» плавно перетекает между вкладками
    const key = `${S.mode}-${LANG}-${!!S.boot.account}`;
    if (bar.dataset.key !== key) {
      bar.dataset.key = key;
      bar.style.setProperty('--n', tabs.length);
      bar.innerHTML = '<i class="lens"></i>' + tabs.map(([id, ic, tabLabel]) =>
        `<button class="tab" data-act="tab" data-tab="${id}" aria-label="${tabLabel()}">${glyph(ic)}<b class="badge" hidden></b><span>${tabLabel()}</span></button>`).join('');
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

  // Вид «Андроид»: от пальца по кнопке расходится круг. Рисуем поверх страницы, чтобы не трогать саму кнопку
  function enableRipple() {
    let wave = null;
    const drop = () => { const el = wave; wave = null; if (el) { el.classList.add('off'); setTimeout(() => el.remove(), 300); } };
    document.addEventListener('pointerdown', (e) => {
      drop();
      const el = currentUi() === 'android' && e.target.closest('button:not(:disabled), a[href], .group label.row');
      if (!el || el.closest('.cw, .rail-cat') || el.querySelector('.cat-face')) return;
      const box = el.getBoundingClientRect(), x = e.clientX - box.left, y = e.clientY - box.top;
      const size = 2 * Math.hypot(Math.max(x, box.width - x), Math.max(y, box.height - y));
      wave = document.createElement('div');
      wave.className = 'wave';
      wave.style.cssText = `left: ${box.left}px; top: ${box.top}px; width: ${box.width}px; height: ${box.height}px; border-radius: ${getComputedStyle(el).borderRadius}; color: ${getComputedStyle(el).color}`;
      wave.innerHTML = `<i style="left: ${x - size / 2}px; top: ${y - size / 2}px; width: ${size}px; height: ${size}px"></i>`;
      document.body.append(wave);
    });
    for (const end of ['pointerup', 'pointercancel']) document.addEventListener(end, drop);
    window.addEventListener('scroll', drop, { passive: true });
  }

  const VIEWS = {
    home: viewHome, clients: viewClients, schedule: viewSchedule, cabinet: viewCabinet,
    book: viewBook, my: viewMy, salon: viewSalon,
  };

  function render({ keepScroll = true } = {}) {
    const y = window.scrollY;
    const view = $('#view');
    const enter = enterFrom(!!$('.sk', view));
    if (enter) view.dataset.enter = enter; else delete view.dataset.enter;
    S.catShown = catKey();
    view.innerHTML = W ? viewWizard() : S.mode ? VIEWS[S.tab]() : S.boot.lobby ? viewLobby() : viewPicker();
    if (keepScroll) window.scrollTo(0, y);
    afterRender();
    syncBackButton();
  }

  // экран сменился — мягко проявляем; если просто обновились данные, не мигаем
  let shown = null;
  function enterFrom(wasLoading) {
    const was = shown;
    shown = W ? `new/${W.step}` : `${S.mode}/${S.tab}/${S.tab === 'book' ? C.step : ''}`;
    return was !== shown || wasLoading ? 'fade' : '';
  }

  function afterRender() {
    paintSky();
    const strip = $('#strip');
    const sel = strip && $('.dchip.sel', strip);
    if (sel && !strip.dataset.scrolled) {
      strip.scrollLeft = strip.classList.contains('days') ? weekStart(strip, sel) : sel.offsetLeft - (strip.clientWidth - sel.clientWidth) / 2;
      strip.dataset.scrolled = '1';
    }
  }

  // календарь на главном открываем с понедельника; на узком экране сдвигаем, чтобы выбранный день был виден
  function weekStart(strip, sel) {
    const all = $$('.dchip', strip), at = all.indexOf(sel), x = (el) => el.offsetLeft - all[0].offsetLeft;
    return Math.max(x(all[at - (at % 7)]), x(sel) + sel.offsetWidth + 20 - strip.clientWidth);
  }

  function switchTab(tab) {
    if (tab === S.tab) {   // повторное нажатие: наверх и свежие данные
      window.scrollTo({ top: 0, behavior: 'smooth' });
      return refreshTab(tab);
    }
    if (tab === 'home') jumpAgain();
    if (tab === 'book') takeOff(250);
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
        <div class="empty-ic">${icon(ic)}</div>
        <h3>${esc(message)}</h3>
        <p>${t('Приложение открывается из бота: кнопка «Приложение» рядом с полем ввода.')}</p>
      </div></div>`;
  }

  // ── роль: клиент или мастер ───────────────────────────────────────────

  function viewPicker() {
    const b = S.boot;
    const role = (id, ic, title, sub) => `<button class="row role" data-act="pick-role" data-role="${id}">
        <span class="role-ic">${glyph(ic)}</span>
        <div class="row-main"><div class="row-title">${title}</div><div class="row-sub wrap">${sub}</div></div>
        <span class="chev">${icon('chevron', 'ic-sm')}</span></button>`;
    return `<section class="page picker">
      <header class="hero">
        <div class="hero-kicker">${esc(b.salon.name)}</div>
        <h1 class="hero-title">${t('Здравствуйте, {name}', { name: esc(b.user.first_name) })}</h1>
        <p class="hero-sub">${b.demo ? t('Это демо онлайн-записи. Посмотрите его с обеих сторон.') : t('Как открыть приложение?')}</p>
      </header>
      <div class="group">
        ${role('client', 'user', t('Я клиент'), t('Выбрать услугу и записаться'))}
        ${role('master', 'briefcase', t('Я мастер'), t('Заявки, расписание и клиенты'))}
      </div>
      ${b.mine || canSignUp() ? `<div class="group own">${b.mine
        ? `<button class="row role" data-act="place" data-to="mine"><span class="role-ic">${glyph('briefcase')}</span>
          <div class="row-main"><div class="row-title">${t('Мой кабинет')}</div><div class="row-sub wrap">${esc(b.mine.name)}</div></div>
          <span class="chev">${icon('chevron', 'ic-sm')}</span></button>`
        : `<button class="row role" data-act="wiz-open"><span class="role-ic">${glyph('plus')}</span>
          <div class="row-main"><div class="row-title">${t('Создать свой кабинет')}</div><div class="row-sub wrap">${t('Свои услуги, график и ссылка для клиентов')}</div></div>
          <span class="chev">${icon('chevron', 'ic-sm')}</span></button>`}</div>` : ''}
      <p class="fine">${t('Сменить роль можно в любой момент кнопкой вверху экрана или командой /role в боте.')}</p>
      ${langSwitch()}
    </section>`;
  }

  // открыли без ссылки мастера: мастеру — создать кабинет, клиенту — подсказка
  function viewLobby() {
    const b = S.boot;
    return `<section class="page picker">
      <header class="hero">
        <h1 class="hero-title">${t('Здравствуйте, {name}', { name: esc(b.user.first_name) })}</h1>
      </header>
      ${catCard({ top: t('Онлайн-запись'), big: 'Zabook', sub: t('Клиенты записываются сами') })}
      <div class="sec-title">${t('Вы клиент?')}</div>
      <div class="group"><div class="row role"><span class="role-ic">${icon('link')}</span>
        <div class="row-main"><div class="row-title">${t('Откройте ссылку мастера')}</div><div class="row-sub wrap">${t('Ту, что он дал вам. Запись к нему откроется сразу.')}</div></div></div></div>
      <div class="sec-title">${t('Вы мастер?')}</div>
      <div class="group pad">${steps([t('Создайте кабинет: услуги, цены и часы работы'), t('Отправьте клиентам свою ссылку'), t('Они запишутся сами, а заявка придёт вам')])}
        <button class="btn primary" data-act="wiz-open">${t('Создать кабинет')}</button></div>
      <p class="fine center">${t('Первые {days} бесплатно.', { days: plural(b.trial_days, t('день|дня|дней')) })}</p>
      <button class="quiet" data-act="enter">${icon('key', 'ic-sm')}${t('Уже есть кабинет? Войти по ключу')}</button>
      ${langSwitch()}
      <p class="fine center"><button data-act="support">${t('Поддержка')}</button> · ${termsLink(t('Условия'))}</p>
    </section>`;
  }

  // «что делать» по шагам, с цифрами
  const steps = (list) => `<ol class="steps">${list.map((x) => `<li>${x}</li>`).join('')}</ol>`;

  // язык прямо на экране выбора роли: три кнопки, подписи — на своих языках
  function langSwitch() {
    const langs = S.boot.langs || [];
    if (langs.length < 2) return '';
    return `<div class="seg" role="group" aria-label="${t('Язык')}">${langs.map((l) =>
      `<button class="${l.code === LANG ? 'on' : ''}" data-act="set-lang" data-lang="${esc(l.code)}" lang="${esc(l.code)}" aria-pressed="${l.code === LANG}">${esc(l.name)}</button>`).join('')}</div>`;
  }

  // шапка экрана: подпись слева, переключатель роли (и другие кнопки) справа, заголовок — во всю ширину
  function heroTop(kicker) {
    const master = S.mode === 'master';
    if (master && !S.boot.demo) return cabinetChip();   // у мастера всё лежит во вкладке «Кабинет»
    const gear = master ? '' : `<button class="nav-btn round" data-act="settings" aria-label="${t('Настройки')}">${icon('gear')}</button>`;
    return `<div class="nav"><div class="hero-kicker">${kicker}</div><div class="nav-actions">${roleSwitch()}${gear}</div></div>`;
  }

  const cabinets = () => S.boot.cabinets || [];   // свои кабинеты, если их несколько

  // какой кабинет открыт; нажать — выбрать другой. Точка — в другом кабинете ждёт заявка
  function cabinetChip() {
    if (cabinets().length < 2) return '';
    const news = cabinets().some((c) => c.id !== S.boot.place && c.pending);
    return `<div class="nav"><button class="cab-chip" data-act="cabinets" aria-label="${t('Мои кабинеты')}"><span>${esc(S.boot.salon.name)}</span>${icon('chevron', 'ic-sm')}${news ? `<i class="news"></i>` : ''}</button></div>`;
  }

  function openCabinets() {
    haptic.tap();
    const rows = cabinets().map((c) => { const on = c.id === S.boot.place; return `<button class="row" data-act="${on ? 'close-sheet' : 'place'}" data-to="${c.id}" aria-pressed="${on}">
        <div class="row-main"><div class="row-title">${esc(c.name)}</div>${c.tagline ? `<div class="row-sub">${esc(c.tagline)}</div>` : ''}</div>
        ${on ? `<span class="set-check">${icon('check', 'ic-sm')}</span>` : c.pending ? `<span class="row-value accent">${plural(c.pending, t('заявка|заявки|заявок'))}</span>` : ''}</button>`; }).join('');
    openSheet({
      title: t('Мои кабинеты'),
      body: `<div class="group cabs">${rows}${S.boot.can_add ? `<button class="row" data-act="wiz-open"><div class="row-title accent">${t('Добавить ещё кабинет')}</div></button>` : ''}</div>
        <p class="fine">${t('Подписка одна на все кабинеты.')}</p>`,
    });
  }

  async function closeCabinet(btn) {
    if (!await confirmDialog(t('Убрать кабинет «{name}»? Клиенты больше не смогут в него записаться.', { name: S.boot.salon.name }))) return;
    btn.classList.add('loading');
    try {
      await api('/account', { method: 'DELETE' });
      haptic.ok();
      await reopen();
      toast(t('Кабинет убран'));
    } catch (e) { btn.classList.remove('loading'); handleError(e); }
  }

  function roleSwitch() {
    if (!S.boot.can_master) return '';
    const to = S.mode === 'master' ? 'client' : 'master';
    return `<button class="nav-btn" data-act="switch-role" data-role="${to}">${to === 'client' ? t('Я клиент') : S.boot.account ? t('Мой кабинет') : t('Я мастер')}</button>`;
  }

  async function setMode(mode, { sync = true } = {}) {
    if (sync) {
      try { await api('/role', { method: 'PUT', body: { role: mode } }); } catch (e) { return handleError(e); }
    }
    S.boot.role = mode;
    S.mode = mode;
    S.tab = MODES[mode].first;
    if (mode === 'client') takeOff(500);
    document.documentElement.dataset.mode = mode;
    while (stack.length) closeSheet();
    renderTabbar();
    render({ keepScroll: false });
    window.scrollTo(0, 0);
    if (mode === 'master') {
      if (!S.boot.stats) await loadBoot().catch(() => {});
      await refreshTab('home');
    } else {
      await refreshTab(S.tab);
      loadMy().then(renderTabbar).catch(() => {});
    }
  }

  function demoNote() {
    if (!S.boot.demo) return '';
    return `<p class="fine">${S.boot.is_admin
      ? t('Вы видите все записи. Изменения графика сразу видны клиентам.')
      : t('Демо-режим: здесь ваши пробные записи и примеры. Другие люди их не видят.')}</p>${ownRow()}`;
  }

  // ── экран «Записи» ────────────────────────────────────────────────────

  function viewHome() {
    const loading = !S.days.length;
    return `
      <section class="page">
        <header class="hero">${heroTop(esc(S.boot.salon.name))}<h1 class="hero-title">${t('Записи')}</h1></header>
        ${catCard(homeNote())}
        ${requestsBlock()}
        ${accountCards()}
        <div id="dayhead">${loading ? skeletonHead() : dayHead()}</div>
        <div class="strip days ${S.days.some((d) => d.clients) ? '' : 'empty-days'}" id="strip">${loading ? skeletonStrip() : dayChips()}</div>
        <div id="day">${loading ? skeletonDay() : viewDay()}</div>
        ${demoNote()}
      </section>`;
  }

  // новые заявки — прямо на главном: ответить можно, никуда не переходя
  const SHOW_REQUESTS = 3;
  function requestsBlock() {
    const list = S.pending || [];
    if (!list.length) return '';
    const more = S.allRequests ? 0 : list.length - SHOW_REQUESTS;
    return `<div class="sec-title">${t('Новые заявки')} <span class="count">${list.length}</span></div>
      ${list.slice(0, more > 0 ? SHOW_REQUESTS : list.length).map(requestCard).join('')}
      ${more > 0 ? `<button class="btn soft" data-act="all-requests">${t('Показать ещё {n}', { n: more })}</button>` : ''}`;
  }

  const skeletonStrip = () => Array.from({ length: 7 }, () => '<div class="dchip"><span class="sk" style="width:38px;height:62px"></span></div>').join('');
  const skeletonHead = () => '<div class="dayhead"><div class="sk" style="width:210px;height:48px"></div></div>';
  const skeletonDay = () => '<div class="sk" style="height:240px"></div>';

  // календарь и график сразу: над каждым днём столбик — сколько клиентов; у выбранного дня столбик-кошка
  const clientsWord = () => t('клиент|клиента|клиентов');
  function dayChips() {
    const top = Math.max(4, ...S.days.map((d) => d.clients));
    return S.days.map((d) => {
      const cls = [d.day === S.day ? 'sel on' : '', d.clients ? '' : 'zero', d.blocked.length && !d.clients ? 'warn' : '', d.day_off ? 'off' : '', d.weekend && !d.day_off ? 'weekend' : '',
        d.day === S.boot.today ? 'today' : '', d.day < S.boot.today ? 'past' : ''].join(' ');
      return `<button class="dchip bar ${cls}" data-act="pick-day" data-day="${d.day}" aria-label="${dayLong(d.day)}: ${plural(d.clients, clientsWord())}">
      <span class="bar-plot"><i style="--h:${(d.clients / top).toFixed(3)}"></i></span>
      <span class="dchip-wd">${WD()[weekday(d.day)]}</span>
      <span class="dchip-num num">${dayNum(d.day)}</span>
    </button>`;
    }).join('');
  }

  function mergeRanges(list) {
    const out = [];
    for (const [s, e] of [...list].sort((a, b) => a[0] - b[0])) {
      const last = out[out.length - 1];
      if (last && s <= last[1]) last[1] = Math.max(last[1], e); else out.push([s, e]);
    }
    return out;
  }

  const pickedDay = () => S.days.find((x) => x.day === S.day) || S.days.find((x) => x.day === S.boot.today);

  function dayHead() {
    const d = pickedDay();
    if (!d) return '';
    const info = [d.hours ? `${hm(d.hours[0])}–${hm(d.hours[1])}` : d.day_off ? t('День закрыт для записи') : t('Выходной по графику')];
    if (d.hours || d.clients) info.push(plural(d.clients, clientsWord()));
    if (d.revenue) info.push(money(d.revenue));
    return `<div class="dayhead"><div><h2>${dayLong(d.day)}</h2><p>${info.join(' · ')}</p></div>
        <button class="week-open" data-act="open-week" aria-label="${t('Клиенты по дням')}">${icon('chart')}</button></div>`;
  }

  function paintDay() { const el = $('#day'); if (el && S.days.length) el.innerHTML = viewDay(); }
  function viewDay() {
    const d = pickedDay();
    if (!d) return '';
    if (d.day < S.boot.today) {   // прошедший день: только кто был
      const rows = d.bookings.map((b) => timelineRow({ s: b.start, kind: 'bk', b }, d));
      return rows.length ? `<div class="group timeline">${rows.join('')}</div>` : emptyState('moon', t('Клиентов не было'), '');
    }
    const head = d.hours ? `<div class="btn-row day-acts">
        <button class="btn sm primary" data-act="new-booking" data-day="${d.day}">${t('Записать клиента')}</button>
        <button class="btn sm soft" data-act="edit-day" data-day="${d.day}">${t('Изменить часы')}</button></div>` : '';

    const items = [];
    for (const b of d.bookings) items.push({ s: b.start, kind: 'bk', b });
    for (const [s, e] of d.free) items.push({ s, e, kind: 'free' });
    for (const [s, e] of mergeRanges(d.blocked)) items.push({ s, e, kind: 'closed' });
    for (const [s, e] of d.breaks || []) items.push({ s, e, kind: 'break' });
    for (const [s, e] of mergeRanges(d.busy_other)) items.push({ s, e, kind: 'busy' });
    for (const [s, e, where] of d.elsewhere || []) items.push({ s, e, where, kind: 'busy' });   // мастер занят в другом своём кабинете
    items.sort((a, b) => a.s - b.s || (a.kind === 'bk' ? -1 : 1));

    if (!items.length) {
      if (!d.hours) {
        return head + (d.day_off
          ? emptyState('lock', t('День закрыт'), t('Клиенты не видят этот день при записи.'), `<button class="btn soft" data-act="day-open" data-day="${d.day}">${t('Открыть для записи')}</button>`)
          : emptyState('moon', t('Выходной'), t('Клиенты не видят этот день при записи.'), `<button class="btn soft" data-act="day-open" data-day="${d.day}">${t('Работать в этот день')}</button>`));
      }
      return head + emptyState('check', t('Рабочий день закончился'), t('Свободного времени на сегодня больше нет.'));
    }

    const isToday = d.day === S.boot.today;
    const now = nowMin();
    let nowShown = !isToday || !d.hours || now < d.hours[0] - 30 || now > d.hours[1];
    const rows = [];
    for (const it of items) {
      if (!nowShown && it.s >= now) {
        rows.push(`<div class="now"><span>${hm(now)}</span><i></i></div>`);
        nowShown = true;
      }
      rows.push(timelineRow(it, d));
    }
    if (!nowShown) rows.push(`<div class="now"><span>${hm(now)}</span><i></i></div>`);
    const waiting = d.waiting && d.waiting.length ? `<p class="fine waiting">${icon('bell', 'ic-xs')}${t('Ждут, если освободится время: {names}', { names: esc(d.waiting.join(', ')) })}</p>` : '';
    const call = d.free.length && S.boot.account && S.boot.account.subscription.state !== 'over' ? `<button class="btn soft call" data-act="fill" data-day="${d.day}">${icon('horn', 'ic-sm')}${t('Заполнить окошки')}</button>` : '';
    return head + `<div class="group timeline">${rows.join('')}</div>${waiting}${call}`;
  }

  // строка дня, как в Календаре: время, цветная метка, кто и что
  function timelineRow(it, d) {
    const line = (tag, attrs, s, e, tone, title, sub = '', side = '') => `<${tag} class="ev ${tone}" ${attrs}>
        <span class="ev-time"><b>${hm(s)}</b><span>${hm(e)}</span></span><i class="ev-bar"></i>
        <span class="ev-main"><span class="ev-name">${title}</span>${sub}</span>${side}</${tag}>`;
    if (it.kind === 'bk') {
      const b = it.b;
      const state = b.sample ? `<span class="chip">${t('Пример')}</span>` : b.status === 'confirmed' && !b.no_show && b.answer !== 'coming' && !isOver(b) ? '' : statusChip(b);
      return line('button', `data-act="open-booking" data-id="${b.id}"`, b.start, b.end, b.status, esc(b.name) + (b.note ? icon('note', 'ic-xs ev-note') : ''),
        `<span class="ev-sub">${esc(b.title)}</span>${state}`, `<span class="ev-side">${money(b.price, b.currency)}</span>`);
    }
    if (it.kind === 'free') {
      return line('button', `data-act="new-booking" data-day="${d.day}" data-start="${it.s}"`, it.s, it.e, 'free', t('Свободно'), '', `<span class="ev-side">${icon('plus')}</span>`);
    }
    if (it.kind === 'closed') return line('button', `data-act="edit-day" data-day="${d.day}"`, it.s, it.e, 'off', t('Закрыто'));
    if (it.kind === 'break') return line('button', `data-act="edit-day" data-day="${d.day}"`, it.s, it.e, 'off', t('Перерыв'));
    if (it.where) return line('div', '', it.s, it.e, 'off', t('Занято'), `<span class="ev-sub">${esc(it.where)}</span>`);
    return line('div', '', it.s, it.e, 'off', S.boot.demo && !S.boot.is_admin ? t('Запись другого тестера') : t('Занято'));
  }



  function emptyState(ic, title, text, action = '') {
    return `<div class="empty"><div class="empty-ic">${ic === 'cat' ? window.ZCat.face() : icon(ic)}</div><h3>${title}</h3><p>${text}</p>${action}</div>`;
  }

  // ── кошка: ближайший визит ────────────────────────────────────────────

  // что сказать: строка сверху, крупно и подпись; count — идёт обратный отсчёт, sleep — кошка спит
  function visitNote(list, own) {
    const now = nowMin(), today = S.boot.today;
    const sorted = [...list].filter((b) => !isOver(b)).sort((a, b) => (a.day === b.day ? a.start - b.start : a.day < b.day ? -1 : 1));
    const next = sorted.find((b) => b.day > today || b.start > now);
    const cur = sorted.find((b) => b.day === today && b.start <= now);
    const who = (b) => esc(own ? b.title : b.name);
    if (next && next.day === today && next.status === 'confirmed') {
      const left = next.start - now;
      return { b: next, count: true, soon: left <= 15, top: own ? t('До вашего визита') : t('Следующий клиент через'), big: dur(left), sub: `${hm(next.start)} · ${who(next)}` };
    }
    if (cur) return { b: cur, top: own ? t('Сейчас ваш визит') : t('Сейчас у вас'), big: who(cur), sub: t('до {time}', { time: hm(cur.end) }) };
    if (next) {
      const top = next.status === 'pending' ? t('Ждём ответа мастера') : own ? t('Ваш визит') : t('Следующий клиент');
      return { b: next, top, big: whenShort(next.day, next.start), sub: who(next) };
    }
    return own ? null : { sleep: true, top: t('Записей пока нет'), big: t('Можно отдохнуть'), sub: t('Здесь появится следующий клиент') };
  }
  function homeNote() {
    if (!S.days.length) return { top: '', big: '', sub: '' };
    // сначала то, на что надо ответить: отмена, потом новый клиент (самый свежий), потом обычный день
    const news = (kind, top, list) => {
      const b = list.filter((x) => !isOver(x)).sort((x, y) => (kind === 'party' ? y.id - x.id : 0))[0];
      const more = list.length - 1;
      return b && { kind, b, top, big: esc(b.name), sub: `<span class="cw-when">${whenShort(b.day, b.start)}</span>${more > 0 ? ` <span class="cw-more">· ${t('ещё {n}', { n: more })}</span>` : ''}` };
    };
    return news('alert', `${icon('warn', 'ic-sm')}${t('Клиент отменил')}`, S.cancelled || [])
      || news('party', `${icon('spark', 'ic-sm')}${t('Новый клиент')}`, S.pending || [])
      || visitNote(S.days.flatMap((d) => d.bookings.filter((b) => b.status === 'confirmed')), false);
  }
  // у клиента без записи кошка спит: запишется — проснётся
  const myNote = () => (S.my ? visitNote(S.my.upcoming, true)
    || { sleep: true, top: S.my.history.length ? t('Предстоящих визитов нет') : t('Записей пока нет'), big: (isTom() ? t('Кот спит') : t('Кошка спит')), sub: t('Запишитесь, и она проснётся') } : null);
  const bookNote = () => ({ scene: 'air', top: `<span class="cw-hello">${hello()}</span>`, big: t('Выберите услугу'), sub: t('Можно сразу несколько') });
  const noClientsNote = () => ({ top: t('Клиентов пока нет'), big: (isTom() ? t('Кот ждёт первого') : t('Кошка ждёт первого')), sub: t('Отправьте ссылку, и он появится здесь') });
  function hello() {
    const name = esc(S.boot.user.first_name), min = sceneMin(), part = window.ZScene.part(min);
    if (part === 'morning') return t('Доброе утро, {name}', { name });
    if (part === 'day') return t('Добрый день, {name}', { name });
    return min >= 960 ? t('Добрый вечер, {name}', { name }) : t('Здравствуйте, {name}', { name });   // глубокой ночью — просто «здравствуйте»
  }

  // время суток за окном: мастеру — по его часовому поясу, клиенту — по часам телефона
  const sceneMin = () => { const d = new Date(); return S.mode === 'master' ? nowMin() : d.getHours() * 60 + d.getMinutes(); };

  // новому клиенту кошка радуется — четыре прыжка, при отмене вздрагивает; перерисовка экрана прыжки не сбивает
  const HOPS = { party: 2700, alert: 900 };
  let jumped = { key: '', at: 0 };
  const jumpAgain = () => { jumped = { key: '', at: 0 }; };
  function hops(n) {
    if (!n.kind) return '';
    const key = n.kind + n.b.id;
    if (jumped.key !== key) jumped = { key, at: Date.now() + 350 };
    const gone = Date.now() - jumped.at;
    return gone < HOPS[n.kind] ? ` jump" style="--late:${-gone}ms` : '';
  }
  // отмену посмотрели — красная карточка уходит, на всех телефонах мастера
  const sawIds = new Set();
  function openCancelled(id) {
    openBooking(id);
    sawIds.add(id);
    S.cancelled = (S.cancelled || []).filter((b) => b.id !== id);
    render();
    api(`/bookings/${id}/seen`, { method: 'POST' }).catch(() => {});
  }

  const opensBooking = (n) => S.mode === 'master' && !!n.b;
  const noteText = (n) => `<span class="cw-top">${n.top}</span><b class="cw-big${n.count ? ` left${n.big.length > 10 ? ' long' : ''}` : ''}">${n.big}</b><span class="cw-sub">${n.sub}${opensBooking(n) ? icon('chevron', 'ic-xs') : ''}</span>`;
  function catCard(n) {
    if (!n) return '';
    const tag = opensBooking(n) ? 'button' : 'span';   // запись открывает надпись, а не вся карточка
    const Z = window.ZScene, name = n.kind || n.scene || Z.scene(S.boot.today), time = Z.part(sceneMin());
    const awake = n.sleep && Date.now() < awakeTill;
    return `<div class="cw${n.sleep ? ' sleep' : ''}${awake ? ' awake' : ''}${n.soon ? ' soon' : ''}${n.kind ? ` ${n.kind}` : ''}${n.scene === 'air' ? ` air${flying()}` : ''}" ${n.once ? '' : 'id="cw"'} data-kind="${n.kind || ''}" data-scene="${name}" data-time="${time}" data-act="${n.scene === 'air' ? 'fly' : 'pet'}">
        ${Z.html(name, time)}${n.scene === 'air' ? `<span class="craft"><span class="craft-in">${Z.balloon(time)}<span class="craft-cat">${window.ZCat.peek()}</span></span></span>` : ''}<span class="cw-cat${hops(n)}">${window.ZCat.cat()}</span>${Z.front(name, time)}
        <${tag} class="cw-text" ${n.once ? '' : 'id="cw-text"'} ${opensBooking(n) ? `data-act="${n.kind === 'alert' ? 'open-cancelled' : 'open-booking'}" data-id="${n.b.id}"` : ''}>${noteText(n)}</${tag}></div>`;
  }
  // Экран записи у клиента: кошка спускается на воздушном шаре, садится на облако и выпрыгивает из корзинки.
  // Летит, когда открыли вкладку или нажали на карточку; перерисовка экрана полёт не сбивает, а продолжает
  const FLIGHT = 5000;
  let flight = 0;
  const inFlight = () => Date.now() - flight < FLIGHT;
  const takeOff = (wait = 0) => { flight = Date.now() + wait; };
  const flying = () => (inFlight() ? ` fly" style="--late:${flight - Date.now()}ms` : '');
  function flyAgain(card) {
    if (inFlight()) return;
    haptic.tap();
    takeOff();
    card.style.setProperty('--late', '0ms');
    $('.cw-cat', card).classList.remove('hop');
    replay(card, 'fly');
  }
  // подпрыгнуть от радости; пока летит — не мешаем
  function hopCat() {
    const card = $('#cw');
    if (!card || inFlight()) return;
    card.classList.remove('fly');
    replay($('.cw-cat', card), 'hop');
  }

  // Обновить экран, не пересоздавая его: кнопка под пальцем и открытый список времени остаются на месте
  function morph(from, html) {
    const box = document.createElement('template');
    box.innerHTML = html.trim();
    morphKids(from, box.content);
  }
  function morphKids(from, to) {
    const old = [...from.childNodes];
    [...to.childNodes].forEach((b, i) => {
      const a = old[i];
      if (!a) from.append(b);
      else if (a.nodeName !== b.nodeName || (a.dataset && a.dataset.act !== b.dataset.act)) a.replaceWith(b);
      else if (a.nodeType !== 1) { if (a.data !== b.data) a.data = b.data; }
      else {
        for (const { name } of [...a.attributes]) if (!b.hasAttribute(name)) a.removeAttribute(name);
        for (const { name, value } of [...b.attributes]) if (a.getAttribute(name) !== value) a.setAttribute(name, value);
        const picked = a.nodeName === 'SELECT' ? b.value : null;
        morphKids(a, b);
        if (picked !== null) a.value = picked;
        if (a.nodeName === 'INPUT') a.checked = b.hasAttribute('checked');
      }
    });
    old.slice(to.childNodes.length + (from.childNodes.length - old.length)).forEach((x) => x.remove());
  }

  const replay = (el, cls) => { el.classList.remove(cls); void el.offsetWidth; el.classList.add(cls); };
  // кошка выглядывает из-за карточки; нажали — прячется и снова показывается
  const peek = () => `<button class="peek" data-act="peek" tabindex="-1" aria-hidden="true">${window.ZCat.peek()}</button>`;

  // погладили: кошка подпрыгивает и виляет хвостом. Спящая ещё и просыпается, а через десять секунд засыпает снова
  let awakeTill = 0, dozeTimer = null;
  function petCat(card) {
    const cat = $('.cw-cat', card), sleeps = card.classList.contains('sleep'), time = sleeps ? 10000 : 2500;
    haptic.tap();
    if (sleeps) { awakeTill = Date.now() + time; card.classList.add('awake'); }
    cat.classList.remove('jump');
    replay(cat, 'hop');
    tailSpeed(3);
    clearTimeout(dozeTimer);
    dozeTimer = setTimeout(() => { $$('.cw.awake').forEach((el) => el.classList.remove('awake')); tailSpeed(1); }, time);
  }
  const tailSpeed = (k) => $$('.cw .c-tail').forEach((el) => el.getAnimations && el.getAnimations().forEach((a) => a.updatePlaybackRate(k)));

  // минуты идут сами, без перерисовки экрана: иначе кошка каждый раз замирала бы
  function tickCat() {
    const box = $('#cw-text');
    if (!box || document.hidden || !S.mode) return;   // на стартовом экране надпись своя
    const note = { home: homeNote, my: myNote, book: S.boot.salon && S.boot.salon.open ? bookNote : null }[S.tab], n = note ? note() : null;
    if (!n) return;
    const html = noteText(n);
    if (box.dataset.now !== html) { box.innerHTML = html; box.dataset.now = html; }
    const card = $('#cw');
    if (card.dataset.time !== window.ZScene.part(sceneMin()) || card.dataset.kind !== (n.kind || '')) { card.outerHTML = catCard(n); paintSky(); return; }   // наступил вечер — меняем пейзаж
    card.classList.toggle('soon', !!n.soon);
    if (box.dataset.id && n.b) box.dataset.id = n.b.id;
  }

  // ── новая заявка ──────────────────────────────────────────────────────

  // предоплата в заявке: деньги идут мастеру напрямую, поэтому «Деньги пришли» нажимает он сам
  const needsPay = (b) => b.status === 'pending' && (b.prepay_state === 'asked' || b.prepay_state === 'sent');
  const payUntil = (b) => { const [day, time] = b.pay_until.split('T'); return day === S.boot.today ? time : `${time} (${lc(relDay(day) || dm(day))})`; };   // «18:30» или «12:00 (завтра)»
  const payText = (b) => (b.prepay ? { asked: b.pay_until ? t('Предоплата {sum}: ждём до {until}', { sum: money(b.prepay, b.currency), until: payUntil(b) }) : t('Предоплата {sum}: ждём перевод', { sum: money(b.prepay, b.currency) }), sent: t('Клиент перевёл {sum}: проверьте деньги', { sum: money(b.prepay, b.currency) }), got: t('Предоплата {sum} получена', { sum: money(b.prepay, b.currency) }) }[b.prepay_state] : '');
  const payLine = (b) => (needsPay(b) && b.prepay ? `<span class="req-pay ${b.prepay_state}">${icon('card', 'ic-xs')}${payText(b)}</span>` : '');

  function requestCard(b) {
    const actions = b.can_manage
      ? `<div class="btn-row">
          <button class="btn sm danger" data-act="decline" data-id="${b.id}">${t('Отклонить')}</button>
          <button class="btn sm primary" data-act="confirm" data-id="${b.id}">${needsPay(b) ? t('Деньги пришли') : t('Подтвердить')}</button>
        </div>`
      : `<p class="fine in">${t('Это пример заявки, им управлять нельзя.')}</p>`;
    return `<article class="group req" id="req-${b.id}">
      <button class="req-head" data-act="open-booking" data-id="${b.id}">
        <span class="req-when">${dayShort(b.day)}, ${range(b.start, b.end)}</span>
        <span class="req-line"><b>${esc(b.name)}</b><span>${money(b.price, b.currency)}</span></span>
        <span class="req-sub">${esc(b.title)}</span>
        ${payLine(b)}${b.no_shows ? `<span class="req-pay red">${icon('warn', 'ic-xs')}${t('Раньше не пришёл: {times}', { times: plural(b.no_shows, t('раз|раза|раз')) })}</span>` : ''}
      </button>
      ${actions}
    </article>`;
  }

  // ── экран «Клиенты» ───────────────────────────────────────────────────

  function viewClients() {
    const list = S.clients;
    const head = `<header class="hero">${heroTop(t('Кабинет мастера'))}<h1 class="hero-title">${t('Клиенты')}</h1></header>`;
    if (list == null) return `<section class="page">${head}<div class="sk" style="height:420px"></div></section>`;
    const talks = S.chats || [];
    const tabs = !list.length && !talks.length ? '' : `<div class="people-seg">${peek()}<div class="seg" role="group">${[['list', t('Клиенты')], ['chats', t('Чаты')]].map(([id, label]) =>
      `<button class="${S.people === id ? 'on' : ''}" data-act="people" data-to="${id}">${label}${id === 'chats' && S.boot.unread ? `<b class="badge">${S.boot.unread}</b>` : ''}</button>`).join('')}</div></div>`;
    if (tabs && S.boot.place && S.people === 'chats') return `<section class="page">${head}${tabs}${chatRows()}</section>`;
    if (!list.length) {
      const a = S.boot.account, link = a && a.subscription.state !== 'over';
      return `<section class="page">${head}${S.boot.place ? tabs : ''}${catCard({ ...noClientsNote(), ...(link ? {} : { sub: '' }) })}${link ? linkCard(a.link) : `<p class="fine center">${t('Здесь появится каждый, кто запишется через бота или кого вы добавите сами.')}</p>`}
        <button class="btn soft after" data-act="new-booking">${t('Записать клиента')}</button>${importButton()}</section>`;
    }
    return `<section class="page">${head}${S.boot.place ? tabs : ''}
      <div class="search">${S.boot.place && tabs ? '' : peek()}<label>${icon('search', 'ic-sm')}<input id="q" type="search" placeholder="${t('Имя или телефон')}" value="${esc(S.query)}" autocomplete="off" enterkeyhint="search"></label></div>
      <div id="client-list">${clientRows()}</div>
    </section>`;
  }

  function clientRows() {
    const q = S.query.trim().toLowerCase();
    const qd = q.replace(/\D/g, '');
    const list = S.clients.filter((c) => !q || c.name.toLowerCase().includes(q) || (qd && c.phone.replace(/\D/g, '').includes(qd)));
    if (!list.length) return emptyState('search', t('Ничего не найдено'), t('Попробуйте часть имени или последние цифры телефона.'));
    return `<div class="group people">${list.map((c) => `<button class="row" data-act="open-client" data-key="${esc(c.key)}">
        ${avatar(c.name)}
        <div class="row-main"><div class="row-title">${esc(c.name)}</div>
          <div class="row-sub">${c.sample ? t('Пример') : c.next ? whenShort(c.next.day, c.next.start) : c.visits ? plural(c.visits, t('визит|визита|визитов')) : t('нет визитов')}</div></div>
        <span class="chev">${icon('chevron', 'ic-sm')}</span>
      </button>`).join('')}</div>
      <p class="fine center">${plural(list.length, t('клиент|клиента|клиентов'))}</p>${q ? '' : importButton()}`;
  }

  function chatRows() {
    if (!S.chats.length) return emptyState('cat', t('Пока нет сообщений'), t('Написать первым можно из карточки клиента.'));
    return `<div class="group people">${S.chats.map((c) => `<button class="row" data-act="open-chat" data-id="${c.id}" data-name="${esc(c.name)}">
        ${avatar(c.name)}
        <div class="row-main"><div class="chat-top"><span class="row-title">${esc(c.name)}</span><time>${chatWhen(c.at)}</time></div>
          <div class="chat-top"><span class="row-sub">${c.block ? t('Заблокирован') : (c.mine ? t('Вы: ') : '') + esc(c.text)}</span>${c.unread ? `<b class="count">${c.unread}</b>` : ''}</div></div>
      </button>`).join('')}</div>`;
  }

  // ── перенос клиентов из заметок ───────────────────────────────────────
  // мастер вставляет список как есть; сервер сначала показывает, что понял, и только потом сохраняет

  let importText = '';   // закрыли окно случайно — текст не пропадёт
  const importButton = () => (S.boot.account && S.boot.account.subscription.state !== 'over' ? `<button class="btn soft after" data-act="import">${icon('note', 'ic-sm')}${t('Перенести из заметок')}</button>` : '');
  function openImport() {
    haptic.tap();
    S.import = { sheet: openSheet({ title: t('Перенос клиентов'), body: '' }), service: '', rows: [] };
    importEdit();
  }
  function importEdit() {
    const { sheet } = S.import;
    sheet.set('body', `<label class="group note import"><textarea id="im-text" maxlength="20000" placeholder="${esc(t('Аня, 15 января, 14:00, маникюр\nОля 16.01 в 12 педикюр 30 €\nКатя +357 99 123456, аллергия на лак'))}">${esc(importText)}</textarea></label>
      <p class="fine">${t('Вставьте список как есть: из заметок, переписки или таблицы. Каждый клиент с новой строки. Бот сам найдёт имена, телефоны, даты и услуги.')}</p>`);
    sheet.set('foot', `<button class="btn primary" id="im-check" data-act="import-check">${t('Проверить')}</button>`);
    const el = $('#im-text', sheet.el), ready = () => { importText = el.value; $('#im-check', sheet.el).disabled = !importText.trim(); };
    el.addEventListener('input', ready);
    ready();
  }
  async function importCheck(btn, save = false) {
    const im = S.import;
    if (btn) btn.classList.add('loading');
    try {
      im.rows = (await api('/account/import', { method: 'POST', body: { text: importText, service: im.service, save } })).rows;
    } catch (e) { if (btn) btn.classList.remove('loading'); return handleError(e); }
    haptic.ok();
    if (!save) return importShow();
    importText = '';
    closeSheet();
    await reloadAll().catch(handleError);
    openSheet({
      title: t('Готово'),
      body: `<p class="lead">${t('Клиенты в Zabook. Отправьте им ссылку: кто запишется по ней, тому бот сам напомнит о визите.')}</p>`,
      foot: `<button class="btn primary" data-act="copy-link">${icon('copy', 'ic-sm')}<span>${t('Скопировать ссылку')}</span></button><button class="btn soft" data-act="close-sheet">${t('Готово')}</button>`,
    });
  }
  function importShow() {
    const { sheet, rows, service } = S.import;
    const of = (kind) => rows.filter((r) => r.kind === kind && !r.problem);
    const [visits, past, clients, same] = ['visit', 'past', 'client', 'same'].map(of), odd = rows.filter((r) => r.problem);
    const line = (r) => `<div class="row"><div class="row-main"><div class="row-title">${esc(r.name)}</div>
        <div class="row-sub">${[r.kind === 'visit' ? `${dayShort(r.day)}, ${hm(r.start)}` : r.kind === 'past' ? dm(r.day) : '', r.kind === 'client' ? esc(r.phone) : esc(r.title), esc(r.note)].filter(Boolean).join(' · ') || t('только имя')}</div></div>
        ${r.kind === 'client' ? '' : `<span class="row-value">${money(r.price)}</span>`}</div>`;
    const block = (title, list, draw = line) => (list.length ? `<div class="sec-title">${title} <span class="hint">${list.length}</span></div><div class="group">${list.map(draw).join('')}</div>` : '');
    const guess = [...visits, ...past].some((r) => r.guessed)
      ? `<div class="group">${pick(t('Если услуги нет в строке'), 'im-svc', S.boot.account.services.map((s) => `<option value="${s.id}" ${String(s.id) === service ? 'selected' : ''}>${esc(s.title)}</option>`).join(''))}</div>` : '';
    const n = visits.length + past.length + clients.length + odd.filter((r) => r.kind === 'client').length;
    sheet.set('body', `${guess}${block(t('Проверьте'), odd, (r) => `<div class="row"><div class="row-main"><div class="row-title wrap">${esc(r.line)}</div><div class="row-sub amber">${esc(r.problem)}</div></div></div>`)}
      ${block(t('Будущие записи'), visits)}${block(t('Прошлые визиты'), past)}${block(t('Клиенты'), clients)}
      ${same.length ? `<p class="fine">${t('Уже есть в Zabook: {names}', { names: esc(same.map((r) => r.name).join(', ')) })}</p>` : ''}
      ${rows.length ? '' : emptyState('note', t('Клиентов не нашли'), t('Каждый клиент — с новой строки, имя обязательно.'))}`);
    const back = `<button class="btn soft" data-act="import-edit">${t('Исправить')}</button>`;
    sheet.set('foot', n ? `<div class="btn-row">${back}<button class="btn primary" data-act="import-save">${t('Перенести: {n}', { n })}</button></div>` : back);
    const sel = $('#im-svc', sheet.el);
    if (sel) sel.addEventListener('change', () => { S.import.service = sel.value; importCheck(); });
  }

  // ── «Заполнить окошки»: позвать на свободный день тех, кому пора ──────

  async function openFill(day) {
    haptic.tap();
    const sheet = openSheet({ title: t('Заполнить окошки'), body: '<div class="sk" style="height:220px"></div>' });
    let f;
    try { f = await api(`/account/fill?day=${day}`); } catch (e) { closeSheet(); return handleError(e); }
    const d = S.days.find((x) => x.day === day), n = f.clients.length;
    if (!n) {
      return sheet.set('body', emptyState('cat', t('Пока некого звать'), f.others ? t('Остальные клиенты были недавно, уже записаны или получали приглашение на этой неделе.') : t('Бот может написать тем, кто уже записывался по вашей ссылке. Здесь они появятся сами.'),
        `<button class="btn soft" data-act="story">${icon('window', 'ic-sm')}${t('Показать окошки в сторис')}</button>`));
    }
    sheet.set('body', `<div class="when"><b>${dayLong(day)}</b><span>${t('свободно {times}', { times: d.free.map(([s, e]) => `<span class="nb">${range(s, e)}</span>`).join(', ') })}</span></div>
      <div class="sec-title">${t('Кому пора прийти')} <span class="hint">${n}</span></div>
      <div class="group people">${f.clients.map((c) => `<div class="row">${avatar(c.name)}<div class="row-main"><div class="row-title">${esc(c.name)}</div><div class="row-sub">${esc(c.title)}</div></div><span class="row-value">${dm(c.last)}</span></div>`).join('')}</div>
      <p class="fine">${t('Бот пришлёт каждому свободное время с кнопками. Кто нажмёт, тот и записан, а вы подтвердите. Одному человеку пишем не чаще раза в неделю.')}</p>
      ${f.awake ? '' : `<p class="fine amber">${t('Сейчас клиентам писать поздно. Нажмите между 9:00 и 21:00.')}</p>`}`);
    sheet.set('foot', `<button class="btn primary" data-act="fill-send" data-day="${day}" ${f.awake ? '' : 'disabled'}>${icon('horn', 'ic-sm')}${t('Позвать {people}', { people: plural(n, t('клиента|клиентов|клиентов')) })}</button>`);
  }
  async function sendFill(btn) {
    btn.classList.add('loading');
    try {
      const { sent } = await api('/account/fill', { method: 'POST', body: { day: btn.dataset.day } });
      haptic.ok();
      closeSheet();
      toast(sent ? t('Приглашения отправлены: {n}. Ответы придут сюда и в бот.', { n: sent }) : t('Не получилось: клиенты не получают сообщения от бота.'));
    } catch (e) { btn.classList.remove('loading'); handleError(e); }
  }

  // ── экран «График» ────────────────────────────────────────────────────

  const halves = (from, to) => { const out = []; for (let m = from; m <= to; m += 30) out.push(m); return out; };
  const clock = (list, selected) => list.map((m) => `<option value="${m}" ${m === selected ? 'selected' : ''}>${hm(m)}</option>`).join('');
  const timeOptions = (from, to, selected) => clock(halves(from, to), selected);

  // Рабочий день — это часы и перерывы: { hours: [с, до], breaks: [[с, до]] }, выходной — null.
  // Обычная неделя задаётся один раз, а у любой даты может быть своё время
  const copyShift = (p) => p && { hours: [...p.hours], breaks: p.breaks.map((x) => [...x]) };
  const shiftOf = (wd) => { const sc = S.schedule; return sc.weekly[wd] && { hours: sc.weekly[wd], breaks: sc.breaks[wd] }; };
  const shiftAt = (d) => d.hours && { hours: d.hours, breaks: d.breaks };
  const sameShift = (a, b) => JSON.stringify(a && [a.hours, a.breaks]) === JSON.stringify(b && [b.hours, b.breaks]);
  const dateOf = (day) => S.schedule.days.find((x) => x.day === day);

  // до скольки может идти перерыв: до следующего или до конца дня
  const breakLimit = (p, i, start) => Math.min(p.hours[1], ...p.breaks.filter(([s], k) => k !== Number(i) && s > start).map(([s]) => s));
  // новый перерыв — обед, а если он занят, другое свободное время
  function freeBreak(p) {
    const [a, b] = p.hours;
    const fits = (s, len) => s > a && s + len < b && p.breaks.every(([x, y]) => s > y || s + len < x);
    for (const len of [60, 30]) {
      const s = [780, 720, 840, 960, ...halves(a, b - len)].find((m) => fits(m, len));
      if (s != null) return [s, s + len];
    }
    return null;
  }

  // чьё время меняем: дата, 'week' — обычная неделя, 'wd5' — день недели со своим временем
  const timePick = (who, part, list, value, label, i = '') => `<span class="sel-wrap"><select data-change="shift" data-who="${who}" data-part="${part}" data-i="${i}" aria-label="${label}">${clock(list, value)}</select></span>`;
  const hoursPick = ({ hours: [a, b] }, who) => `<div class="span">${timePick(who, 'open', halves(Math.min(300, a), 1380), a, t('Начало'))}<i>–</i>${timePick(who, 'close', halves(a + 60, 1440), b, t('Конец'))}</div>`;
  const hoursRow = (p, who) => `<div class="row shift"><div class="row-title">${t('Время')}</div>${hoursPick(p, who)}</div>`;
  function breakRows(p, who) {
    const [a, b] = p.hours;
    return p.breaks.map(([s, e], i) => {
      const from = halves(a, b - 30).filter((m) => !p.breaks.some(([x, y], k) => k !== i && x <= m && m < y));
      const to = halves(s + 30, breakLimit(p, i, s)).filter((m) => !(s === a && m === b));
      return `<div class="row shift"><div class="row-title">${t('Перерыв')}</div><button class="brk-x" data-act="brk-del" data-who="${who}" data-i="${i}" aria-label="${t('Убрать перерыв {range}', { range: range(s, e) })}">${icon('x', 'ic-xs')}</button>
          <div class="span">${timePick(who, 'from', from, s, t('Начало перерыва'), i)}<i>–</i>${timePick(who, 'to', to, e, t('Конец перерыва'), i)}</div></div>`;
    }).join('') + (p.breaks.length < 6 && freeBreak(p) ? `<button class="row" data-act="brk-add" data-who="${who}"><div class="row-title accent">${t('Добавить перерыв')}</div></button>` : '');
  }

  // рабочие дни недели с одинаковым временем вместе: [{ p, days: [0, 1, 2] }]
  function weekGroups(key) {
    const groups = [];
    WD().forEach((w, wd) => {
      const p = shiftOf(wd), g = p && groups.find((x) => key(x.p) === key(p));
      if (g) g.days.push(wd); else if (p) groups.push({ p, days: [wd] });
    });
    return groups;
  }
  // «Пн–Пт, Вс»
  function dayWords(days) {
    const runs = [];
    for (const wd of days) { const last = runs[runs.length - 1]; if (last && last[last.length - 1] === wd - 1) last.push(wd); else runs.push([wd]); }
    return runs.map((r) => (r.length > 2 ? `${WD()[r[0]]}–${WD()[r[r.length - 1]]}` : r.map((wd) => WD()[wd]).join(', '))).join(', ');
  }
  // «Пн–Пт 10:00–19:00», «Сб 10:00–16:00» и «Перерыв 13:00–14:00» — каждое своей строкой
  function weekWords() {
    const hours = weekGroups((p) => String(p.hours)), rest = weekGroups((p) => String(p.breaks)).filter(({ p }) => p.breaks.length);
    const all = rest.length === 1 && rest[0].days.length === hours.reduce((n, g) => n + g.days.length, 0);
    return `${hours.map(({ p, days }) => `<div class="row-title">${dayWords(days)} ${range(...p.hours)}</div>`).join('') || `<div class="row-title">${t('Все дни выходные')}</div>`}
      ${rest.length ? `<div class="row-sub wrap">${t('Перерыв')} ${rest.map(({ p, days }) => `<span class="nb">${all ? '' : dayWords(days) + ' '}${p.breaks.map((x) => range(...x)).join(', ')}</span>`).join(' · ')}</div>` : ''}`;
  }

  // На экране только два ответа: как работаю обычно и какие дни особенные. Часы дня открываются нажатием
  function viewSchedule() {
    const sc = S.schedule;
    const head = `<header class="hero">${heroTop(t('Кабинет мастера'))}<h1 class="hero-title">${t('График')}</h1></header>`;
    if (!sc) return `<section class="page">${head}<div class="sk" style="height:460px"></div></section>`;
    return `<section class="page">${head}
      <div class="sec-title first">${t('Обычно работаю')}</div>
      <div class="group"><button class="row" data-act="week-edit"><div class="row-main">${weekWords()}</div><span class="row-value accent">${t('Изменить')}</span></button></div>
      <div class="sec-title"><span>${t('Выходной или другое время?')}<br>${t('Нажмите на день')}</span></div>
      <div class="group cal">${calendar(sc.days)}</div>
      ${sc.sandbox ? `<div class="group after"><button class="row" data-act="sched-reset"><div class="row-main"><div class="row-title accent">${t('Вернуть исходный график')}</div></div></button></div>
      <p class="fine">${t('Демо-режим: это ваша копия графика, другие люди её не видят. Закройте время и запишитесь как клиент: в боте оно пропадёт.')}</p>` : ''}
    </section>`;
  }

  // закрашенная дата — рабочая, точка — в этот день другое время; под календарём это подписано
  function calendar(all) {
    const days = S.monthOpen ? all : all.slice(0, S.boot.booking_days);
    const cells = WD().map((w) => `<div class="cal-wd">${w}</div>`);
    for (let i = 0; i < weekday(days[0].day); i++) cells.push('<div class="cal-cell blank"></div>');
    let prevMonth = null, dots = false;
    for (const d of days) {
      const dt = toDate(d.day), own = !!d.hours && !sameShift(shiftAt(d), shiftOf(weekday(d.day)));
      const month = prevMonth !== null && dt.getUTCMonth() !== prevMonth ? `<span class="cal-month">${MONTHS_SHORT()[dt.getUTCMonth()]}</span>` : '';
      prevMonth = dt.getUTCMonth();
      dots = dots || own;
      const cls = [d.hours ? 'on' : '', d.day === S.boot.today ? 'today' : '', own ? 'own' : ''].filter(Boolean).join(' ');
      cells.push(`<button class="cal-cell ${cls}" data-act="cal-day" data-day="${d.day}" aria-label="${dayLong(d.day)}, ${d.hours ? range(...d.hours) : t('Выходной')}"><span>${dt.getUTCDate()}</span>${month}</button>`);
    }
    const more = all.length > S.boot.booking_days ? `<button class="cal-more ${S.monthOpen ? 'up' : ''}" data-act="cal-more" aria-expanded="${!!S.monthOpen}" aria-label="${S.monthOpen ? t('Свернуть') : t('Показать месяц')}">${icon('chevron', 'ic-sm')}</button>` : '';
    return `<div class="cal-grid">${cells.join('')}</div>
      <div class="cal-foot"><div class="cal-key"><span class="on">${t('Работаю')}</span><span>${t('Выходной')}</span>${dots ? `<span class="on own">${t('Другое время')}</span>` : ''}</div>${more}</div>`;
  }

  // Один день открывается снизу: работаю или нет, часы, перерыв. Отличается от обычного — видно, только в эту дату или всегда
  const EVERY = () => t('Каждый понедельник|Каждый вторник|Каждую среду|Каждый четверг|Каждую пятницу|Каждую субботу|Каждое воскресенье').split('|');
  let every = null;   // «Каждый вторник»: здесь то, что было до него, чтобы вернуть
  function dayPanel(day) {
    const p = shiftAt(dateOf(day)), wd = weekday(day);
    const two = (act, now, yes, no) => `<div class="seg big" role="group">${[[true, yes], [false, no]].map(([v, label]) => `<button class="${v === now ? 'on' : ''}" data-act="${act}" data-day="${day}" data-on="${v ? 1 : ''}" aria-pressed="${v === now}">${label}</button>`).join('')}</div>`;
    return `<div class="day-panel">${two('day-set', !!p, t('Работаю'), t('Выходной'))}
      ${p ? `<div class="group">${hoursRow(p, day)}${breakRows(p, day)}</div>` : ''}
      ${every || !sameShift(p, shiftOf(wd)) ? two('day-once', !every, t('Только {day}', { day: dmLong(day) }), EVERY()[wd]) : ''}</div>`;
  }
  // «Каждый вторник» меняет и обычную неделю, «Только 29 декабря» возвращает её и другие даты как были
  function repeatDay(day, on) {
    if (on === !!every) return;
    const wd = weekday(day), p = copyShift(shiftAt(dateOf(day)));
    if (on) {
      const usual = copyShift(shiftOf(wd));
      every = { usual, own: S.schedule.days.filter((d) => weekday(d.day) === wd && d.day !== day && !sameShift(shiftAt(d), usual)).map((d) => [d.day, copyShift(shiftAt(d))]) };
      return changeDay(day, p);
    }
    const was = every;
    every = null;
    changeWeek((w) => { w.days[wd] = was.usual; });
    for (const [d, shift] of was.own) changeDay(d, shift);
    return changeDay(day, p);
  }

  // Обычная неделя — три вопроса. У дня недели может быть своё время: строка с крестиком, как перерыв
  const ownWd = new Set();   // день выбрали, а время ещё не поменяли
  function weekPanel() {
    const sc = S.schedule, work = WD().map((w, wd) => wd).filter((wd) => shiftOf(wd));
    const own = work.filter((wd) => ownWd.has(wd) || !sameShift(shiftOf(wd), sc.usual)), rest = work.filter((wd) => !own.includes(wd));
    const breaks = (p) => (String(p.breaks) === String(clipBreaks(sc.usual.breaks, p.hours)) ? '' : `<div class="row-sub">${p.breaks.length ? `${t('Перерыв')} ${p.breaks.map((x) => range(...x)).join(', ')}` : t('Без перерыва')}</div>`);
    return `<div class="sec-title first">${t('В какие дни работаете?')}</div>
      <div class="wdays">${WD().map((w, wd) => `<button class="${sc.weekly[wd] ? 'on' : ''}" data-act="wk-day" data-wd="${wd}" aria-label="${WD_FULL()[wd]}" aria-pressed="${!!sc.weekly[wd]}">${w}</button>`).join('')}</div>
      <div class="sec-title">${t('Со скольки и до скольки?')}</div><div class="group">${hoursRow(sc.usual, 'week')}
      ${own.map((wd) => `<div class="row shift"><div><div class="row-title">${WD_FULL()[wd]}</div>${breaks(shiftOf(wd))}</div>
        <button class="brk-x" data-act="wd-usual" data-wd="${wd}" aria-label="${t('Как в остальные дни')}">${icon('x', 'ic-xs')}</button>${hoursPick(shiftOf(wd), `wd${wd}`)}</div>`).join('')}
      ${rest.length && work.length > 1 ? `<label class="row pick-row"><div class="row-title accent">${t('Другое время в какой-то день')}</div><select data-change="wd-own" aria-label="${t('Другое время в какой-то день')}"><option value="">${t('Выберите день')}</option>${rest.map((wd) => `<option value="${wd}">${WD_FULL()[wd]}</option>`).join('')}</select></label>` : ''}</div>
      <div class="sec-title">${t('Когда перерыв?')}</div><div class="group">${breakRows(sc.usual, 'week')}</div>`;
  }

  // Меняем копию недели и отправляем целиком. Даты без своего времени меняются вместе с ней
  function changeWeek(fn) {
    const sc = S.schedule, was = sc.weekly.map((h, wd) => copyShift(shiftOf(wd))), week = { usual: copyShift(sc.usual), days: was.map(copyShift) };
    fn(week);
    for (const d of sc.days) { const wd = weekday(d.day); if (sameShift(shiftAt(d), was[wd])) putShift(d, week.days[wd]); }
    sc.usual = week.usual;
    sc.weekly = week.days.map((p) => p && p.hours);
    sc.breaks = week.days.map((p) => (p ? p.breaks : []));
    saveSchedule('week', '/schedule/week', week);
  }
  const putShift = (d, p) => { d.hours = p && [...p.hours]; d.breaks = p ? p.breaks.map((x) => [...x]) : []; };
  function changeDay(day, shift) {
    if (every) changeWeek((w) => { w.days[weekday(day)] = copyShift(shift); });
    putShift(dateOf(day), shift);
    saveSchedule(day, '/schedule/day', { day, shift });
  }

  // перерывы, которые вышли за новые часы, обрезаем
  const clipBreaks = (list, [a, b]) => list.map(([s, e]) => [Math.max(s, a), Math.min(e, b)]).filter(([s, e]) => e > s && !(s === a && e === b)).sort((x, y) => x[0] - y[0]);
  function changeShift(who, fn) {
    const wd = who.startsWith('wd') ? Number(who.slice(2)) : null;
    const next = copyShift(who === 'week' ? S.schedule.usual : wd !== null ? shiftOf(wd) : shiftAt(dateOf(who)));
    fn(next);
    next.breaks = clipBreaks(next.breaks, next.hours);
    if (wd !== null) return changeWeek((w) => { w.days[wd] = next; });
    if (who !== 'week') return changeDay(who, next);
    return changeWeek((w) => {   // у дня недели со своим временем часы остаются, а общий перерыв меняется и у него
      const shared = (p) => String(p.breaks) === String(clipBreaks(w.usual.breaks, p.hours));
      w.days = w.days.map((p) => p && (sameShift(p, w.usual) ? copyShift(next) : shared(p) ? { hours: p.hours, breaks: clipBreaks(next.breaks, p.hours) } : p));
      w.usual = next;
    });
  }
  function shiftPick(el) {
    const { who, part, i } = el.dataset, v = Number(el.value);
    changeShift(who, (p) => {
      const [a, b] = p.hours, brk = p.breaks[i];
      if (part === 'open') p.hours = [v, v + 60 > b ? Math.min(1440, v + b - a) : b];
      if (part === 'close') p.hours[1] = v;
      if (part === 'from') p.breaks[i] = [v, Math.min(v + brk[1] - brk[0], breakLimit(p, i, v))];   // перерыв переезжает целиком
      if (part === 'to') brk[1] = v;
    });
  }

  // выключатель дня. Включили обратно — часы те же, что были; у выходного дня недели — обычные
  const lastShift = {};
  async function switchDay(day, on) {
    const d = dateOf(day);
    if (on) return changeDay(day, copyShift(lastShift[day] || shiftOf(weekday(day)) || S.schedule.usual));
    if (d.bookings && !(await confirmDialog(t('На этот день уже есть записи: {n}. Они останутся, а новые клиенты записаться не смогут. Сделать выходным?', { n: d.bookings })))) return drawSchedule();
    lastShift[day] = copyShift(shiftAt(d));
    return changeDay(day, null);
  }

  async function openDaySheet(day) {
    haptic.tap();
    if (!S.schedule) {
      try { await loadSchedule(); } catch (e) { return handleError(e); }
    }
    every = null;
    S.daySheet = openSheet({ title: dayLong(day), body: dayPanel(day), foot: `<button class="btn primary" data-act="close-sheet">${t('Готово')}</button>`,
      onClose: () => { every = null; if (S.tab === 'home' && S.daysStale) refreshTab('home'); } });
    S.daySheet.draw = () => dayPanel(day);
  }
  function openWeekSheet() {
    haptic.tap();
    ownWd.clear();
    S.daySheet = openSheet({ title: t('Обычно работаю'), body: weekPanel(), foot: `<button class="btn primary" data-act="close-sheet">${t('Готово')}</button>` });
    S.daySheet.draw = weekPanel;
  }

  function drawSchedule() {
    if (stack.includes(S.daySheet)) morph($('.sheet-body', S.daySheet.el), S.daySheet.draw());
    if (S.tab !== 'schedule') return;
    if ($('.cal')) morph($('#view'), viewSchedule()); else render();
  }

  // Нажатие видно сразу, сервер догоняет: правки уходят по одной, из нескольких подряд про один день — последняя.
  // Пропала связь — пробуем ещё; не вышло совсем — возвращаем то, что сервер подтвердил
  const unsent = new Map();
  let sending = null, schedTurn = 0;
  function saveSchedule(key, path, body) {
    schedTurn += 1;
    S.daysStale = true;
    if (key !== 'week') unsent.delete(key);   // дата — всегда после недели: сервер сравнивает её с новой неделей
    unsent.set(key, { path, body });
    haptic.select();
    drawSchedule();
    sending = sending || sendSchedule().finally(() => { sending = null; });
    return sending;
  }
  async function sendSchedule() {
    try {
      while (unsent.size) {
        const [key, { path, body }] = unsent.entries().next().value;
        unsent.delete(key);
        const sc = await insist(() => api(path, { method: 'PUT', body, limit: 7000 }));
        S.scheduleSure = JSON.stringify(sc);
      }
      setSchedule(JSON.parse(S.scheduleSure));
      toast(t('Сохранено'));
      haptic.ok();
    } catch (e) {
      unsent.clear();
      setSchedule(JSON.parse(S.scheduleSure));
      handleError(e);
    }
    S.daysStale = true;
    drawSchedule();
    if (S.tab === 'home' && !stack.length) refreshTab('home');
  }
  async function insist(send) {
    for (const pause of [500, 1500, 3000]) {
      try { return await send(); } catch (e) {
        if (e.status) throw e;   // сервер ответил отказом — повторять незачем
        toast(t('Плохая связь, пробуем ещё раз…'));
        await new Promise((ok) => setTimeout(ok, pause));
      }
    }
    return send();
  }

  // ── клавиатура ────────────────────────────────────────────────────────
  // Telegram на айфоне сообщает новую высоту сразу, а страницу сжимает только через 0,4 с, и если поле к этому
  // времени закрыто клавиатурой, дёргает всю страницу. Поэтому не ждём: сами поднимаем окно вместе с клавиатурой.
  // line — докуда страница видна (ниже — клавиатура). Все размеры в app.css считаются от --page и --kb так, что
  // место на экране зависит только от line: когда страница сожмётся, ничего не сдвинется.
  const kb = { line: 0, to: 0, full: 0, width: 0, run: 0, at: 0 };
  const typingIn = () => {
    const el = document.activeElement;
    return el && (el.tagName === 'TEXTAREA' || (el.tagName === 'INPUT' && !/^(checkbox|radio|range|button|color|file)$/.test(el.type))) ? el : null;
  };
  const onIphone = () => /^ios/.test((tg && tg.platform) || '');

  function seenLine(inner) {
    const vv = window.visualViewport, byPhone = vv ? vv.offsetTop + vv.height : inner;
    if (!onIphone()) return Math.min(inner, byPhone);
    const line = Math.min(inner, tg.viewportStableHeight || inner);
    // visualViewport на айфоне опаздывает на полсекунды; нужен, только если Telegram о клавиатуре не сказал
    return line > kb.full - 100 && typingIn() && Date.now() - kb.at > 700 && byPhone < line - 100 ? byPhone : line;
  }

  function drawLine(y) {
    const inner = window.innerHeight, style = document.documentElement.style;
    kb.line = Math.min(y, inner);
    style.setProperty('--page', `${inner}px`);
    style.setProperty('--kb', `${inner - kb.line}px`);
  }

  function moveLine() {
    const inner = window.innerHeight, low = chat && chatGap(chat);
    if (kb.width !== window.innerWidth) { kb.width = window.innerWidth; kb.full = 0; kb.line = kb.to = inner; }   // повернули телефон
    drawLine(kb.line);
    const to = seenLine(inner);
    kb.full = Math.max(kb.full, to);
    const up = kb.full - to > 100;
    document.body.classList.toggle('typing', up && (!!typingIn() || document.body.classList.contains('typing')));
    if (Math.abs(to - kb.to) < 1 && (kb.run || Math.abs(to - kb.line) < 1)) return keepSeen(low);
    kb.to = to;
    cancelAnimationFrame(kb.run);
    const from = kb.line, start = performance.now();
    const step = (now) => {
      const x = Math.min(1, Math.max(0, now - start) / 280);
      drawLine(kb.to + (from - kb.to) * (1 - x) ** 3);
      keepSeen(low);
      kb.run = x < 1 ? requestAnimationFrame(step) : 0;
    };
    if (Math.abs(to - from) < 60 || document.hidden) { kb.run = 0; drawLine(to); keepSeen(low); } else kb.run = requestAnimationFrame(step);
  }

  // пока окно двигается: переписка стоит на том же сообщении, а поле, куда пишут, остаётся на виду
  function keepSeen(low) {
    if (chat && low != null) chat.body.scrollTop = chat.body.scrollHeight - chat.body.clientHeight - low;
    const el = document.body.classList.contains('typing') && typingIn();
    if (!el) return;
    const box = (el.closest('.note, .fr, .price, .search label') || el).getBoundingClientRect(), body = el.closest('.sheet-body');
    if (el.closest('.composer')) return;
    if (body) {
      const seen = body.getBoundingClientRect(), under = box.bottom + 12 - seen.bottom, over = seen.top + 8 - box.top;
      if (under > 0) body.scrollTop += Math.min(under, -over > 0 ? -over : 0); else if (over > 0) body.scrollTop -= over;
    } else if (!el.closest('.sheet')) {
      const bar = $('.cta-bar.show'), edge = bar ? Math.min(kb.line, bar.getBoundingClientRect().top) : kb.line;
      const under = box.bottom + 16 - edge;
      if (under > 0) window.scrollBy(0, Math.min(under, Math.max(0, box.top - 8)));
    }
  }

  function watchKeyboard() {
    kb.line = kb.to = kb.full = window.innerHeight;
    kb.width = window.innerWidth;
    moveLine();
    window.addEventListener('resize', moveLine);
    if (window.visualViewport) window.visualViewport.addEventListener('resize', moveLine);
    if (tg) tg.onEvent('viewportChanged', moveLine);
    document.addEventListener('focusin', () => {
      if (!typingIn()) return;
      kb.at = Date.now();
      requestAnimationFrame(() => keepSeen(null));   // клавиатура уже открыта, перешли в соседнее поле
      setTimeout(moveLine, 750);
    });
    document.addEventListener('input', () => keepSeen(null));   // поле выросло на строку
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
      <div class="sheet-head"><h2 class="sheet-title">${title}</h2><button class="nav-btn round sheet-close" data-act="close-sheet" aria-label="${t('Закрыть')}">${icon('x')}</button></div>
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
    setTimeout(() => { sheet.el.remove(); sheet.backdrop.remove(); }, 420);
    if (!stack.length) document.body.classList.remove('sheet-open');
    syncBackButton();
    if (sheet.onClose) sheet.onClose();
  }

  function syncBackButton() {
    if (!has('6.1')) return;
    if (stack.length || W || clCanGoBack()) tg.BackButton.show(); else tg.BackButton.hide();
  }

  function onBack() {
    if (stack.length) closeSheet();
    else if (W) wizBack();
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

  // чего нет, того и не показываем: клиенту, записанному по телефону, в приложении не написать
  function contactButtons(c) {
    const buttons = [
      c.phone ? `<a class="cbtn" ${phoneHref(c.phone)}>${icon('phone')}${t('Позвонить')}</a>` : '',
      c.chat ? `<button class="cbtn" data-act="write-client" data-booking="${c.chat}" data-name="${esc(c.name)}">${icon('chat')}${t('Написать')}</button>`
        : c.username ? `<button class="cbtn" data-act="open-tg" data-url="https://t.me/${esc(c.username)}">${icon('chat')}${t('Написать')}</button>` : '',
      c.phone ? `<button class="cbtn" data-act="copy" data-text="${esc(c.phone)}">${icon('copy')}${t('Номер')}</button>` : '',
    ].join('');
    return buttons && `<div class="contacts">${buttons}</div>`;
  }

  function openBooking(id) {
    const b = S.bookings.get(id);
    if (!b) return;
    haptic.tap();
    const future = b.day > S.boot.today || (b.day === S.boot.today && b.end > nowMin());
    const notes = [];
    if (b.sample) notes.push(t('Это пример записи, им управлять нельзя.'));
    const missed = b.status === 'pending' && isOver(b);
    if (missed) notes.push(t('На заявку не ответили до начала визита. Подтвердить её уже нельзя.'));
    if (b.status === 'cancelled' && b.cancelled_by === 'client' && future) notes.push(t('Клиент отменил визит. Это время снова свободно для записи.'));
    if (b.status === 'cancelled' && b.cancelled_by === 'unpaid') notes.push(t('Клиент не отметил перевод вовремя, и бот отменил запись.'));
    if (b.answer === 'coming') notes.push(t('На напоминание клиент ответил «Приду».'));
    if (b.source === 'wait') notes.push(t('Клиент ждал этот день и записался, как только освободилось время.'));
    if (b.source === 'return') notes.push(t('Бот позвал клиента снова, и он записался.'));
    if (b.source === 'fill') notes.push(t('Клиент записался по вашему приглашению на свободное время.'));
    if (b.no_shows && !b.no_show) notes.push(t('Раньше не пришёл: {times}', { times: plural(b.no_shows, t('раз|раза|раз')) }));
    if (b.source === 'import') notes.push(t('Перенесена из ваших заметок. Бот клиенту ничего не присылает.'));
    else if (b.manual) notes.push(t('Вы добавили эту запись сами. Бот клиенту ничего не присылает.'));
    else if (b.telegram && !b.sample && !missed && b.status === 'pending') notes.push(t('О вашем решении клиент узнает сразу, в Telegram.'));

    const body = `
      ${profile(b)}
      ${b.sample ? '' : contactButtons(b) + noteBox(b.client, b.note)}
      <div class="group">
        ${infoRow(t('День'), dayLong(b.day))}
        ${infoRow(t('Время'), range(b.start, b.end))}
        ${infoRow(t('Стоимость'), money(b.price, b.currency))}
        ${b.discount ? infoRow(t('Скидка по карте с лапками'), `${b.discount} %`) : ''}
        ${b.prepay && (needsPay(b) || b.prepay_state === 'got') ? infoRow(t('Предоплата'), `<span class="chip ${{ sent: 'amber', got: 'green' }[b.prepay_state] || ''}">${money(b.prepay, b.currency)} · ${{ asked: b.pay_until ? t('ждём до {until}', { until: payUntil(b) }) : t('ждём'), sent: t('клиент перевёл'), got: t('получена') }[b.prepay_state]}</span>`) : ''}
        ${infoRow(t('Статус'), statusChip(b))}
        ${infoRow(t('Услуги'), esc(b.title), true)}
      </div>
      ${notes.map((n) => `<p class="fine">${n}</p>`).join('')}`;

    let foot = '';
    if (b.can_manage && b.status === 'pending' && !missed) {
      foot = `<div class="btn-row">
        <button class="btn danger" data-act="decline" data-id="${b.id}">${t('Отклонить')}</button>
        <button class="btn primary" data-act="confirm" data-id="${b.id}">${needsPay(b) ? t('Деньги пришли') : t('Подтвердить')}</button></div>
        ${needsPay(b) ? `<button class="btn soft" data-act="confirm-free" data-id="${b.id}">${t('Подтвердить без предоплаты')}</button>` : ''}`;
    } else if (b.can_manage && b.status === 'confirmed') {
      const started = b.day < S.boot.today || (b.day === S.boot.today && b.start <= nowMin());
      foot = !started ? `<button class="btn danger" data-act="cancel" data-id="${b.id}">${t('Отменить запись')}</button>`
        : b.no_show ? `<button class="btn soft" data-act="came" data-id="${b.id}">${t('Клиент всё-таки был')}</button>`
          : `<button class="btn soft" data-act="no-show" data-id="${b.id}">${t('Клиент не пришёл')}</button>`;
    }
    enableNote(openSheet({ title: t('Запись #{id}', { id: b.id }), body, foot }));
  }

  // строка «подпись — значение»; длинное значение (адрес, услуги) идёт под подписью
  function infoRow(label, value, long = false) {
    return long
      ? `<div class="row long"><div class="row-main"><div class="row-sub">${label}</div><div class="row-title">${value}</div></div></div>`
      : `<div class="row"><div class="row-title">${label}</div><div class="row-value">${value}</div></div>`;
  }

  function profile(c) {
    return `<div class="profile">${avatar(c.name, 'lg')}<div class="profile-name">${esc(c.name)}</div>
      <div class="profile-sub">${esc(c.phone || t('без телефона'))}${c.username ? ` · <button data-act="open-tg" data-url="https://t.me/${esc(c.username)}">@${esc(c.username)}</button>` : ''}</div></div>`;
  }

  async function bookingAction(id, action, btn) {
    const b = S.bookings.get(id);
    const questions = {
      decline: t('Отклонить заявку? Клиент получит уведомление и сможет выбрать другое время.'),
      cancel: t('Отменить запись? Время освободится, клиент получит уведомление.'),
    };
    const paid = b && b.prepay && (b.prepay_state === 'sent' || b.prepay_state === 'got') ? ' ' + t('Клиент перевёл вам {sum}: верните их или договоритесь о другом времени.', { sum: money(b.prepay, b.currency) }) : '';
    if (questions[action] && !(await confirmDialog(questions[action] + paid))) return;
    if (btn) btn.classList.add('loading');
    try {
      const data = await api(`/bookings/${id}/${action}`, { method: 'POST' });
      remember([data.booking]);
      S.boot.stats = data.stats;
      haptic.ok();
      const asks = S.boot.account && S.boot.account.prepay;
      if (action === 'no-show' && asks && !asks.active) setTimeout(offerPrepay, 350);
      else toast({ confirm: t('Запись подтверждена'), 'confirm-free': t('Запись подтверждена'), decline: t('Заявка отклонена'), cancel: t('Запись отменена'), came: t('Исправлено'), 'no-show': asks ? t('Отмечено. В следующий раз попросим предоплату') : t('Отмечено') }[action]);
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

  // ── заметка о клиенте: видит только мастер ────────────────────────────
  // сохраняется сама, через секунду после последней буквы или когда окно закрыли

  const noteBox = (key, note) => `<label class="group note"><span class="note-top">${icon('note', 'ic-sm')}${t('Заметка')}<i id="note-state">${t('видите только вы')}</i></span>
      <textarea id="note" data-key="${esc(key)}" rows="1" maxlength="500" placeholder="${isMono() ? t('Что важно помнить о клиенте') : t('Аллергия, форма, номер цвета')}">${esc(note)}</textarea></label>`;
  const growNote = (el) => { el.style.height = 'auto'; el.style.height = `${el.scrollHeight}px`; };
  function enableNote(sheet) {
    const el = $('#note', sheet.el);
    if (!el) return;
    const key = el.dataset.key;
    let saved = el.value.trim(), timer;
    const save = async () => {
      clearTimeout(timer);
      const note = el.value.trim();
      if (note === saved) return;
      const was = saved;
      saved = note;
      try {
        await api('/clients/note', { method: 'PUT', body: { client: key, note } });
        for (const c of S.clients || []) if (c.key === key) c.note = note;
        for (const b of S.bookings.values()) if (b.client === key) b.note = note;
        $('#note-state', sheet.el).textContent = t('сохранено');
        if (S.tab === 'home') paintDay();
      } catch (e) { saved = was; handleError(e); }
    };
    growNote(el);
    el.addEventListener('input', () => { growNote(el); clearTimeout(timer); timer = setTimeout(save, 1000); });
    el.addEventListener('blur', save);
    sheet.onClose = save;
  }

  // ── карточка клиента ──────────────────────────────────────────────────

  function openClient(key) {
    const c = (S.clients || []).find((x) => x.key === key);
    if (!c) return;
    haptic.tap();
    const history = c.history.map((b) => `<button class="row" data-act="open-booking" data-id="${b.id}">
        <div class="row-main"><div class="row-title">${dayShort(b.day)}, ${hm(b.start)}</div><div class="row-sub">${esc(b.title)}</div></div>
        ${statusChip(b)}</button>`).join('');
    const body = `
      ${profile(c)}
      ${c.sample ? '' : contactButtons(c) + noteBox(c.key, c.note)}
      <div class="group">
        ${c.next ? infoRow(t('Ближайший визит'), whenShort(c.next.day, c.next.start)) : ''}
        ${c.last ? infoRow(t('Последний визит'), dm(c.last)) : ''}
        ${infoRow(t('Визитов'), c.visits)}
        ${infoRow(t('На сумму'), money(c.spent))}
        ${c.no_shows ? infoRow(t('Не пришёл'), `<span class="chip red">${plural(c.no_shows, t('раз|раза|раз'))}</span>`) : ''}
        ${c.paws ? infoRow(t('Карта с лапками'), `${pawMarks(c.paws, 'mini')}${c.paws.ready || c.paws.booked ? `<span class="row-note">${pawText(c.paws)}</span>` : ''}`) : ''}
      </div>
      ${history ? `<div class="sec-title">${t('История')}</div><div class="group">${history}</div>` : ''}`;
    const foot = c.sample ? '' : `<button class="btn primary" data-act="rebook" data-key="${esc(c.key)}">${t('Записать снова')}</button>`;
    enableNote(openSheet({ title: t('Клиент'), body, foot }));
  }

  // ── переписка клиента и мастера ───────────────────────────────────────
  // у мастера переписок много (/chats/7), у клиента одна — с мастером, который сейчас открыт (/client/chat)

  let chat = null;                 // открытая переписка
  const chatDrafts = {};           // не отправленное: закрыли окно случайно — текст не пропадёт
  const onScreen = () => !document.hidden && !(tg && tg.isActive === false);
  const onDesk = () => !/^(ios|android)/.test((tg && tg.platform) || '');
  const samePlain = (x, y) => x.replace(/\s+/g, ' ').trim() === y.replace(/\s+/g, ' ').trim();
  // время — по часам телефона, как в обычной переписке
  const localDay = (at) => { const d = new Date(at * 1000); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`; };
  const localTime = (at) => { const d = new Date(at * 1000); return hm(d.getHours() * 60 + d.getMinutes()); };
  function chatDay(at) {
    const day = localDay(at), today = localDay(Date.now() / 1000);
    return day === today ? t('Сегодня') : day === addDays(today, -1) ? t('Вчера') : dm(day);
  }
  const chatWhen = (at) => (localDay(at) === localDay(Date.now() / 1000) ? localTime(at) : chatDay(at));

  async function writeToClient(btn) {
    btn.classList.add('loading');
    try {
      openChat((await api('/chats', { method: 'POST', body: { booking: Number(btn.dataset.booking) } })).id, btn.dataset.name);
    } catch (e) { handleError(e); }
    btn.classList.remove('loading');
  }

  function openChat(id = 0, name = '', help = false) {
    if (chat) return;
    haptic.tap();
    const c = {
      help, path: help ? '/support' : id ? `/chats/${id}` : '/client/chat', key: help ? 'support' : `${S.boot.place}/${id}`,
      name: name || S.boot.salon.name, list: [], out: [], read: 0, foot: '', sending: Promise.resolve(),
    };
    c.sheet = openSheet({ title: '', body: '<div class="msgs" role="log"></div>', onClose: () => shutChat(c) });
    c.body = $('.sheet-body', c.sheet.el);
    c.sheet.el.classList.add('chat');
    if (!help) $('.sheet-head', c.sheet.el).insertAdjacentHTML('afterbegin',
      `<button class="nav-btn round sheet-close chat-more" data-act="chat-menu" aria-label="${t('Настройки чата')}">${icon('dots')}</button>`);
    c.body.addEventListener('scroll', () => { if (c.body.scrollTop < 80) chatOlder(c); }, { passive: true });
    chat = c;
    c.timer = setInterval(() => { if (onScreen()) chatPull(c); }, 2500);
    paintChat(c);
    chatPull(c);
  }

  // поддержка — такая же переписка, только без настроек чата: отвечает не мастер, а команда Zabook
  const openSupport = () => openChat(0, t('Поддержка'), true);

  function shutChat(c) {
    chat = null;
    clearInterval(c.timer);
    if (c.help) {
      S.boot.support = 0;
      $$('[data-act="support"] .count').forEach((el) => { el.hidden = true; });
      return;
    }
    if (S.mode === 'master') {
      if (S.clients) loadClients().then(() => { renderTabbar(); if (S.tab === 'clients' && !stack.length) render(); }).catch(() => {});
    } else checkUnread();
  }

  const chatGap = (c) => c.body.scrollHeight - c.body.scrollTop - c.body.clientHeight;   // сколько до последнего сообщения
  const chatIsLow = (c) => chatGap(c) < 90;

  async function chatPull(c) {
    if (c.busy) return;
    c.busy = true;
    const last = c.list.length ? c.list[c.list.length - 1].id : 0;
    try {
      const data = await api(c.path + (last ? `?after=${last}` : ''), { limit: 15000 });
      if (!last) c.more = data.more;
      Object.assign(c, { ready: true, name: data.name, read: data.read, block: data.block, refused: data.refused, muted: data.muted });
      const fresh = chatMerge(c, data.messages);
      if (last && fresh.some((m) => !m.mine)) haptic.select();
      paintChat(c);
    } catch (e) {
      if (e.status && e.status < 500) { c.sheet.close(); handleError(e); } else if (!c.ready && !c.told) { c.told = true; handleError(e); }
    }
    c.busy = false;
  }

  async function chatOlder(c) {
    if (!c.more || c.older || !c.list.length) return;
    c.older = true;
    try {
      const data = await api(`${c.path}?before=${c.list[0].id}`);
      c.more = data.more;
      const from = c.body.scrollHeight - c.body.scrollTop;
      chatMerge(c, data.messages);
      paintChat(c);
      c.body.scrollTop = c.body.scrollHeight - from;   // то, что читали, остаётся на месте
    } catch (e) { /* попробуем при следующей прокрутке */ }
    c.older = false;
  }

  // сообщения с сервера: каждое один раз. Своё могло дойти, а ответ потеряться — тогда убираем его из неотправленных
  function chatMerge(c, messages) {
    const known = new Set(c.list.map((m) => m.id)), fresh = messages.filter((m) => !known.has(m.id));
    for (const m of fresh) {
      const i = m.mine ? c.out.findIndex((x) => samePlain(x.text, m.text)) : -1;
      if (i >= 0) c.out.splice(i, 1);
    }
    c.list = [...c.list, ...fresh].sort((x, y) => x.id - y.id);
    return fresh;
  }

  const chatText = (s) => esc(s).replace(/https?:\/\/[^\s<]+[^\s<.,!?:;)]/g, (url) => `<button data-act="chat-link" data-url="${url}">${url}</button>`);

  function paintChat(c) {
    if (c !== chat) return;
    $('.sheet-title', c.sheet.el).textContent = c.name;
    let day = '', side = null;
    const rows = [...c.list, ...c.out].map((m) => {
      const label = chatDay(m.at), head = label === day ? '' : `<div class="msg-day">${label}</div>`;
      const next = !head && side === m.mine;
      day = label;
      side = m.mine;
      const mark = !m.mine ? '' : m.fail ? `<span class="msg-fail">!</span>` : icon(!m.id ? 'clock' : m.id <= c.read ? 'seen2' : 'seen1', 'ic-xs');
      return `${head}<div class="msg ${m.mine ? 'mine' : ''} ${next ? 'next' : ''}" ${m.fail ? `data-act="chat-retry" data-n="${m.n}"` : ''}>${chatText(m.text)}<span class="msg-at">${m.fail ? t('Не отправлено') : localTime(m.at)}${mark}</span></div>`;
    }).join('');
    const hint = () => (c.help ? [t('Что случилось?'), t('Ответ придёт сюда и в чат с ботом. Скриншот пришлите боту командой /support.')]
      : c.path === '/client/chat' ? [t('Напишите мастеру'), t('Можно спросить о времени, цене или услуге.')]
        : [t('Напишите клиенту'), t('Клиент получит сообщение от бота и ответит здесь.')]);
    const html = rows || (c.ready && !c.block && !c.refused ? `<div class="chat-empty">${emptyState('cat', ...hint())}</div>` : '');
    if (html !== c.html) {
      const low = chatIsLow(c);
      c.html = html;
      $('.msgs', c.sheet.el).innerHTML = html;
      if (low || c.jump) c.body.scrollTop = c.body.scrollHeight;
      c.jump = false;
    }
    const foot = c.block ? 'block' : c.refused ? 'refused' : 'write';
    if (foot === c.foot) return;
    c.foot = foot;
    c.sheet.set('foot', {
      block: `<p class="fine center">${t('Вы заблокировали этого человека')}</p><button class="btn soft" data-act="chat-block">${t('Разблокировать')}</button>`,
      refused: `<p class="fine center">${t('Этот человек не принимает ваши сообщения')}</p>`,
      write: `<div class="composer"><textarea rows="1" maxlength="1000" placeholder="${t('Сообщение')}" aria-label="${t('Сообщение')}"></textarea>
        <button class="chat-send" data-act="chat-send" aria-label="${t('Отправить')}" disabled>${icon('up')}</button></div>`,
    }[foot]);
    if (foot === 'write') enableComposer(c);
  }

  function enableComposer(c) {
    const box = $('textarea', c.sheet.el), btn = $('.chat-send', c.sheet.el);
    const fit = () => {
      const low = chatIsLow(c);
      box.style.height = 'auto';
      box.style.height = `${Math.min(box.scrollHeight, 132)}px`;
      btn.disabled = !box.value.trim();
      chatDrafts[c.key] = box.value;
      if (low) c.body.scrollTop = c.body.scrollHeight;
    };
    box.value = chatDrafts[c.key] || '';
    box.addEventListener('input', fit);
    box.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && onDesk()) { e.preventDefault(); chatSend(); } });
    btn.addEventListener('mousedown', (e) => e.preventDefault());   // клавиатура после отправки остаётся открытой
    fit();
    c.clear = () => { box.value = ''; fit(); };
    if (onDesk()) box.focus({ preventScroll: true });
  }

  let chatN = 0;
  function chatSend() {
    const c = chat, box = c && $('.composer textarea', c.sheet.el), text = box ? box.value.trim() : '';
    if (!text) return;
    haptic.tap();
    const m = { n: ++chatN, mine: true, text, at: Math.floor(Date.now() / 1000) };
    c.out.push(m);
    c.clear();
    c.jump = true;
    paintChat(c);
    c.sending = c.sending.then(() => chatPost(c, m));   // по очереди, чтобы порядок не перепутался
  }

  async function chatPost(c, m) {
    if (!c.out.includes(m)) return;   // уже дошло
    try {
      const { message } = await api(c.path, { method: 'POST', body: { text: m.text }, limit: 20000 });
      c.out = c.out.filter((x) => x !== m);
      if (!c.list.some((x) => x.id === message.id)) c.list = [...c.list, message].sort((x, y) => x.id - y.id);
      if (mayWrite === null) askToWrite();   // иначе бот не сможет сообщить об ответе
    } catch (e) {
      m.fail = true;
      handleError(e);
      if (e.status === 409) chatPull(c);
    }
    paintChat(c);
  }

  async function chatRetry(n) {
    const c = chat, m = c && c.out.find((x) => x.n === n);
    if (!m) return;
    delete m.fail;
    paintChat(c);
    await chatPull(c);   // вдруг оно всё-таки дошло
    c.sending = c.sending.then(() => chatPost(c, m));
  }

  function openChatMenu() {
    const c = chat;
    if (!c || !c.ready) return;
    haptic.tap();
    c.menu = openSheet({
      title: t('Настройки чата'),
      body: `<div class="group menu">
          <label class="row"><span class="role-ic">${icon('bell')}</span><div class="row-main"><div class="row-title">${t('Уведомления')}</div></div>
            <span class="switch"><input type="checkbox" data-change="chat-bell" ${c.muted ? '' : 'checked'}><span></span></span></label>
          <button class="row" data-act="chat-block"><span class="role-ic red">${icon('ban')}</span><div class="row-main"><div class="row-title red">${c.block ? t('Разблокировать') : t('Заблокировать')}</div></div></button>
          <button class="row" data-act="chat-delete"><span class="role-ic red">${icon('bin')}</span><div class="row-main"><div class="row-title red">${t('Удалить чат у себя')}</div></div></button>
        </div>
        <p class="fine">${t('У второго человека переписка останется.')}</p>`,
    });
  }

  async function chatPut(c, body) {
    try { await api(c.path, { method: 'PUT', body }); } catch (e) { handleError(e); return false; }
    haptic.ok();
    Object.assign(c, body);
    paintChat(c);
    return true;
  }
  async function chatBlock() {
    const c = chat;
    if (!c) return;
    if (!c.block && !await confirmDialog(c.path === '/client/chat' ? t('Заблокировать? Мастер не сможет вам писать. Напоминания о записях придут как обычно.')
      : t('Заблокировать? Клиент не сможет ни писать вам, ни записаться. Записи, которые уже есть, останутся.'))) return;
    if (await chatPut(c, { block: !c.block }) && c.menu) c.menu.close();
  }
  async function chatDelete() {
    const c = chat;
    if (!c || !await confirmDialog(t('Удалить чат? Он пропадёт только у вас.'))) return;
    try { await api(c.path, { method: 'DELETE' }); } catch (e) { return handleError(e); }
    delete chatDrafts[c.key];
    c.menu.close();
    c.sheet.close();
    haptic.ok();
    toast(t('Чат удалён у вас'));
  }

  // непрочитанное: цифра на вкладке появляется сама
  async function checkUnread() {
    if (!onScreen() || chat || W || !S.boot || !S.boot.place || !S.mode) return;
    const mine = S.mode === 'client', key = mine ? 'unread_mine' : 'unread', place = S.boot.place;
    const { unread } = await api(mine ? '/client/unread' : '/unread').catch(() => ({}));
    if (unread == null || S.boot.place !== place) return;
    const changed = S.boot[key] !== unread;
    S.boot[key] = unread;
    if (changed) renderTabbar();
    if (stack.length || W) return;
    if (!mine && S.tab === 'clients' && S.people === 'chats') refreshTab('clients');
    else if (changed && !$('#q:focus')) render();
  }

  // ── новая запись ──────────────────────────────────────────────────────

  function openNewBooking(pre = {}) {
    haptic.tap();
    if (!S.boot.salon.open) return openCabinet();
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
      <div class="sec-title first">${t('Услуги')}</div>
      <div class="group" id="nb-svc">${nbServices()}</div>
      <div class="sec-title">${t('День')}</div>
      <div class="strip" id="nb-days">${days.map((d) => `<button class="dchip ${d === nb.day ? 'sel' : ''} ${closedDays.has(d) ? 'weekend' : ''} ${d === S.boot.today ? 'today' : ''}" data-act="nb-day" data-day="${d}">
          <span class="dchip-wd">${WD()[weekday(d)]}</span><span class="dchip-num num">${dayNum(d)}</span></button>`).join('')}</div>
      <div class="sec-title">${t('Время')} <span class="hint" id="nb-dur"></span></div>
      <div id="nb-times"></div>
      <div class="sec-title">${t('Клиент')}</div>
      <div class="group fields">
        <input class="field" id="nb-name" placeholder="${t('Имя')}" autocomplete="off" value="${esc(pre.name || '')}" maxlength="60">
        <input class="field" id="nb-phone" type="tel" inputmode="tel" placeholder="${t('Телефон (необязательно)')}" value="${esc(pre.phone || '')}" maxlength="25">
      </div>
      <p class="fine">${t('Запись сразу станет подтверждённой, а это время пропадёт у клиентов в боте.')}</p>`;
    const sheet = openSheet({ title: t('Новая запись'), body, foot: `<button class="btn primary" data-act="nb-save" id="nb-save" disabled>${t('Записать')}</button>` });
    const strip = $('#nb-days', sheet.el);
    const sel = $('.dchip.sel', strip);
    if (sel) strip.scrollLeft = sel.offsetLeft - (strip.clientWidth - sel.clientWidth) / 2;
    sheet.el.addEventListener('input', nbUpdateFoot);
    nbLoadSlots();
  }

  const checkMark = () => `<span class="svc-check">${icon('check', 'ic-xs')}</span>`;

  function nbServices() {
    return S.boot.services.map((s) => `<button class="row svc ${S.nb.services.has(s.id) ? 'sel' : ''}" data-act="nb-svc" data-id="${s.id}">
        ${checkMark()}<div class="row-main"><div class="row-title">${esc(s.title)}</div><div class="row-sub">${dur(s.duration)}</div></div>
        <span class="row-value">${money(s.price)}</span></button>`).join('');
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
    if (!tot.n) box.innerHTML = `<div class="muted-box">${t('Сначала выберите услуги')}</div>`;
    else if (nb.loading && !nb.slots) box.innerHTML = '<div class="times">' + Array.from({ length: 8 }, () => '<div class="sk" style="height:44px"></div>').join('') + '</div>';
    else if (!nb.slots || !nb.slots.length) box.innerHTML = `<div class="muted-box">${t('В этот день свободного времени нет')}</div>`;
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



  // ── «Запись»: шаг 1 — услуги ──────────────────────────────────────────

  function viewBook() {
    if (!S.boot.salon.open) return viewBookClosed();
    return C.step === 'time' && C.services.size ? viewBookTime() : viewBookServices();
  }

  // подписка мастера закончилась: записаться нельзя, но связаться можно. Заблокированному контакты здесь не предлагаем
  function viewBookClosed() {
    const refused = S.boot.salon.refused, buttons = refused ? '' : salonContacts();
    return `<section class="page"><header class="hero">${heroTop(esc(S.boot.salon.name))}<h1 class="hero-title">${t('Запись')}</h1></header>
        ${catCard({ sleep: true, top: t('Онлайн-запись'), big: refused ? t('Недоступна') : t('Сейчас закрыта'), sub: refused ? t('Мастер не принимает ваши записи.') : buttons ? t('Свяжитесь с мастером напрямую.') : t('Загляните сюда позже.') })}${buttons}
      </section>`;
  }

  function viewBookServices() {
    const tot = clTotals();
    const demo = S.boot.demo && S.boot.can_master;
    return `<section class="page">
        <header class="hero">${heroTop(esc(S.boot.salon.name))}
          <h1 class="hero-title">${t('Запись')}</h1>
          ${demo ? `<p class="hero-sub">${t('Демо: запишитесь, потом нажмите «Я мастер» и посмотрите на свою заявку глазами мастера.')}</p>` : ''}
        </header>
        ${catCard(bookNote())}${whereRow()}
        ${S.boot.paws && S.boot.paws.ready ? pawCard(S.boot.paws) : ''}
        <div class="group" id="cl-svc">${S.boot.services.map(clServiceCard).join('')}</div>
      </section>
      <div class="cta-bar ${tot.n ? 'show' : ''}" id="cl-cta">${clCta()}</div>`;
  }

  function clServiceCard(s) {
    return `<button class="row svc ${C.services.has(s.id) ? 'sel' : ''}" data-act="cl-svc" data-id="${s.id}">
        ${checkMark()}
        <div class="row-main"><div class="row-title">${esc(s.title)}</div>
          <div class="row-sub wrap">${s.description ? esc(s.description) + '<br>' : ''}${dur(s.duration)}</div></div>
        <span class="row-value strong">${money(s.price)}</span>
      </button>`;
  }

  function clCta() {
    const tot = clTotals();
    if (!tot.n) return '';
    return `<button class="btn primary cta" data-act="cl-next">
        <span>${t('Выбрать время')}</span>
        <span class="cta-sum">${dur(tot.duration)} · ${money(tot.price)}</span>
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
      hopCat();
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
    if (!C.services.size || !S.boot.salon.open) return;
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
    const open = data.days.filter(clPickable);
    if (!open.some((d) => d.day === C.day)) C.day = open.length ? (open.find((d) => d.starts.length) || open[0]).day : null;
  }

  const clPickable = (d) => d.starts.length > 0 || d.can_wait || !!d.wait;   // занятый день тоже можно открыть: там лист ожидания
  function viewBookTime() {
    const tot = clTotals();
    const sl = C.slots;
    const head = `<header class="hero"><div class="nav"><button class="nav-btn round" data-act="cl-back" aria-label="${t('Назад')}">${icon('back')}</button></div>
        <h1 class="hero-title">${t('Выберите время')}</h1><p class="hero-sub">${t('Сначала день, потом время.')}</p></header>
      <div class="group"><button class="row" data-act="cl-back">
        <div class="row-main"><div class="row-title wrap">${esc(tot.title)}</div><div class="row-sub">${dur(tot.duration)} · ${money(tot.price)}</div></div>
        <span class="row-value accent">${t('Изменить')}</span></button></div>`;
    if (!sl) {
      return `<section class="page">${head}<div class="strip">${skeletonStrip()}</div>
        <div class="times" style="margin-top:28px">${Array.from({ length: 8 }, () => '<div class="sk" style="height:44px"></div>').join('')}</div></section>`;
    }
    const open = sl.days.filter(clPickable);
    if (!open.length) {
      return `<section class="page">${head}${emptyState('cat', t('Свободного времени нет'),
        t('На ближайшие две недели всё занято. Выберите меньше услуг или напишите мастеру.'),
        `<button class="btn soft" data-act="cl-back">${t('Изменить услуги')}</button>`)}</section>`;
    }
    const day = sl.days.find((d) => d.day === C.day) || open[0];
    return `<section class="page">${head}
        <div class="strip" id="strip">${sl.days.map(clDayChip).join('')}</div>
        <div id="cl-day">${clDayTimes(day)}</div>
      </section>`;
  }

  function clDayChip(d) {
    const n = d.starts.length;
    const dots = n ? Array.from({ length: n >= 8 ? 3 : n >= 4 ? 2 : 1 }, () => '<i></i>').join('') : '';
    const cls = [d.day === C.day ? 'sel' : '', n ? '' : clPickable(d) ? 'full' : 'disabled', d.off ? 'weekend' : ''].join(' ');
    return `<button class="dchip ${cls}" data-act="cl-day" data-day="${d.day}">
        <span class="dchip-wd">${WD()[weekday(d.day)]}</span>
        <span class="dchip-num num">${dayNum(d.day)}</span>
        <span class="dchip-dots">${dots}</span>${d.wait ? `<span class="dchip-bell">${icon('bell')}</span>` : ''}
      </button>`;
  }

  function clDayTimes(d) {
    if (!d.starts.length) return `<div class="dayhead"><div><h2>${dayLong(d.day)}</h2></div></div>${waitBox(d)}`;
    const groups = [[t('Утро'), 0, 720], [t('День##время суток'), 720, 1020], [t('Вечер'), 1020, 1440]];
    const blocks = groups.map(([label, a, b]) => {
      const list = d.starts.filter((m) => m >= a && m < b);
      if (!list.length) return '';
      return `<div class="tgroup"><div class="tgroup-label">${label}</div><div class="times">${list.map((m) =>
        `<button class="time" data-act="cl-time" data-start="${m}">${hm(m)}</button>`).join('')}</div></div>`;
    }).join('');
    return `<div class="dayhead"><div><h2>${dayLong(d.day)}</h2>
        </div></div>${blocks}`;
  }

  // ── шаг 3 — подтверждение ─────────────────────────────────────────────

  function openClientConfirm(start) {
    haptic.tap();
    C.start = start;
    const tot = clTotals();
    const card = S.boot.paws, cut = card && card.ready ? card.percent : 0;
    const price = Math.round(tot.price * (100 - cut) / 100), ask = Math.min(S.boot.prepay || 0, price);
    const body = `
      <div class="when"><b>${dmLong(C.day)}, ${hm(start)}</b><span>${relDay(C.day) || WD_FULL()[weekday(C.day)]}, ${dur(tot.duration)}</span></div>
      <div class="group">
        ${infoRow(t('Услуги'), esc(tot.title), true)}
        ${S.boot.salon.address ? infoRow(t('Адрес'), esc(S.boot.salon.address), true) : ''}
        ${cut ? infoRow(t('Скидка по карте с лапками'), `${cut} %`) : ''}
        ${infoRow(t('Стоимость'), cut ? `<s>${money(tot.price)}</s> <b>${money(price)}</b>` : money(price))}
        ${ask ? infoRow(t('Из них предоплата'), money(ask)) : ''}
      </div>
      ${ask ? `<p class="fine">${t('Куда перевести предоплату, покажем сразу после записи. Деньги идут мастеру.')}</p>` : ''}
      <div id="cl-who">${canCall() ? knownContact() : `<div class="sec-title">${t('Ваши контакты')}</div>${contactFields()}`}</div>
      <p class="fine">${S.boot.salon.auto && !ask ? t('Запись подтвердится сразу. За сутки до визита бот напомнит о нём.') : t('Когда мастер подтвердит запись, бот пришлёт сообщение. За сутки до визита он напомнит о нём.')}</p>`;
    const sheet = openSheet({
      title: t('Подтверждение'),
      body,
      foot: canCall() ? `<div class="btn-row"><button class="btn soft" data-act="cl-other-phone">${t('Другой номер')}</button>
        <button class="btn primary" data-act="cl-send">${t('Да, записать')}</button></div>` : sendButton(),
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

  // Кто открыл приложение по ссылке и не нажимал «Старт», тому бот писать не может. Спрашиваем один раз,
  // иначе клиент не узнает ни ответ мастера, ни о напоминании
  let mayWrite = null;
  function askToWrite() {
    if (mayWrite === null) mayWrite = !!((tg.initDataUnsafe || {}).user || {}).allows_write_to_pm;
    if (mayWrite || !has('6.9')) return Promise.resolve();
    return new Promise((done) => {
      try { tg.requestWriteAccess((yes) => { mayWrite = !!yes; done(); }); } catch (e) { done(); }
    });
  }
  let booked = null;   // запись, которую только что сделали
  const writeNote = () => (mayWrite === false && has('6.9')
    ? `<div id="write-note"><p class="fine">${booked.status === 'confirmed' ? t('Сейчас бот не может вам написать и не напомнит о визите.') : t('Сейчас бот не может вам написать: вы не узнаете, что ответил мастер.')}</p><button class="btn soft" data-act="cl-write">${t('Разрешить сообщения')}</button></div>`
    : `<p class="fine" id="write-note">${booked.status === 'confirmed' ? t('За сутки до визита бот напомнит о нём.') : t('Когда мастер подтвердит запись, бот пришлёт вам сообщение.')}</p>`);

  async function clSend(btn) {
    btn.classList.add('loading');
    await askToWrite();
    try {
      const data = await api('/client/bookings', {
        method: 'POST',
        body: { services: [...C.services], day: C.day, start: C.start, ...typedContact() },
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
      if (e.code === 'closed') reopen();
    }
  }

  function showBooked(b) {
    booked = b;
    const sure = b.status === 'confirmed';
    const body = `
      ${catCard({ kind: 'party', once: true, b, top: `${icon('check', 'ic-sm')}${sure ? t('Вы записаны') : t('Заявка отправлена')}`, big: sure ? t('Ждём вас!') : b.prepay_state === 'asked' ? t('Осталась предоплата') : t('Ждём ответа'), sub: whenShort(b.day, b.start) })}
      ${payBox(b)}
      <div class="group">
        ${infoRow(t('День'), dayLong(b.day))}
        ${infoRow(t('Время'), range(b.start, b.end))}
        ${infoRow(t('Стоимость'), money(b.price, b.currency))}
        ${infoRow(t('Услуги'), esc(b.title), true)}
      </div>
      ${writeNote()}`;
    openSheet({
      title: '',
      body,
      foot: `<div class="btn-row"><button class="btn soft" data-act="close-sheet">${t('Готово')}</button>
        <button class="btn primary" data-act="goto-tab" data-tab="my">${t('Мои записи')}</button></div>`,
    });
  }

  // ── предоплата: клиент переводит деньги сразу мастеру ─────────────────

  function payBox(b, live = true) {
    if (b.status !== 'pending' || !b.pay_to) return '';
    const sum = money(b.prepay, b.currency);
    if (b.prepay_state === 'sent') return `<div class="group paybox sent" data-pay="${b.id}"><b>${icon('check', 'ic-sm')}${t('Вы перевели {sum}', { sum })}</b><p>${t('Мастер проверит деньги и подтвердит запись.')}</p></div>`;
    return `<div class="group paybox" data-pay="${b.id}"><div class="pay-top"><span>${t('Переведите мастеру')}</span><b>${sum}</b></div>
        <${live ? 'button' : 'div'} class="pay-to" ${live ? `data-act="copy-pay" data-text="${esc(b.pay_copy)}" aria-label="${t('Скопировать')}"` : ''}><span>${esc(b.pay_to)}</span>${icon('copy', 'ic-sm')}</${live ? 'button' : 'div'}>
        ${b.pay_link && live ? `<button class="btn soft" data-act="open-link" data-url="${esc(b.pay_link)}">${t('Открыть ссылку для перевода')}</button>` : ''}
        ${live ? `<button class="btn primary" data-act="cl-paid" data-id="${b.id}">${t('Перевод сделан')}</button>` : `<span class="btn primary">${t('Перевод сделан')}</span>`}
        ${b.pay_until ? `<p>${t('Успейте до {until}, иначе запись отменится.', { until: payUntil(b) })}</p>` : ''}</div>`;
  }
  async function clPaid(id, btn) {
    btn.classList.add('loading');
    try {
      const { booking } = await api(`/client/bookings/${id}/paid`, { method: 'POST' });
      haptic.ok();
      if (S.my) S.my.upcoming = S.my.upcoming.map((b) => (b.id === id ? booking : b));
      $$(`[data-pay="${id}"]`).forEach((el) => { el.outerHTML = payBox(booking); });
      if (!stack.length) render();
    } catch (e) { btn.classList.remove('loading'); handleError(e); refreshTab('my'); }
  }

  // включить или выключить одним нажатием; сумма и реквизиты остаются. Их ещё нет — сначала спросим
  async function switchPrepay(on, el) {
    const p = S.boot.account.prepay;
    if (on && !(p.amount && p.details)) { el.checked = false; openPrepay(p.who); return false; }
    haptic.select();
    el.disabled = true;
    try {
      await api('/account/prepay', { method: 'PUT', body: { ...p, active: on } });
      await loadBoot();
    } catch (e) { el.disabled = false; el.checked = !on; handleError(e); return false; }
    toast(on ? t('Предоплата включена') : t('Предоплата выключена'));
    if (S.tab === 'cabinet') setTimeout(render, 250);
    return true;
  }

  // мастер настраивает: сколько, с кого и куда переводить
  function openPrepay(who) {
    haptic.tap();
    const p = S.boot.account.prepay, f = { ...p, who: who || p.who, amount: p.amount || '', active: p.active || !!who };
    const sheet = openSheet({ title: t('Предоплата'), body: '' });
    S.prepay = f;
    const preview = () => (f.amount && f.details.trim() ? `<div class="sec-title">${t('Так видит клиент')}</div>${payBox({ status: 'pending', prepay_state: 'asked', prepay: f.amount, pay_to: f.details.trim() }, false)}` : '');
    const draw = () => {
      sheet.set('body', `<div class="group"><div class="row"><div class="row-main"><div class="row-title">${t('Просить предоплату')}</div></div>
            <label class="switch"><input type="checkbox" id="pp-on" ${f.active ? 'checked' : ''}><span></span></label></div>
          ${f.active ? field(t('Сумма, {sign}', { sign: esc(S.boot.salon.currency) }), 'pp-sum', f.amount, 'inputmode="numeric" maxlength="7" placeholder="0"')
            + pick(t('С кого'), 'pp-who', options(['all', 'new'], f.who, (x) => ({ all: t('Со всех'), new: t('Кто впервые') }[x])))
            + pick(t('Сколько ждать'), 'pp-hours', options(p.hours_options, f.hours, (n) => (!n ? t('Без срока') : n === 24 ? t('Сутки') : plural(n, t('час|часа|часов'))))) : ''}</div>
        ${f.active && f.who !== 'all' ? `<p class="fine">${t('Попросим у тех, кто записывается к вам в первый раз или в прошлый раз не пришёл.')}</p>` : ''}
        ${f.active && f.hours ? `<p class="fine">${t('Клиент не перевёл вовремя? Бот предупредит его и сам отменит запись. Ночью не отменяет.')}</p>` : ''}
        ${f.active ? `<div class="sec-title">${t('Куда переводить')}</div><label class="group note import pay"><textarea id="pp-to" rows="2" maxlength="200" placeholder="${t('Номер карты, телефон или ссылка')}">${esc(f.details)}</textarea></label>
          <div id="pp-view">${preview()}</div>` : ''}
        <p class="fine">${t('Клиент переводит деньги сразу вам, Zabook их не видит и ничего не берёт. Деньги пришли — нажмите «Деньги пришли», и запись подтвердится.')}</p>`);
      sheet.set('foot', f.active ? `<button class="btn primary" data-act="prepay-save">${t('Сохранить')}</button>` : '');
    };
    sheet.el.addEventListener('change', (e) => {
      if (e.target.id === 'pp-on') {
        const saved = S.boot.account.prepay, on = f.active = e.target.checked;
        if (on ? saved.amount && saved.details : saved.active) switchPrepay(on, e.target).then((ok) => { if (!ok) { f.active = !on; draw(); } });
        else haptic.select();
        setTimeout(draw, 220);
      }
      if (e.target.id === 'pp-who') { f.who = e.target.value; haptic.select(); draw(); }
      if (e.target.id === 'pp-hours') { f.hours = Number(e.target.value); haptic.select(); draw(); }
    });
    sheet.el.addEventListener('input', (e) => {
      if (e.target.id === 'pp-sum') f.amount = parsePrice(e.target.value) || '';
      else if (e.target.id === 'pp-to') f.details = e.target.value;
      else return;
      $('#pp-view', sheet.el).innerHTML = preview();
    });
    draw();
  }
  const savePrepay = (btn) => accountCall('/account/prepay', 'PUT', { ...S.prepay, amount: S.prepay.amount || 0 }, btn, t('Сохранено'));
  function offerPrepay() {
    openSheet({
      title: t('Отмечено'),
      body: `<p class="lead">${t('Хотите, чтобы в следующий раз бот попросил у этого клиента предоплату? Деньги придут сразу вам.')}</p>`,
      foot: `<button class="btn primary" data-act="prepay" data-who="new">${t('Включить предоплату')}</button><button class="btn soft" data-act="close-sheet">${t('Не сейчас')}</button>`,
    });
  }

  // ── карта с лапками: за визит — лапка, полная карта — скидка ─────────
  // новая лапка один раз «ставится» на глазах: сколько лапок человек уже видел, помнит телефон

  const pawMarks = (p, cls = '', from = p.count) => `<span class="paws ${cls}" aria-label="${t('{n} из {total}', { n: p.count, total: p.goal })}">${Array.from({ length: p.goal }, (_, i) =>
    `<svg class="${i < p.count ? 'on' : ''}${i >= from && i < p.count ? ' new' : ''}" style="--i:${i - from}" viewBox="0 0 24 24" aria-hidden="true">${PAW}</svg>`).join('')}</span>`;
  function pawText(p) {
    if (p.booked) return t('Скидка {percent} % уже в записи на {day}', { percent: p.percent, day: dm(p.booked) });
    if (p.ready) return t('Скидка {percent} % на следующую запись', { percent: p.percent });
    return t('Ещё {n}, и скидка {percent} %', { n: plural(p.goal - p.count, t('визит|визита|визитов')), percent: p.percent });
  }
  function pawCard(p) {
    if (!p) return '';
    const key = `paws:${S.boot.place}`;
    let seen = p.count;
    try {
      const last = localStorage.getItem(key);
      seen = last == null ? 0 : Math.min(Number(last), p.count);
      setTimeout(() => localStorage.setItem(key, p.count), 1200);   // экран перерисуется сразу после загрузки — лапка должна успеть
    } catch (e) { /* хранилище закрыто */ }
    return `<div class="group pawcard ${p.ready || p.booked ? 'full' : ''}">${pawMarks(p, '', seen)}<p>${pawText(p)}</p></div>`;
  }

  // ── лист ожидания ─────────────────────────────────────────────────────

  const canCall = () => { const p = S.boot.profile; return !!(p && p.name && p.phone); };
  const contactFields = () => {
    const p = S.boot.profile || {};
    return `<div class="group fields">
        <input class="field" id="cl-name" placeholder="${t('Имя')}" autocomplete="given-name" maxlength="40" value="${esc(p.name || S.boot.user.first_name || '')}">
        <input class="field" id="cl-phone" type="tel" inputmode="tel" autocomplete="tel" maxlength="25" placeholder="${t('Телефон')}" value="${esc(p.phone || '')}">
      </div>${canCall() ? '' : `<p class="fine">${t('Имя и телефон увидит мастер. Записываясь, вы принимаете {terms}.', { terms: termsLink(t('условия')) })}</p>`}`;
  };
  // номер уже знаем: спрашиваем, записать ли на него
  const knownContact = () => `<div class="sec-title">${t('Записать вас на этот номер?')}</div>
      <div class="group"><div class="row known"><span class="role-ic">${icon('phone')}</span><div class="row-main"><div class="row-title num">${esc(S.boot.profile.phone)}</div><div class="row-sub">${esc(S.boot.profile.name)}</div></div></div></div>`;
  const sendButton = () => `<button class="btn primary" id="cl-send" data-act="cl-send">${t('Записаться')}</button>`;
  const typedContact = () => ($('#cl-name') ? { name: $('#cl-name').value, phone: $('#cl-phone').value } : { name: S.boot.profile.name, phone: S.boot.profile.phone });
  function otherPhone() {
    haptic.tap();
    $('#cl-who').innerHTML = `<div class="sec-title">${t('Ваши контакты')}</div>${contactFields()}`;
    stack[stack.length - 1].set('foot', sendButton());
    clValidate();
    const field = $('#cl-phone');
    field.focus();
    field.setSelectionRange(field.value.length, field.value.length);
  }
  function askContacts(title, note, button, act) {
    haptic.tap();
    const sheet = openSheet({ title, body: `${contactFields()}<p class="fine">${note}</p>`, foot: `<button class="btn primary" id="cl-send" data-act="${act}">${button}</button>` });
    sheet.el.addEventListener('input', clValidate);
    clValidate();
  }

  function waitBox(d) {
    return `<div class="group waitbox">${window.ZCat.face()}<div>${d.wait
      ? `<b>${t('Вы в листе ожидания')}</b><p>${t('Если кто-то отменит визит, бот сразу напишет вам. Кто первый нажмёт, того и время.')}</p>`
      : `<b>${t('В этот день всё занято')}</b><p>${t('Бот напишет вам, если кто-то отменит визит.')}</p>`}</div>
      ${d.wait ? `<button class="btn soft" data-act="cl-unwait" data-id="${d.wait}">${t('Больше не ждать')}</button>`
        : `<button class="btn primary" data-act="cl-wait">${icon('bell', 'ic-sm')}${t('Сообщить, если освободится')}</button>`}</div>`;
  }

  async function clWait(btn) {
    if (!canCall() && !$('#cl-name')) return askContacts(t('Лист ожидания'), t('Имя и телефон нужны, чтобы записать вас, когда время освободится.'), t('Сообщить, если освободится'), 'cl-wait');
    const p = typedContact();
    btn.classList.add('loading');
    await askToWrite();
    try {
      await api('/client/waits', { method: 'POST', body: { services: [...C.services], day: C.day, name: p.name, phone: p.phone } });
      S.boot.profile = p;
      haptic.ok();
      while (stack.length) closeSheet();
      toast(t('Готово. Если время освободится, бот напишет вам.'));
      loadMy().catch(() => {});
    } catch (e) { handleError(e); }
    btn.classList.remove('loading');
    refreshTab('book');
  }

  async function clUnwait(btn) {
    btn.classList.add('loading');
    try {
      await api(`/client/waits/${btn.dataset.id}`, { method: 'DELETE' });
      haptic.ok();
      toast(t('Больше не ждём этот день'));
    } catch (e) { handleError(e); }
    btn.classList.remove('loading');
    refreshTab(S.tab);
  }

  const waitRows = (list) => (list && list.length ? `<div class="group waits">${list.map((w) => `<div class="row">${icon('bell', 'accent')}
        <div class="row-main"><div class="row-title">${t('Ждёте время: {day}', { day: lc(dayShort(w.day)) })}</div><div class="row-sub">${esc(w.title)}</div></div>
        <button class="wait-x" data-act="cl-unwait" data-id="${w.id}" aria-label="${t('Больше не ждать')}">${icon('x', 'ic-sm')}</button></div>`).join('')}</div>` : '');

  // ── «Мои записи» ──────────────────────────────────────────────────────

  const CLIENT_STATUS = () => ({
    pending: [t('Ждёт подтверждения'), 'amber'],
    confirmed: [t('Подтверждена'), 'green'],
    declined: [t('Мастер не сможет'), 'red'],
    cancelled: [t('Отменена'), 'red'],
  });
  function clientStatus(b) {
    if (b.no_show) return `<span class="chip">${t('Визит пропущен')}</span>`;
    const over = overLabel(b, t('Мастер не ответил'));
    if (over) return `<span class="chip">${over}</span>`;
    if (b.status === 'confirmed' && b.answer === 'coming') return `<span class="chip green">${t('Вы придёте')}</span>`;
    if (b.status === 'cancelled') return `<span class="chip red">${{ master: t('Отменил мастер'), unpaid: t('Нет предоплаты') }[b.cancelled_by] || t('Вы отменили')}</span>`;
    const [label, color] = CLIENT_STATUS()[b.status] || [b.status, ''];
    return `<span class="chip ${color}">${label}</span>`;
  }

  function viewMy() {
    const m = S.my;
    const head = `<header class="hero">${heroTop(esc(S.boot.salon.name))}<h1 class="hero-title">${t('Мои записи')}</h1></header>`;
    if (!m) return `<section class="page">${head}${[1, 2].map(() => '<div class="sk" style="height:170px;margin-bottom:16px"></div>').join('')}</section>`;
    const upcoming = m.upcoming.length ? m.upcoming.map(myCard).join('') : `<button class="btn primary" data-act="goto-tab" data-tab="book">${t('Записаться')}</button>`;
    const history = m.history.length ? `<div class="sec-title">${t('История')}</div><div class="group">${m.history.map((b) => `
        <button class="row" data-act="cl-repeat" data-id="${b.id}">
          <div class="row-main"><div class="row-title">${dayShort(b.day)}, ${hm(b.start)}</div><div class="row-sub">${esc(b.title)}</div></div>
          ${clientStatus(b)}</button>`).join('')}</div><p class="fine">${t('Нажмите на запись, чтобы записаться на то же самое.')}</p>` : '';
    return `<section class="page">${head}${catCard(myNote())}${pawCard(m.paws)}${upcoming}${waitRows(m.waits)}${history}</section>`;
  }

  function myCard(b) {
    const paid = b.status === 'confirmed' && b.prepay_state === 'got' && b.prepay ? (b.price > b.prepay ? t('Предоплата {sum} получена, на месте останется {left}.', { sum: money(b.prepay, b.currency), left: money(b.price - b.prepay, b.currency) }) : t('Всё оплачено.')) + ' ' : '';
    const hint = b.pay_to ? (b.prepay_state === 'asked' ? t('Деньги идут сразу мастеру. Когда он их получит, запись подтвердится.') : '')
      : b.status === 'pending' ? t('Мастер ещё не ответил. Когда подтвердит, бот пришлёт сообщение.') : paid + t('За сутки до визита бот напомнит о нём.');
    return `<article class="my" id="my-${b.id}">
        <div class="group">
          <div class="my-head">
            <div class="my-when">${dayLong(b.day)}<br>${range(b.start, b.end)}</div>
            <div class="my-line"><span>${esc(b.title)}</span><span>${money(b.price, b.currency)}</span></div>
            ${clientStatus(b)}
          </div>
          ${hasRoute() ? `<button class="row" data-act="cl-route"><div class="row-main"><div class="row-title accent">${t('Маршрут')}</div>${S.boot.salon.address ? `<div class="row-sub wrap">${esc(S.boot.salon.address)}</div>` : ''}</div></button>` : ''}
          <button class="row" data-act="cl-cancel" data-id="${b.id}"><div class="row-title red">${t('Отменить запись')}</div></button>
        </div>
        ${payBox(b)}${hint ? `<p class="fine">${hint}</p>` : ''}
      </article>`;
  }

  async function clCancel(id, btn) {
    const b = S.my && S.my.upcoming.find((x) => x.id === id);
    const when = b ? t('{day} в {time}', { day: lc(dayShort(b.day)), time: hm(b.start) }) : '';
    const question = when
      ? t('Отменить запись на {when}? Мастер получит уведомление, время освободится.', { when })
      : t('Отменить запись? Мастер получит уведомление, время освободится.');
    const paid = b && b.prepay && (b.prepay_state === 'sent' || b.prepay_state === 'got');
    if (!(await confirmDialog(question + (paid ? ' ' + t('О возврате предоплаты {sum} договоритесь с мастером.', { sum: money(b.prepay, b.currency) }) : '')))) return;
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
    C.step = C.services.size && S.boot.salon.open ? 'time' : 'services';
    if (S.tab !== 'book') switchTab('book');
    else { render({ keepScroll: false }); refreshTab('book'); }
  }

  // ── «Салон» ───────────────────────────────────────────────────────────

  function viewSalon() {
    const s = S.boot.salon;
    const details = [
      s.address ? infoRow(t('Адрес'), `${esc(s.address)}${s.directions ? `<div class="row-note">${esc(s.directions)}</div>` : ''}`, true) : '',
      s.phone ? infoRow(t('Телефон'), esc(s.phone)) : '',
      s.telegram && S.boot.place ? `<button class="row" data-act="open-tg" data-url="https://t.me/${esc(s.telegram)}"><div class="row-title">Telegram</div><div class="row-value accent">@${esc(s.telegram)}</div></button>` : '',
      s.instagram ? `<button class="row" data-act="open-link" data-url="https://instagram.com/${esc(s.instagram)}"><div class="row-title">Instagram</div><div class="row-value accent">@${esc(s.instagram)}</div></button>` : '',
    ].join('');
    const services = S.boot.services.map((x) => `
        <button class="row" data-act="cl-quick" data-id="${x.id}">
          <div class="row-main"><div class="row-title">${esc(x.title)}</div><div class="row-sub">${dur(x.duration)}</div></div>
          <span class="row-value">${money(x.price)}</span><span class="chev">${icon('chevron', 'ic-sm')}</span>
        </button>`).join('');
    return `<section class="page">
        <header class="hero">${heroTop(s.master === s.name ? t('Онлайн-запись') : t('Мастер {name}', { name: esc(s.master) }))}
          <h1 class="hero-title">${esc(s.name)}</h1>
          ${s.tagline ? `<p class="hero-sub">${esc(s.tagline.charAt(0).toUpperCase() + s.tagline.slice(1))}</p>` : ''}
        </header>
        ${salonContacts()}
        ${details ? `<div class="group">${details}</div>` : ''}
        ${reviewsBlock()}
        <div class="sec-title">${t('График работы')}</div>
        <div class="peekbox">${peek()}<div class="group">${salonRows(s).map((r) => `<div class="row"><div class="row-main"><div class="row-title">${esc(r.days)}</div>${r.note ? `<div class="row-note">${esc(r.note)}</div>` : ''}</div>
            <span class="row-value ${r.off ? '' : 'strong'} num">${esc(r.hours)}</span></div>`).join('')}</div></div>
        <div class="sec-title">${t('Услуги и цены')}</div>
        <div class="group">${services}</div>
      </section>`;
  }

  // мастер может не указать телефон, адрес или Telegram — тогда и кнопки нет
  function salonContacts() {
    const s = S.boot.salon;
    const buttons = [
      s.phone ? `<a class="cbtn" ${phoneHref(s.phone)}>${icon('phone')}${t('Позвонить')}</a>` : '',
      hasRoute() ? `<button class="cbtn" data-act="cl-route">${icon('route')}${t('Маршрут')}</button>` : '',
      S.boot.place ? `<button class="cbtn" data-act="open-chat">${icon('chat')}${t('Написать')}${S.boot.unread_mine ? `<b class="badge">${S.boot.unread_mine}</b>` : ''}</button>`
        : s.telegram ? `<button class="cbtn" data-act="open-tg" data-url="https://t.me/${esc(s.telegram)}">${icon('chat')}${t('Написать')}</button>` : '',
    ].join('');
    return buttons && `<div class="contacts">${buttons}</div>`;
  }

  // отзывы клиентов: сервер присылает только оценки 4–5 с текстом
  function reviewsBlock() {
    const rv = S.boot.reviews;
    if (!rv || !rv.count || !rv.items.length) return '';
    const avg = LANG === 'en' ? rv.avg.toFixed(1) : rv.avg.toFixed(1).replace('.', ',');
    const starsOf = (n) => '★'.repeat(n) + '☆'.repeat(5 - n);
    const items = rv.items.map((r) => `
        <div class="row review"><div class="row-main">
          <div class="rv-head"><span class="rv-name">${esc(r.name)}</span>${r.day ? `<span class="rv-date">${dm(r.day)}</span>` : ''}</div>
          <div class="rv-stars" aria-label="${r.rating}">${starsOf(r.rating)}</div>
          <div class="rv-text">${esc(r.text)}</div>
          ${r.title ? `<div class="row-note">${esc(r.title)}</div>` : ''}
        </div></div>`).join('');
    return `<div class="sec-title">${t('Отзывы')} <span class="hint">${avg} · ${plural(rv.count, t('оценка|оценки|оценок'))}</span></div>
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
    const langs = (b.langs || []).map((l) => `<button class="row" data-act="set-lang" data-lang="${esc(l.code)}" aria-pressed="${l.code === LANG}">
        <div class="row-main"><div class="row-title" lang="${esc(l.code)}">${esc(l.name)}</div></div>
        <span class="set-check">${l.code === LANG ? icon('check', 'ic-sm') : ''}</span></button>`).join('');
    const places = placesBlock();
    const cats = S.mode === 'master' && b.place ? `<div class="sec-title ${places ? '' : 'first'}">${t('Кошка')}</div>${catPicker()}<p class="fine">${t('Такую кошку видят и ваши клиенты.')}</p>` : '';
    let html = `${places}${cats}<div class="sec-title ${places || cats ? '' : 'first'}">${t('Вид')}</div>${uiPicker()}
      <div class="sec-title">${t('Тема')}</div>${themePicker()}
      <div class="sec-title">${t('Цвет')}</div>${colorPicker()}
      <div class="sec-title">${t('Язык')}</div><div class="group">${langs}</div>`;
    if (S.mode === 'master' && (b.tz_options || []).length) {
      const cur = b.tz || {};
      // пояс из окружения может не входить в список — тогда показываем его первым
      const own = b.tz_options.some((o) => o.id === cur.id) ? '' : `<option value="" selected disabled>${esc(cur.label || '')}</option>`;
      const opts = b.tz_options.map((o) => `<option value="${esc(o.id)}" ${o.id === cur.id ? 'selected' : ''}>${esc(o.label)}</option>`).join('');
      html += `<div class="sec-title">${t('Часовой пояс')}</div>
        <div class="group"><label class="row set-tz">
          <select data-change="set-tz" aria-label="${t('Часовой пояс')}">${own}${opts}</select>
          <span class="chev">${icon('chevron', 'ic-sm')}</span></label></div>
        <p class="fine">${t('По этому времени работают график и напоминания клиентам.')}</p>`;
    }
    html += `<div class="sec-title">${t('Помощь')}</div><div class="group">
        <button class="row" data-act="support"><div class="row-main"><div class="row-title">${t('Написать в поддержку')}</div></div>${b.support ? `<b class="count">${b.support}</b>` : ''}<span class="chev">${icon('chevron', 'ic-sm')}</span></button>
        <button class="row" data-act="terms"><div class="row-main"><div class="row-title">${t('Условия и конфиденциальность')}</div></div><span class="chev">${icon('chevron', 'ic-sm')}</span></button></div>`;
    if (S.mode === 'master' && b.account && cabinets().length) html += `<div class="group own"><button class="row" data-act="cabinet-close"><div class="row-title red">${t('Убрать этот кабинет')}</div></button></div>`;
    return html;
  }

  const termsLink = (text) => `<button data-act="terms">${text}</button>`;
  const loadTerms = async (sheet, lang) => { $('.legal', sheet.el).innerHTML = (await api(`/terms?lang=${lang}`)).html; };
  async function openTerms() {
    haptic.tap();
    const sheet = openSheet({ title: '<span class="legal-brand"><img src="/static/icon.png" alt="" width="40" height="40">Zabook</span>', body: '<div class="legal"></div>' });
    sheet.el.classList.add('terms');
    try { await loadTerms(sheet, LANG); } catch (e) { sheet.close(); handleError(e); }
  }
  async function termsLang(el) {
    haptic.select();
    try { await loadTerms(stack[stack.length - 1], el.dataset.lang); } catch (e) { handleError(e); }
  }

  // вид: у кого какой телефон, тому такие меню и кнопки и привычны. Сам включается по телефону
  function uiPicker() {
    return `<div class="group themes uis" role="group" aria-label="${t('Вид')}">${[['ios', t('Айфон')], ['android', t('Андроид')]].map(([id, name]) => `
        <button class="th ${id === currentUi() ? 'on' : ''}" data-act="set-ui" data-id="${id}" aria-pressed="${id === currentUi()}">
          <span class="th-pic ui-pic ${id}"><b></b><i></i><i></i><u><s></s><s></s><s></s></u></span>
          <span class="th-name">${name}</span></button>`).join('')}</div>`;
  }

  // тема одна, выбор простой: светлая или тёмная
  function themePicker() {
    return `<div class="group themes modes" role="group">${[['light', t('Светлая')], ['dark', t('Тёмная')]].map(([id, name]) => `
        <button class="th ${id === currentScheme() ? 'on' : ''}" data-act="set-mode" data-id="${id}" aria-pressed="${id === currentScheme()}">
          <span class="th-pic" data-scheme="${id}"><b></b><i></i><i></i><em></em></span>
          <span class="th-name">${name}</span></button>`).join('')}</div>`;
  }

  // Готовые цвета; первый — обычный синий. Рядом палитра: по ней ведут пальцем и сразу видят, что получится.
  const COLORS = () => [['', t('Синий')], ['#1c9bdb', t('Голубой')], ['#00a598', t('Мятный')], ['#34a853', t('Зелёный')], ['#ffcc00', t('Жёлтый')], ['#ff9500', t('Оранжевый')],
    ['#fb5a4c', t('Коралловый')], ['#fa4f92', t('Розовый')], ['#c94fd6', t('Сиреневый')], ['#7a5af8', t('Фиолетовый')], ['#a2795b', t('Коричневый')], ['mono', t('Чёрный')]];
  const BLUE = '#007aff';
  let paletteOpen = null;   // null — человек не трогал: открыта, если цвет свой

  function colorPicker() {
    const now = colorNow(), own = !COLORS().some(([hex]) => hex === now), open = paletteOpen ?? own;
    const dots = COLORS().map(([hex, name]) => `<button class="col ${hex === now ? 'on' : ''} ${hex === 'mono' ? 'mono' : ''}" data-act="set-color" data-color="${hex}"
        ${hex === 'mono' ? '' : `style="--c: ${hex || BLUE}"`} aria-label="${name}" aria-pressed="${hex === now}">${icon('check')}</button>`).join('');
    return `<div class="group colors"><div class="cols" role="group" aria-label="${t('Цвет')}">${dots}</div>
      <button class="row" data-act="own-color" aria-expanded="${open}"><i class="rainbow"></i>
        <div class="row-main"><div class="row-title">${t('Свой цвет')}</div></div>
        <span class="chev ${open ? 'open' : ''}">${icon('chevron', 'ic-sm')}</span></button>
      ${open ? `<div class="pal" id="pal" aria-label="${t('Проведите пальцем по палитре')}">${palettePoint()}</div>` : ''}</div>`;
  }

  // Палитра: по горизонтали оттенок, вверх светлее, вниз темнее. Те же доли белого и чёрного — в .pal в app.css.
  const PAL_WHITE = 0.75, PAL_BLACK = 0.65;
  function paletteColor(x, y) {
    const pure = fromHsl(x, 1, 0.5);
    return hexOf(y < 0.5 ? mix(pure, 255, PAL_WHITE * (1 - 2 * y)) : mix(pure, 0, PAL_BLACK * (2 * y - 1)));
  }
  function palettePoint() {
    const hex = isMono() || !colorNow() ? BLUE : colorNow(), rgb = rgbOf(hex);
    const y = Math.max(0, Math.min(1, 0.5 + (1 - Math.max(...rgb) / 255) / PAL_BLACK / 2 - Math.min(...rgb) / 255 / PAL_WHITE / 2));
    return `<i style="left: ${(hslOf(rgb)[0] * 100).toFixed(1)}%; top: ${(y * 100).toFixed(1)}%; background: ${hex}"></i>`;
  }

  function enablePalette() {
    let pal = null;
    const move = (e) => {
      const box = pal.getBoundingClientRect(), part = (v, from, size) => Math.max(0, Math.min(1, (v - from) / size));
      const x = part(e.clientX, box.left, box.width), y = part(e.clientY, box.top, box.height);
      const point = $('i', pal);
      LOOK.color = paletteColor(Math.min(x, 0.999), y);
      applyTheme();
      point.style.cssText = `left: ${x * 100}%; top: ${y * 100}%; background: ${LOOK.color}`;
      $$('.col.on').forEach((el) => el.classList.remove('on'));
    };
    document.addEventListener('pointerdown', (e) => {
      pal = e.target.closest && e.target.closest('#pal');
      if (!pal) return;
      e.preventDefault(); pal.setPointerCapture(e.pointerId); pal.classList.add('drag'); move(e);
    });
    document.addEventListener('pointermove', (e) => { if (pal) move(e); });
    const stop = () => { if (!pal) return; pal.classList.remove('drag'); pal = null; chooseLook({ color: LOOK.color }); };
    document.addEventListener('pointerup', stop);
    document.addEventListener('pointercancel', stop);
  }

  const catKey = () => `${isMono()} ${isTom()}`;
  // Чёрный кот — это и чёрное оформление, белая кошка — цветное; свой цвет потом можно поменять отдельно
  const withCat = (cat) => ({ salon: cat, color: cat === 'mono' || LOOK.color === 'mono' ? null : LOOK.color });
  function catPicker() {
    const now = LOOK.salon === 'mono' ? 'mono' : 'white';
    return `<div class="cats" role="group" aria-label="${t('Кошка')}">${[['white', t('Белая кошка')], ['mono', t('Чёрный кот')]].map(([id, name]) => `
        <button class="cat-pick ${id === now ? 'on' : ''}" data-act="set-cat" data-cat="${id}" aria-pressed="${id === now}"><span class="cat-pic ${id}">${window.ZCat.of(id === 'mono')}</span>
          <span class="th-name">${name}</span></button>`).join('')}</div>`;
  }
  function chooseCat(cat) {
    if (W) { haptic.select(); W.f.cat = cat; setLook(withCat(cat)); return render(); }
    S.boot.salon.look = cat === 'mono' ? 'mono' : '';
    return chooseLook(withCat(cat), { cat });
  }

  // меняем сразу, на сервер сохраняем следом — чтобы вид был тем же и на другом телефоне
  function chooseLook(look, body = look) {
    haptic.select();
    const was = S.catShown;
    setLook(look);
    if (was !== catKey()) render();   // кошка и пейзаж нарисованы своими красками, их рисуем заново
    for (const [q, html] of [['.cats', catPicker], ['.uis', uiPicker], ['.modes', themePicker], ['.colors', colorPicker]]) { const box = $(q); if (box) box.outerHTML = html(); }
    api('/settings', { method: 'PUT', body }).catch((e) => handleError(e));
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
    S.pending = null; S.cancelled = null; S.clients = null; S.schedule = null; S.my = null;
    C.slots = null;
    C.services = new Set([...C.services].filter((id) => S.boot.services.some((x) => x.id === id)));
    if (!C.services.size) C.step = 'services';
    renderTabbar();
    render({ keepScroll: false });
    if (!S.mode) return;
    await refreshTab(S.tab);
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

  // адрес на первом экране клиента: нажал — открылась карта
  const whereRow = () => (S.boot.salon.address ? `<button class="where" data-act="cl-route">${icon('pin', 'ic-sm')}<span>${esc(S.boot.salon.address)}</span>${icon('chevron', 'ic-xs')}</button>` : '');
  const hasRoute = () => S.boot.salon.lat != null || !!S.boot.salon.address;

  function openRoute() {
    const s = S.boot.salon;
    openLink(s.lat != null ? `https://yandex.ru/maps/?pt=${s.lon},${s.lat}&z=17&l=map`
      : `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(s.address)}`);
  }

  // ══ аккаунт мастера ══════════════════════════════════════════════════

  const canSignUp = () => S.boot.can_sign_up;

  // «Мой кабинет» или «Создать свой кабинет» — строкой в списке
  function ownRow() {
    const b = S.boot;
    if (b.mine && b.mine.id !== b.place) return `<div class="group own"><button class="row" data-act="place" data-to="mine"><div class="row-title accent">${t('Открыть мой кабинет')}</div></button></div>`;
    return canSignUp() ? `<div class="group own"><button class="row" data-act="wiz-open"><div class="row-title accent">${t('Создать свой кабинет')}</div></button></div>` : '';
  }

  // настройки: свой кабинет, мастера, к которым уже записывались, и демо
  function placesBlock() {
    const b = S.boot;
    const row = (act, attrs, ic, title, sub = '') => `<button class="row" data-act="${act}" ${attrs}><span class="role-ic">${glyph(ic)}</span>
        <div class="row-main"><div class="row-title">${title}</div>${sub ? `<div class="row-sub">${sub}</div>` : ''}</div>
        <span class="chev">${icon('chevron', 'ic-sm')}</span></button>`;
    const rows = [];
    if (b.account) { if (S.mode === 'client') rows.push(row('switch-role', 'data-role="master"', 'briefcase', t('Мой кабинет'), t('Ссылка, услуги, подписка'))); }
    else if (cabinets().length) for (const c of cabinets()) rows.push(row('place', `data-to="${c.id}"`, 'briefcase', esc(c.name), t('Мой кабинет')));
    else if (b.mine) rows.push(row('place', 'data-to="mine"', 'briefcase', b.mine.id === b.place ? t('Мой кабинет') : t('Открыть мой кабинет'), esc(b.mine.name)));
    else if (canSignUp()) rows.push(row('wiz-open', '', 'plus', t('Создать свой кабинет'), t('Для мастеров')), row('enter', '', 'key', t('Войти по ключу'), t('Если кабинет уже есть')));
    for (const m of b.masters || []) if (m.id !== b.place && !(b.mine && m.id === b.mine.id)) rows.push(row('place', `data-to="${m.id}"`, 'user', esc(m.name), esc(m.tagline)));
    if (b.place && b.has_demo && b.mine) rows.push(row('place', 'data-to="demo"', 'calendar', t('Открыть демо')));
    return rows.length ? `<div class="group places">${rows.join('')}</div>` : '';
  }

  // открыть другого мастера, свой кабинет или демо
  async function openPlace(to) {
    haptic.tap();
    try {
      await api('/place', { method: 'PUT', body: { to } });
      await reopen();
    } catch (e) { handleError(e); }
  }

  // ── ключ от кабинета ──────────────────────────────────────────────────

  const keyBox = (key) => `<button class="keybox" data-act="copy-key" data-text="${esc(key)}" aria-label="${t('Скопировать ключ')}"><b>${esc(key)}</b>${icon('copy', 'ic-sm')}</button>`;

  const keyBody = (key, names) => `${keyBox(key)}
      ${names.length > 1 ? `<p class="fine">${t('Открывает сразу все кабинеты: {names}.', { names: esc(names.join(', ')) })}</p>` : ''}
      <p class="fine">${t('Потеряете этот Telegram — откройте Zabook с любого другого и впишите ключ. Кабинет, клиенты и записи перейдут туда.')}</p>
      <p class="fine">${t('Сохраните ключ в заметках. Никому не отправляйте: с ним в кабинет войдёт кто угодно.')}</p>`;

  async function openKey(el) {
    haptic.tap();
    el.classList.add('loading');
    try {
      const { key, names } = await api('/account/key');
      openSheet({
        title: t('Ключ для входа'), body: keyBody(key, names),
        foot: `<button class="btn primary" data-act="copy-key" data-text="${esc(key)}">${t('Скопировать ключ')}</button>
          <div class="btn-row"><button class="btn soft sm" data-act="new-key">${t('Новый ключ')}</button><button class="btn soft sm" data-act="enter">${t('Другой кабинет')}</button></div>`,
      });
    } catch (e) { handleError(e); }
    el.classList.remove('loading');
  }

  async function newKey(btn) {
    if (!await confirmDialog(t('Сделать новый ключ? Старый перестанет работать.'))) return;
    btn.classList.add('loading');
    try {
      const { key, names } = await api('/account/key', { method: 'POST' });
      const sheet = stack[stack.length - 1];
      sheet.set('body', keyBody(key, names));
      $('.btn.primary', sheet.el).dataset.text = key;
      haptic.ok();
      toast(t('Новый ключ готов. Сохраните его.'));
    } catch (e) { handleError(e); }
    btn.classList.remove('loading');
  }

  function openEnter() {
    haptic.tap();
    openSheet({
      title: t('Войти по ключу'),
      body: `<div class="group fields"><input class="field key" id="key-in" maxlength="40" placeholder="ZB-XXXX-XXXX-XXXX" autocomplete="off" autocapitalize="characters" autocorrect="off" spellcheck="false" enterkeyhint="go" aria-label="${t('Ключ от кабинета')}"></div>
        <p class="fine">${t('Кабинет откроется здесь, а на прежнем Telegram закроется. Клиенты, записи и ссылка останутся.')}</p>`,
      foot: `<button class="btn primary" data-act="enter-go">${t('Войти')}</button>`,
    });
    setTimeout(() => { const input = $('#key-in'); if (input) input.focus({ preventScroll: true }); }, 350);
  }

  async function enterByKey(btn) {
    const key = $('#key-in').value.trim();
    if (!key) { $('#key-in').focus(); return; }
    btn.classList.add('loading');
    try {
      const { name, names } = await api('/enter', { method: 'POST', body: { key } });
      haptic.ok();
      await reopen();
      toast(names.length > 1 ? t('Вы вошли в кабинеты: {names}', { names: names.join(', ') }) : t('Вы вошли в кабинет «{name}»', { name }));
    } catch (e) {
      btn.classList.remove('loading');
      handleError(e);
    }
  }

  // всё с начала: сменился мастер, поэтому прежние записи, услуги и график больше не нужны
  async function reopen() {
    while (stack.length) closeSheet();
    W = null;
    Object.assign(S, { day: null, days: [], daysStale: true, pending: null, allRequests: false, clients: null, query: '', schedule: null, cancelled: null, my: null, nb: null, chats: null, people: 'list' });
    S.bookings.clear();
    Object.assign(C, { step: 'services', services: new Set(), slots: null, day: null, start: null });
    try { await loadBoot(); } catch (e) { return handleError(e); }
    const mode = S.boot.lobby ? null : S.boot.can_master ? S.boot.role : 'client';
    if (mode) return setMode(mode, { sync: false });
    S.mode = null;
    renderTabbar();
    render({ keepScroll: false });
  }

  // ── ссылка и подписка на главном экране ───────────────────────────────

  function accountCards() {
    const a = S.boot.account;
    if (!a) return '';
    const sub = a.subscription;
    let html = '';
    if (sub.state === 'over' || (sub.state !== 'free' && !sub.auto && sub.days_left <= 3)) {
      html += `<div class="group own"><button class="row" data-act="cabinet" data-kind="subscription"><div class="row-main">
          <div class="row-title ${sub.state === 'over' ? 'red' : ''}">${sub.state === 'over' ? t('Подписка закончилась') : t('Подписка до {date}', { date: dmLong(sub.until) })}</div>
          <div class="row-sub wrap">${sub.state === 'over' ? t('Новые клиенты пока не могут записаться.') : t('Продлите, чтобы клиенты и дальше записывались сами.')}</div></div>
          <span class="chev">${icon('chevron', 'ic-sm')}</span></button></div>`;
    }
    if (sub.state === 'over') return html;
    // пока записей нет — подробно, что делать со ссылкой; потом одной строкой, но всегда на виду
    const started = S.days.some((d) => d.bookings.length) || S.boot.stats.pending;
    return html + (started ? linkRow(a.link) : linkCard(a.link)) + earnedRow();
  }

  // ── «Zabook вернул вам»: визиты, которых без бота не было бы ──────────
  // считает сервер (bot/earned.py): только прошедшие визиты из листа ожидания и после приглашения бота

  const earned = () => (S.boot.stats && S.boot.stats.earned) || null;
  const visitsWord = () => t('визит|визита|визитов');
  const seenKey = () => `earned:${S.boot.place}`;
  function earnedRow() {
    const e = earned();
    if (!e || !(e.sum || e.ahead.sum)) return '';   // пока нечем похвастаться — места не занимаем
    let seen = 0;
    try { seen = Number(localStorage.getItem(seenKey())) || 0; } catch (x) { /* хранилище закрыто */ }
    return `<button class="group earned" data-act="cabinet" data-kind="earned"><span class="earned-coin ${e.all.visits > seen ? 'fresh' : ''}">${icon('coin')}</span>
        <span class="earned-name">${e.sum ? t('Zabook вернул вам') : t('Впереди благодаря Zabook')}</span><b>${money(e.sum || e.ahead.sum)}</b><span class="chev">${icon('chevron', 'ic-sm')}</span></button>`;
  }

  // банка: одна монетка — один визит. Верхний неполный ряд ложится от середины
  const JAR_MAX = 24;
  function jar(n) {
    const shown = Math.min(n, JAR_MAX), coins = [];
    for (let row = 0, left = shown; left > 0; row += 1) {
      const xs = row % 2 ? [64, 86, 42, 108] : [75, 53, 97, 31, 119];
      xs.slice(0, left).forEach((x) => coins.push([x, 146 - row * 18.6]));
      left -= xs.length;
    }
    const paw = '<g transform="translate(-6.2 -6.6) scale(0.52)" fill="#c98512"><path d="M12 11.6c-3 0-5.6 3-5.6 5.6 0 2 1.4 3 3 3 1.1-.3 1.7-.6 2.6-.6s1.5.6 2.6.6c1.6 0 3-1 3-3 0-2.6-2.6-5.6-5.6-5.6z"/><circle cx="5" cy="11" r="2.3"/><circle cx="9.2" cy="6.7" r="2.5"/><circle cx="14.8" cy="6.7" r="2.5"/><circle cx="19" cy="11" r="2.3"/></g>';
    return `<svg class="jar" viewBox="0 0 150 172" aria-hidden="true"><defs>
        <radialGradient id="jar-gold" cx="0.36" cy="0.3" r="0.8"><stop offset="0" stop-color="#fff0a8"/><stop offset="0.55" stop-color="#ffcf4a"/><stop offset="1" stop-color="#f0a51f"/></radialGradient>
        <linearGradient id="jar-glass" x1="0" x2="1" y1="0" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0.62"/><stop offset="0.24" stop-color="#fff" stop-opacity="0.12"/><stop offset="0.76" stop-color="#fff" stop-opacity="0.08"/><stop offset="1" stop-color="#fff" stop-opacity="0.5"/></linearGradient></defs>
      <path d="M30 24C30 34 13 38 13 54V146a16 16 0 0 0 16 16h92a16 16 0 0 0 16-16V54C137 38 120 34 120 24Z" fill="#fff" fill-opacity="0.3"/>
      ${coins.map(([x, y], i) => `<g transform="translate(${x} ${y})"><g class="coin" style="--i:${i};--in:${75 - x}px;--neck:${26 - y}px"><g transform="rotate(${(i * 47) % 50 - 25})"><circle r="10.6" fill="url(#jar-gold)" stroke="#dc9114" stroke-width="1"/><circle r="8.1" fill="none" stroke="#fff4c4" stroke-opacity="0.85" stroke-width="1"/>${paw}</g></g></g>`).join('')}
      <path d="M30 24C30 34 13 38 13 54V146a16 16 0 0 0 16 16h92a16 16 0 0 0 16-16V54C137 38 120 34 120 24Z" fill="url(#jar-glass)" stroke="#fff" stroke-opacity="0.9" stroke-width="2.4"/>
      <path d="M23 58V128" stroke="#fff" stroke-opacity="0.85" stroke-width="5" stroke-linecap="round"/><path d="M23 140v3" stroke="#fff" stroke-opacity="0.85" stroke-width="5" stroke-linecap="round"/>
      <rect x="25" y="12" width="100" height="13" rx="6.5" fill="#fff" fill-opacity="0.78" stroke="#fff" stroke-width="1.6"/></svg>`;
  }

  function earnedBody() {
    const e = earned(), sub = S.boot.account.subscription;
    const row = (title, x) => (x.visits ? `<div class="row"><div class="row-main"><div class="row-title">${title}</div><div class="row-sub">${plural(x.visits, visitsWord())}</div></div><b class="row-value earned-sum">${money(x.sum)}</b></div>` : '');
    const rows = row(t('Горящие окошки'), e.wait) + row(t('Бот позвал снова'), e.back) + row(t('Заполнили окошки'), e.fill) + row(t('Ещё впереди'), e.ahead) + (e.all.visits > e.visits ? row(t('За всё время'), e.all) : '');
    const how = `${t('Через несколько недель после визита бот сам зовёт клиента снова')}${S.boot.account.services.some((s) => s.repeat_days) ? '' : `. ${t('Включите это в услугах: «Позвать снова»')}`}`;
    return `<div class="group jarbox"><div class="jar-scene">${jar(e.visits)}${window.ZCat.cat()}</div>
        ${e.visits ? `<div class="jar-sum"><b class="num" data-sum="${e.sum}">${money(e.sum)}</b><p>${t('за последние 30 дней')}</p>${sub.state === 'free' ? '' : `<p class="jar-price">${t('Подписка на 30 дней: {price}', { price: esc(sub.price) })}</p>`}</div>`
          : `<div class="jar-sum"><h3>${t('Банка пока пустая')}</h3><p>${(isTom() ? t('Когда бот вернёт вам клиента, кот положит сюда монетку.') : t('Когда бот вернёт вам клиента, кошка положит сюда монетку.'))}</p></div>`}</div>
      ${rows ? `<div class="group">${rows}</div>` : ''}
      ${e.visits ? `<div class="sec-title">${t('Кого вернул Zabook')}</div><div class="group">${e.last.map((x) => `<div class="row"><div class="row-main"><div class="row-title">${esc(x.name)}</div>
          <div class="row-sub">${dm(x.day)} · ${{ wait: t('ждал свободное время'), fill: t('по приглашению на свободное время') }[x.source] || t('бот позвал снова')}</div></div><span class="row-value">${money(x.price)}</span></div>`).join('')}</div>`
        : `<div class="sec-title">${t('Как она наполняется')}</div>${steps([t('В занятый день клиент нажимает «Сообщить, если освободится». Кто-то отменил визит — бот сам отдаст это время'), how])}
          ${S.boot.account.services.some((s) => s.repeat_days) ? '' : `<button class="btn soft" data-act="cabinet" data-kind="services">${t('Открыть услуги')}</button>`}`}
      <p class="fine">${t('Одна монетка — один визит. Считаем только прошедшие визиты: клиент ждал и занял освободившееся время или записался сам за две недели после приглашения бота.')}</p>`;
  }

  // сумма набегает, пока падают монетки
  function countUp(el) {
    const to = el && Number(el.dataset.sum);
    if (!to || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const from = performance.now() + 250, time = Math.min(1500, 700 + earned().visits * 60);
    (function tick(now) {
      const p = Math.min(1, Math.max(0, (now - from) / time));
      el.textContent = money(Math.round(to * (1 - (1 - p) ** 3)));
      if (p < 1 && el.isConnected) requestAnimationFrame(tick);
    }(performance.now()));
  }
  function sawEarned() {
    try { localStorage.setItem(seenKey(), earned().all.visits); } catch (e) { /* хранилище закрыто */ }
    $$('.earned-coin').forEach((el) => el.classList.remove('fresh'));
  }

  function shareLink() {
    haptic.tap();
    const url = `https://t.me/share/url?url=${encodeURIComponent(S.boot.account.link)}&text=${encodeURIComponent(t('Записаться ко мне онлайн'))}`;
    if (has('6.1')) tg.openTelegramLink(url); else window.open(url, '_blank');
  }

  const bare = (link) => esc(link.replace('https://', ''));
  // три шага, что делать со ссылкой: открываются стрелкой на карточке, выбор запоминается
  const linkSteps = () => steps([t('Скопируйте ссылку и отправьте клиенту: в Instagram, WhatsApp или Telegram'), t('Клиент сам выберет услугу и время'), t('Заявка придёт сюда и в бот. Нажмите «Подтвердить»')]);
  let howOpen = false;
  try { howOpen = localStorage.getItem('how') === 'open'; } catch (e) { /* хранилище закрыто */ }
  function toggleHow(el) {
    haptic.tap();
    howOpen = !howOpen;
    el.setAttribute('aria-expanded', howOpen);
    el.closest('.linkbox').classList.toggle('how', howOpen);   // без перерисовки экрана: карточка складывается плавно
    try { localStorage.setItem('how', howOpen ? 'open' : 'closed'); } catch (e) { /* хранилище закрыто */ }
  }

  // карточка со ссылкой в своём цвете из настроек. Нажали на саму ссылку — тоже скопировалась
  const PAW = '<path d="M12 11.6c-3 0-5.6 3-5.6 5.6 0 2 1.4 3 3 3 1.1-.3 1.7-.6 2.6-.6s1.5.6 2.6.6c1.6 0 3-1 3-3 0-2.6-2.6-5.6-5.6-5.6z"/><ellipse cx="5" cy="11.2" rx="2" ry="2.7" transform="rotate(-24 5 11.2)"/><ellipse cx="9.2" cy="6.7" rx="2.1" ry="3" transform="rotate(-8 9.2 6.7)"/><ellipse cx="14.8" cy="6.7" rx="2.1" ry="3" transform="rotate(8 14.8 6.7)"/><ellipse cx="19" cy="11.2" rx="2" ry="2.7" transform="rotate(24 19 11.2)"/>';
  const passUrl = (link) => `<button class="pass-url" data-act="copy-link">${bare(link).replace(/^(.+start(?:app)?=)(.+)$/, '$1<b>$2</b>')}</button>`;
  const passTop = (link, end) => `<svg class="pass-paw" viewBox="0 0 24 24" aria-hidden="true">${PAW}</svg><div class="pass-top"><button class="pass-face" data-act="wink" tabindex="-1" aria-hidden="true">${window.ZCat.face()}</button>
        <div class="pass-main"><div class="pass-name">${t('Ссылка для клиентов')}</div>${passUrl(link)}</div>${end}</div>`;
  // не выше карточки с кошкой; всегда открытые шаги (open) — только в конце регистрации
  const linkCard = (link, open) => `<div class="group linkbox ${open || howOpen ? 'how' : ''}"><div class="pass">
        ${passTop(link, open ? '' : `<button class="pass-how" data-act="toggle-how" aria-expanded="${howOpen}" aria-label="${t('Как пользоваться ссылкой')}">${icon('chevron')}</button>`)}
        <div class="btn-row"><button class="btn pass-copy" data-act="copy-link">${icon('copy', 'ic-sm')}<span>${t('Скопировать')}</span></button>
        <button class="btn pass-send" data-act="share-link">${icon('share', 'ic-sm')}${t('Отправить')}</button></div></div>
      <div class="fold-body"><div>${linkSteps()}</div></div></div>`;
  // записи уже есть — одной строкой
  const linkRow = (link) => `<div class="group linkbox mini"><div class="pass">${passTop(link, `<button class="pass-round pass-copy" data-act="copy-link" aria-label="${t('Скопировать')}">${icon('copy', 'ic-sm')}</button>
        <button class="pass-round pass-send" data-act="share-link" aria-label="${t('Отправить')}">${icon('share', 'ic-sm')}</button>`)}
      <button class="pass-story" data-act="story">${icon('window', 'ic-sm')}<span>${t('Свободные окошки для сторис')}</span>${icon('chevron', 'ic-sm')}</button></div></div>`;

  // кнопка на пару секунд отвечает галочкой
  let copiedTimer;
  function showCopied(el) {
    const box = el.closest('.linkbox'), btn = box && $('.pass-copy', box);
    if (!btn) return;
    const put = (ic, text) => { $('.ic', btn).outerHTML = icon(ic, 'ic-sm'); if ($('span', btn)) $('span', btn).textContent = text; };
    clearTimeout(copiedTimer);
    put('check', t('Скопировано'));
    copiedTimer = setTimeout(() => put('copy', t('Скопировать')), 1800);
  }

  // ── график клиентов по дням недели ────────────────────────────────────
  // большой: в кабинете и по кнопке рядом с датой; недели листаются, день можно нажать

  const WEEK = { data: null, day: '', ask: 0 };   // data пусто — эта неделя: она приходит вместе с записями
  const total = (days, key) => days.reduce((sum, d) => sum + d[key], 0);

  // высота считается от нуля; четыре клиента и меньше на весь рост не растягиваем
  function weekBars(days, on) {
    const top = Math.max(4, ...days.map((d) => d.clients));
    return `<div class="bars">${days.map((d, i) => `<button class="bar ${d.day === on ? 'on' : ''} ${d.clients ? '' : 'zero'}" data-act="week-day" data-day="${d.day}" aria-label="${dayLong(d.day)}: ${plural(d.clients, clientsWord())}">
        <span class="bar-plot">${d.clients ? `<b>${d.clients}</b>` : ''}<i style="--h:${(d.clients / top).toFixed(3)}"></i></span><span class="bar-wd ${d.day === S.boot.today ? 'now' : ''}">${WD()[i]}</span></button>`).join('')}</div>`;
  }

  function weekBox() {
    const now = S.boot.stats && S.boot.stats.week;
    if (!now) return '';
    const days = WEEK.data || now, from = days[0].day, shift = Math.round((toDate(from) - toDate(now[0].day)) / 604800000);
    const day = days.find((d) => d.day === (WEEK.day || S.boot.today));
    const name = { 0: t('Эта неделя'), '-1': t('Прошлая неделя'), 1: t('Следующая неделя') }[shift];
    const range = `${dm(from)} – ${dm(days[6].day)}`;
    const go = (step, label, stop) => `<button class="week-go ${step < 0 ? 'back' : ''}" data-act="week" data-from="${addDays(from, step * 7)}" aria-label="${label}" ${stop ? 'disabled' : ''}>${icon('chevron')}</button>`;
    return `<div class="group weekbox"><div class="week-head">${go(-1, t('Раньше'), shift <= -52)}<div><b>${name || range}</b>${name ? `<span>${range}</span>` : ''}</div>${go(1, t('Позже'), shift >= 8)}</div>
      <div class="sum"><div><span>${t('Клиентов за неделю')}</span><b>${total(days, 'clients')}</b></div><div><span>${t('Доход за неделю')}</span><b>${money(total(days, 'revenue'))}</b></div></div>
      ${weekBars(days, day && day.day)}
      <p class="week-day">${day ? `<b>${dayLong(day.day)}</b><span>${plural(day.clients, clientsWord())}${day.revenue ? ' · ' + money(day.revenue) : ''}</span>` : t('Нажмите на день, чтобы посмотреть')}</p></div>`;
  }

  const paintWeek = () => $$('.weekbox').forEach((el) => { el.outerHTML = weekBox(); });
  function resetWeek() { WEEK.data = null; WEEK.day = ''; WEEK.ask += 1; }
  function openWeek() {
    haptic.tap();
    resetWeek();
    openSheet({ title: t('Клиенты по дням'), body: weekBox(), onClose: resetWeek });
  }
  async function showWeek(from) {
    haptic.select();
    const ask = WEEK.ask += 1;
    try {
      const data = from === S.boot.stats.week[0].day ? null : (await api(`/week?from=${from}`)).days;
      if (ask !== WEEK.ask) return;   // уже нажали дальше или закрыли
      WEEK.data = data; WEEK.day = '';
      paintWeek();
    } catch (e) { handleError(e); }
  }

  // ── вкладка «Кабинет» ─────────────────────────────────────────────────

  function viewCabinet() {
    const a = S.boot.account;
    const row = (act, attrs, ic, title, value = '', cls = '') => `<button class="row" data-act="${act}" ${attrs}><span class="role-ic">${icon(ic)}</span>
        <div class="row-main"><div class="row-title">${title}</div></div>${value ? `<span class="row-value ${cls}">${value}</span>` : ''}<span class="chev">${icon('chevron', 'ic-sm')}</span></button>`;
    const look = S.boot.demo ? '' : row('switch-role', 'data-role="client"', 'user', t('Посмотреть глазами клиента'));
    if (!a) {
      return `<section class="page"><header class="hero">${heroTop(esc(S.boot.salon.name))}<h1 class="hero-title">${t('Настройки')}</h1></header>
        ${weekBox()}${look ? `<div class="group own">${look}</div>` : ''}<div class="own"></div>${settingsBody()}</section>`;
    }
    const sub = a.subscription;
    const until = { free: t('Бесплатно'), over: t('Закончилась') }[sub.state] || t('до {date}', { date: dm(sub.until) });
    return `<section class="page"><header class="hero">${heroTop(esc(S.boot.salon.name))}<h1 class="hero-title">${t('Кабинет')}</h1></header>
      ${linkCard(a.link)}<p class="fine">${t('Отправляйте её клиентам и поставьте в шапку профиля. По ней человек сразу записывается к вам.')}</p>
      <div class="group own menu">
        ${row('cabinet', 'data-kind="services"', 'scissors', t('Услуги и цены'), a.services.length)}
        ${row('cabinet', 'data-kind="paws"', 'paw', t('Карта с лапками'), a.paws.active ? `−${a.paws.percent} %` : t('Выключена'))}
        <div class="row duo"><button class="row-go" data-act="prepay"><span class="role-ic">${icon('card')}</span>
          <span class="row-main"><span class="row-title">${t('Предоплата')}</span><span class="row-sub">${a.prepay.active ? money(a.prepay.amount) : t('Выключена')}</span></span><span class="chev">${icon('chevron', 'ic-sm')}</span></button>
          <label class="switch"><input type="checkbox" data-change="prepay" aria-label="${t('Просить предоплату')}" ${a.prepay.active ? 'checked' : ''}><span></span></label></div>
        <label class="row"><span class="role-ic">${icon('check')}</span>
          <div class="row-main"><div class="row-title">${t('Автоподтверждение')}</div><div class="row-sub wrap">${!S.boot.salon.auto ? t('Вы отвечаете на каждую запись') : a.prepay.active ? t('Записи с предоплатой ждут вас') : t('Новые записи подтверждаются сразу')}</div></div>
          <span class="switch"><input type="checkbox" data-change="auto" ${S.boot.salon.auto ? 'checked' : ''}><span></span></span></label>
        ${sub.state === 'over' ? '' : row('story', '', 'window', t('Картинка для сторис'))}
        ${row('profile-edit', '', 'pin', t('Имя, адрес, телефон'), a.profile.address ? '' : t('Нет адреса'), a.profile.address ? '' : 'red')}
        ${earned() ? row('cabinet', 'data-kind="earned"', 'coin', t('Zabook вернул вам'), earned().sum ? money(earned().sum) : '') : ''}
        ${row('cabinet', 'data-kind="subscription"', 'wallet', t('Подписка'), until, sub.state === 'over' ? 'red' : '')}
        ${row('key', '', 'key', t('Ключ для входа'))}
        ${cabinets().length ? row('cabinets', '', 'briefcase', t('Мои кабинеты'), cabinets().length) : S.boot.can_add ? row('wiz-open', '', 'plus', t('Добавить ещё кабинет')) : ''}
        ${look}
        ${row('settings', '', 'gear', t('Настройки'))}
      </div>
      <div class="sec-title">${t('Записи и доход')}</div>${weekBox()}</section>`;
  }

  // подтверждать записи самому или сразу
  async function switchAuto(on, el) {
    try { await api('/settings', { method: 'PUT', body: { auto: on } }); } catch (e) { el.checked = !on; return handleError(e); }
    haptic.select();
    S.boot.salon.auto = on;
    render();
  }

  function servicesBody() {
    const rows = S.boot.account.services.map((s) => `<button class="row" data-act="svc-edit" data-id="${s.id}">
        <div class="row-main"><div class="row-title wrap">${esc(s.title)}</div><div class="row-sub">${dur(s.duration)}</div></div>
        <span class="row-value">${money(s.price)}</span><span class="chev">${icon('chevron', 'ic-sm')}</span></button>`).join('');
    return `<div class="group">${rows}<button class="row" data-act="svc-edit"><div class="row-title accent">${t('Добавить услугу')}</div></button></div>
      <p class="fine">${t('Нажмите на услугу, чтобы изменить её.')}</p>`;
  }

  const promoNote = (later) => (later
    ? `<p class="fine">${t('Это стартовая цена, потом будет {price}. Кто оформил подписку сейчас, продлевает по нынешней цене.', { price: esc(later) })}</p>` : '');

  function subscriptionBlock(sub) {
    const date = dmLong(sub.until);
    const [label, value, cls] = {
      free: [t('Кабинет владельца'), t('Бесплатно'), ''],
      trial: [t('Пробный период'), t('до {date}', { date }), ''],
      active: [t('Оплачена'), t('до {date}', { date }), ''],
      over: [t('Закончилась'), date, 'red'],
    }[sub.state];
    const note = {
      free: '',
      trial: t('Потом {price} за 30 дней. Сама подписка не включится и деньги не спишутся.', { price: esc(sub.price) }),
      active: sub.auto ? t('Продлевается сама каждые 30 дней. Отключить можно в настройках Telegram, раздел «Мои звёзды».') : '',
      over: t('Новые клиенты пока не могут записаться. Ваши записи, клиенты и график на месте.'),
    }[sub.state];
    const button = sub.state === 'free' || (sub.auto && sub.state === 'active') ? ''
      : `<button class="row" data-act="subscribe"><div class="row-title accent">${t('Продлить на 30 дней')}</div><div class="row-value">${esc(sub.price)}</div></button>`;
    const back = earned() && earned().sum ? `<div class="row"><div class="row-main"><div class="row-title">${t('Zabook вернул вам')}</div><div class="row-sub">${t('за последние 30 дней')}</div></div><b class="row-value earned-sum">${money(earned().sum)}</b></div>` : '';
    const made = sub.made && sub.made.visits && sub.state !== 'free' ? `<div class="group sub-sum"><div class="row"><div class="row-main"><div class="row-title">${plural(sub.made.visits, t('запись|записи|записей'))}</div><div class="row-sub">${sub.made.trial ? t('за пробный период') : t('за последние 30 дней')}</div></div><b class="row-value earned-sum">${money(sub.made.sum)}</b></div>${back}</div>` : back && `<div class="group sub-sum">${back}</div>`;
    return `${made}<div class="group"><div class="row"><div class="row-title">${label}</div><div class="row-value ${cls}">${value}</div></div>${button}</div>
      ${note ? `<p class="fine">${note}</p>` : ''}${button ? promoNote(sub.later_price) : ''}${cabinets().length && sub.state !== 'free' ? `<p class="fine">${t('Подписка одна на все кабинеты.')}</p>` : ''}`;
  }

  // карта с лапками: показываем так, как её увидит клиент; всё сохраняется сразу
  function pawsBody() {
    const p = S.boot.account.paws;
    return `<div class="group"><div class="row"><div class="row-main"><div class="row-title">${t('Карта с лапками')}</div></div>
          <label class="switch"><input type="checkbox" data-change="paws" id="pw-on" ${p.active ? 'checked' : ''}><span></span></label></div>
        ${p.active ? pick(t('Сколько визитов'), 'pw-goal', options(p.goals, p.goal, String), 'data-change="paws"') + pick(t('Скидка'), 'pw-percent', options(p.percents, p.percent, (x) => `${x} %`), 'data-change="paws"') : ''}</div>
      <p class="fine">${(isTom() ? t('За каждый визит кот ставит клиенту лапку. Когда карта заполнится, следующая запись сама станет дешевле. Визиты считаются с того дня, когда вы включили карту.') : t('За каждый визит кошка ставит клиенту лапку. Когда карта заполнится, следующая запись сама станет дешевле. Визиты считаются с того дня, когда вы включили карту.'))}</p>
      ${p.active ? `<div class="sec-title">${t('Так видит клиент')}</div><div class="group pawcard">${pawMarks({ goal: p.goal, count: Math.max(1, p.goal - 2) })}<p>${pawText({ goal: p.goal, count: Math.max(1, p.goal - 2), percent: p.percent })}</p></div>` : ''}`;
  }
  async function savePaws() {
    const p = S.boot.account.paws, now = { active: $('#pw-on').checked, goal: Number(($('#pw-goal') || {}).value) || p.goal, percent: Number(($('#pw-percent') || {}).value) || p.percent };
    haptic.select();
    S.boot.account.paws = { ...p, ...now };
    setTimeout(refreshCabinet, 220);   // дать выключателю доехать
    try {
      await api('/account/paws', { method: 'PUT', body: now });
      S.clients = null;
      if (S.tab === 'cabinet') render();
    } catch (e) { S.boot.account.paws = p; refreshCabinet(); handleError(e); }
  }

  // ── картинка «Свободные окошки» для сторис ────────────────────────────

  const STORY_DAYS = 7;
  // семь рабочих дней: где есть время — окошки, где нет — «всё занято». Короче самой быстрой услуги не показываем
  function storyRows() {
    const least = Math.min(...S.boot.services.map((s) => s.duration));
    return S.days.filter((d) => d.day >= S.boot.today && d.hours && (d.free.length || (d.bookings.length && d.day > S.boot.today))).slice(0, STORY_DAYS).map((d) => ({
      day: d.day, wd: WD()[weekday(d.day)], num: String(dayNum(d.day)),
      slots: d.free.filter(([s, e]) => e - s >= least).map(([s, e]) => (e - s >= 2 * least && e - s >= 90 ? range(s, e) : hm(s))),
    }));
  }
  const canShare = (file) => { try { return !!(navigator.canShare && navigator.canShare({ files: [file] })); } catch (e) { return false; } };
  async function openStory() {
    haptic.tap();
    if (!S.days.length || S.daysStale) await loadDays().catch(handleError);
    const rows = storyRows(), free = rows.filter((r) => r.slots.length);
    if (!free.length) return toast(rows.length ? t('На этой неделе всё занято. Показывать нечего!') : t('Сначала откройте рабочие дни в «Графике».'));
    const mine = { ...S.boot.account.story }, base = storyBase();
    const story = { mine, tab: 'room', target: 'wall', file: null, work: Promise.resolve(), queued: false };
    story.style = () => ({ ...base, ...mine });
    const name = S.boot.salon.name, title = t('Свободные окошки');
    const data = () => ({
      title: mine.title || title, name: mine.name ?? name, dates: rows.length > 1 ? `${dmLong(rows[0].day)} – ${dmLong(rows[rows.length - 1].day)}` : dmLong(rows[0].day),
      rows, busy: t('всё занято'), link: S.boot.account.link.replace('https://', ''), sign: `@${S.boot.account.link.split('/').pop().split('?')[0]}`,
    });
    const tabs = [['room', t('Стиль')], ['color', t('Цвет')], ['font', t('Шрифт')], ['text', t('Текст')]];
    const sheet = openSheet({
      title: t('Картинка для сторис'),
      body: `<canvas class="story" width="1080" height="1920"></canvas><div class="seg st-tabs">${tabs.map(([id, label]) => `<button data-stab="${id}">${label}</button>`).join('')}</div>
        <div class="st-panel"></div><p class="fine">${t('В Instagram добавьте на картинку наклейку «Ссылка». Ваша ссылка скопируется сама, останется вставить.')}</p>`,
      onClose: () => { if (saving) { clearTimeout(saving); save(); } },
    });
    const canvas = $('.story', sheet.el), panel = $('.st-panel', sheet.el);

    // рисуем только последнее: пока палец едет по палитре, лишние кадры пропускаем
    let later = null, saving = null;
    const fresh = async () => { await story.work; story.file = story.file || new Promise((ok) => canvas.toBlob(ok, 'image/jpeg', 0.92)).then((blob) => new File([blob], 'zabook.jpg', { type: 'image/jpeg' })); return story.file; };
    const paint = () => {
      story.file = null;
      clearTimeout(later); later = setTimeout(fresh, 300);
      if (story.queued) return story.work;
      story.queued = true;
      story.work = story.work.then(() => { story.queued = false; story.file = null; return window.ZStory.draw(canvas, story.style(), data()); }).catch(handleError);
      return story.work;
    };
    const save = () => { saving = null; S.boot.account.story = { ...mine }; api('/account/story-style', { method: 'PUT', body: mine }).catch(handleError); };
    const changed = () => { clearTimeout(saving); saving = setTimeout(save, 700); paint(); };
    const put = (key, value) => { if (value === undefined) delete mine[key]; else mine[key] = value; changed(); };
    const show = (tab = story.tab) => {
      story.tab = tab;
      $$('[data-stab]', sheet.el).forEach((b) => b.classList.toggle('on', b.dataset.stab === tab));
      panel.innerHTML = STORY_PANEL[tab](story, { title, name });
      if (tab === 'font') window.ZStory.FONTS.forEach((id) => window.ZStory.loadFont(id));
    };
    sheet.el.addEventListener('click', (e) => {
      const at = (q) => e.target.closest(q);
      if (at('canvas')) { haptic.tap(); canvas.classList.toggle('big'); $('.sheet-body', sheet.el).scrollTop = 0; }
      const tab = at('[data-stab]'), pick = at('[data-set]'), target = at('[data-target]'), act = at('[data-story]');
      if (tab) { haptic.select(); show(tab.dataset.stab); }
      if (target) { haptic.select(); story.target = target.dataset.target; show(); }
      if (pick) { haptic.select(); put(pick.dataset.set, pick.dataset.value || undefined); show(); }
      if (at('[data-sreset]')) { haptic.tap(); Object.keys(mine).forEach((k) => delete mine[k]); changed(); show(); }
      if (act) sendStory(act, fresh);
    });
    sheet.el.addEventListener('input', (e) => {
      const key = e.target.dataset.stext;
      if (key) {
        const v = e.target.value.trim(), same = v === { title, name }[key];
        put(key, same || (key === 'title' && !v) ? undefined : v);
        $$('.st-word', panel).forEach((b) => b.classList.toggle('on', b.textContent === (mine.title || title)));
      }
      if (e.target.dataset.sat !== undefined) colorTo({ s: Number(e.target.value) / 100 });
    });
    // палитра: оттенок по горизонтали, вверх светлее, вниз темнее; ползунок под ней — насыщенность
    const colorTo = (part) => {
      const pad = $('.st-pad', panel), hsl = { h: Number(pad.dataset.h), s: Number(pad.dataset.s), l: Number(pad.dataset.l), ...part };
      Object.assign(pad.dataset, hsl);
      const hex = hexOf(fromHsl(hsl.h, hsl.s, hsl.l));
      pad.style.cssText = padStyle(hsl); $('i', pad).style.cssText = pointStyle(hsl, hex);
      $('.st-sat', panel).style.cssText = satStyle(hsl); $('.st-sat', panel).value = hsl.s * 100;
      $$('.st-col.on', panel).forEach((b) => b.classList.remove('on'));
      put(story.target, hex);
    };
    let drag = null;
    const move = (e) => {
      const box = drag.getBoundingClientRect(), k = (v, from, size) => Math.max(0, Math.min(1, (v - from) / size));
      colorTo({ h: Math.min(0.999, k(e.clientX, box.left, box.width)), l: PAD_TOP - PAD_ROOM * k(e.clientY, box.top, box.height) });
    };
    panel.addEventListener('pointerdown', (e) => { drag = e.target.closest('.st-pad'); if (!drag) return; e.preventDefault(); drag.setPointerCapture(e.pointerId); drag.classList.add('drag'); move(e); });
    panel.addEventListener('pointermove', (e) => { if (drag) move(e); });
    for (const name of ['pointerup', 'pointercancel']) panel.addEventListener(name, () => { if (drag) { drag.classList.remove('drag'); drag = null; haptic.select(); } });

    show();
    await paint();
    const share = canShare(await fresh()), tgStory = has('7.8');
    const chat = `<button class="btn ${share ? 'soft' : 'primary'}" data-story="chat">${t('Прислать в чат')}</button>`, own = tgStory ? `<button class="btn soft" data-story="telegram">${t('История Telegram')}</button>` : '';
    sheet.set('foot', `${share ? `<button class="btn primary" data-story="share">${icon('share', 'ic-sm')}${t('Поделиться')}</button>` : ''}<div class="btn-row story-acts">${share ? chat + own : own + chat}</div>`);
  }

  // пока мастер ничего не менял: спокойная комната в цвет его оформления, за окном — то же время суток, что сейчас
  function storyBase() {
    const own = colorNow();
    const cat = isTom() ? 'black' : 'white';
    if (isMono()) return { room: 'loft', view: 'gray', cat, wall: currentScheme() === 'dark' ? '#161618' : '#ffffff', chip: '', ink: '', font: 'strict' };
    return { room: 'clean', view: window.ZScene.part(nowMin()), cat, wall: own ? hexOf(fromHsl(hslOf(rgbOf(own))[0], 0.5, 0.89)) : '#f3e7da', chip: '', ink: '', font: 'strict' };
  }
  const STORY_COLORS = {
    wall: ['#f3e7da', '#ffffff', '#e8cfc4', '#eac7cb', '#c9d3bf', '#c5dae8', '#d5cce6', '#b9694c', '#6d2438', '#1f4a40', '#1f2c4d', '#1a1a1c'],
    chip: ['#1c1c1f', '#ffffff', '#c9a35f', '#e8c98f', '#8a5a44', '#b5475f', '#e0708f', '#5f7f5f', '#3f7f9f', '#5a56a8', '#6d2438', '#1f2c4d'],
    ink: ['#1c1c1f', '#ffffff', '#4a3528', '#6d2438', '#1f4a40', '#1f2c4d', '#c9a35f', '#e8c98f', '#b5475f', '#5a56a8', '#8c8c93', '#f3e7da'],
  };
  const PAD_TOP = 0.97, PAD_ROOM = 0.87;   // самый светлый цвет вверху палитры и сколько до самого тёмного
  const padStyle = ({ s }) => `--s: ${Math.round(s * 100)}%`;
  const pointStyle = ({ h, l }, hex) => `left: ${(h * 100).toFixed(1)}%; top: ${(Math.max(0, Math.min(1, (PAD_TOP - l) / PAD_ROOM)) * 100).toFixed(1)}%; background: ${hex}`;
  const satStyle = ({ h, l }) => { const at = (s) => hexOf(fromHsl(h, s, Math.max(0.3, Math.min(0.7, l)))); return `background: linear-gradient(to right, ${at(0)}, ${at(1)})`; };
  const storySeg = (key, now, list) => `<div class="seg" role="group">${list.map(([id, label]) => `<button class="${id === now ? 'on' : ''}" data-set="${key}" data-value="${id}">${label}</button>`).join('')}</div>`;
  const STORY_PANEL = {
    room({ style, mine }) {
      const s = style();
      return storySeg('room', s.room, [['clean', t('Спокойный')], ['cozy', t('Уютный')], ['loft', t('Лофт')]])
        + storySeg('view', s.view, [['morning', t('Утро')], ['day', t('День##время суток')], ['evening', t('Вечер')], ['night', t('Ночь')], ['gray', t('Ч/б')]])
        + storySeg('cat', s.cat, [['white', t('Белая кошка')], ['black', t('Чёрный кот')]])
        + (Object.keys(mine).length ? `<button class="btn soft st-reset" data-sreset>${t('Вернуть как было')}</button>` : '');
    },
    color({ style, target, mine }) {
      const now = target === 'wall' ? style().wall : mine[target] || window.ZStory.tones(style())[target], [h, own, l] = hslOf(rgbOf(now)), sat = own < 0.12 ? 0.5 : own, hsl = { h, s: sat, l };   // у чёрного и белого оттенка нет, а палитра всё равно цветная
      const auto = target === 'wall' ? '' : `<button class="st-col auto ${mine[target] ? '' : 'on'}" data-set="${target}" data-value="" aria-label="${t('Подобрать само')}">${t('Авто')}</button>`;
      return `<div class="seg" role="group">${[['wall', t('Фон')], ['chip', t('Время')], ['ink', t('Буквы')]].map(([id, label]) => `<button class="${id === target ? 'on' : ''}" data-target="${id}">${label}</button>`).join('')}</div>
        <div class="st-cols">${auto}${STORY_COLORS[target].map((hex) => `<button class="st-col ${hex === (target === 'wall' ? now : mine[target]) ? 'on' : ''}" style="--c: ${hex}" data-set="${target}" data-value="${hex}" aria-label="${hex}"></button>`).join('')}</div>
        <div class="st-pad" data-h="${h}" data-s="${sat}" data-l="${l}" style="${padStyle(hsl)}" aria-label="${t('Проведите пальцем по палитре')}"><i style="${pointStyle(hsl, now)}"></i></div>
        <label class="st-range"><span>${t('Мягче')}</span><input class="st-sat" type="range" min="0" max="100" data-sat value="${sat * 100}" style="${satStyle(hsl)}" aria-label="${t('Насыщенность')}"><span>${t('Ярче')}</span></label>`;
    },
    font({ style }) {
      const names = { plain: t('Простой'), strict: t('Строгий'), wide: t('Широкий'), narrow: t('Узкий'), slim: t('Изящный'), book: t('Книжный'), hand: t('От руки'), script: t('Нарядный') };
      return `<div class="st-fonts" role="group">${window.ZStory.FONTS.map((id) => `<button class="${id === style().font ? 'on' : ''}" data-set="font" data-value="${id}"><b class="f-${id}">Аа</b><span>${names[id]}</span></button>`).join('')}</div>`;
    },
    text({ mine }, { title, name }) {
      const now = mine.title || title;
      return `<div class="group fields"><input class="field" data-stext="title" maxlength="40" autocomplete="off" placeholder="${t('Заголовок')}" aria-label="${t('Заголовок')}" value="${esc(now)}">
          <input class="field" data-stext="name" maxlength="40" autocomplete="off" placeholder="${t('Подпись')}" aria-label="${t('Подпись')}" value="${esc(mine.name ?? name)}"></div>
        <div class="st-cols">${[title, t('Запись открыта'), t('Есть места'), t('Жду вас')].map((x) => `<button class="st-word ${x === now ? 'on' : ''}" data-set="title" data-value="${x === title ? '' : x}">${x}</button>`).join('')}</div>`;
    },
  };
  async function sendStory(btn, fresh) {
    const how = btn.dataset.story;
    copyText(S.boot.account.link).catch(() => {});   // сразу по нажатию: позже телефон не разрешит
    btn.classList.add('loading');
    try {
      const file = await fresh();
      if (how === 'share') await navigator.share({ files: [file] });
      else if (how === 'chat') { await api('/account/story?to=chat', { method: 'POST', body: file }); toast(t('Картинка ждёт вас в чате с ботом')); }
      else tg.shareToStory((await api('/account/story', { method: 'POST', body: file })).url, { text: S.boot.account.link });
      haptic.ok();
    } catch (e) { if (e.name !== 'AbortError') handleError(e instanceof ApiError ? e : new ApiError(t('Не получилось. Нажмите «Прислать в чат».'), 0)); }
    btn.classList.remove('loading');
  }

  const CABINET = {
    paws: [() => t('Карта с лапками'), pawsBody],
    earned: [() => t('Zabook вернул вам'), earnedBody],
    services: [() => t('Услуги и цены'), servicesBody],
    subscription: [() => t('Подписка'), () => subscriptionBlock(S.boot.account.subscription)],
  };
  function openCabinet(kind) {
    if (!S.boot.account) return;
    haptic.tap();
    const [title, body] = CABINET[kind];
    S.cabinet = openSheet({ title: title(), body: body() });
    S.cabinet.kind = kind;
    if (kind === 'earned') { countUp($('[data-sum]', S.cabinet.el)); sawEarned(); }
  }

  function refreshCabinet() {
    if (S.cabinet && stack.includes(S.cabinet) && S.boot.account) S.cabinet.set('body', CABINET[S.cabinet.kind][1]());
  }

  // После правок берём всё заново: услуги, цены и адрес видны на многих экранах
  async function accountCall(path, method, body, btn, okText) {
    btn.classList.add('loading');
    try {
      await api(path, { method, body });
      haptic.ok();
      closeSheet();
      await reloadAll();
      refreshCabinet();
      toast(okText);
    } catch (e) {
      btn.classList.remove('loading');
      handleError(e);
    }
  }

  async function subscribe(btn) {
    btn.classList.add('loading');
    try {
      const res = await api('/account/subscribe', { method: 'POST' });
      if (res.invoice && has('6.1')) {
        tg.openInvoice(res.invoice, async (status) => {
          if (status !== 'paid') return;
          haptic.ok();
          await new Promise((ok) => setTimeout(ok, 1500));   // бот узнаёт об оплате отдельным сообщением
          await loadBoot().catch(() => {});
          refreshCabinet();
          render();
        });
      } else if (res.asked) {
        haptic.ok();
        toast(t('Просьба отправлена. Вам напишут в Telegram, как оплатить.'));
      }
    } catch (e) { handleError(e); }
    btn.classList.remove('loading');
  }

  // ── услуга: новая или правка ──────────────────────────────────────────

  const parsePrice = (v) => { const d = String(v).trim().replace(/[.,]\d{1,2}$/, '').replace(/\D/g, ''); return d ? Number(d) : null; };
  const durations = (cur) => {
    const list = [];
    for (let m = 15; m <= 720; m += m < 180 ? 15 : 30) list.push(m);
    if (cur && !list.includes(cur)) list.push(cur);
    return list.sort((a, b) => a - b);
  };
  const repeatLabel = (d) => (!d ? t('Не напоминать') : d >= 60 ? t('Через {n}', { n: plural(d / 30, t('месяц|месяца|месяцев')) }) : t('Через {n}', { n: plural(d / 7, t('неделю|недели|недель')) }));
  const options = (list, cur, label) => list.map((v) => `<option value="${esc(v)}" ${v === cur ? 'selected' : ''}>${esc(label(v))}</option>`).join('');
  const field = (label, id, value, attrs = '') => `<label class="row fr"><span class="fr-name">${label}</span><input id="${id}" value="${esc(value == null ? '' : value)}" autocomplete="off" ${attrs}></label>`;
  const pick = (label, id, opts, attrs = '') => `<label class="row fr"><span class="row-title">${label}</span><span class="sel-wrap end"><select id="${id}" ${attrs}>${opts}</select></span></label>`;

  // save(service, кнопка) — что сделать с готовой услугой, remove — если её можно удалить
  function openServiceSheet(s, { sign, repeats, save, remove }) {
    haptic.tap();
    const v = s || { title: '', price: null, duration: 60, description: '', repeat_days: 0 };
    const sheet = openSheet({
      title: s ? t('Услуга') : t('Новая услуга'),
      body: `<div class="group">
          ${field(t('Название'), 'sv-title', v.title, `maxlength="60" placeholder="${t('Маникюр')}"`)}
          ${field(t('Цена, {sign}', { sign: esc(sign) }), 'sv-price', v.price, 'inputmode="numeric" maxlength="10" placeholder="0"')}
          ${pick(t('Длительность'), 'sv-dur', options(durations(v.duration), v.duration, dur))}
        </div>
        <div class="sec-title">${t('Необязательно')}</div>
        <div class="group">
          ${field(t('Описание'), 'sv-desc', v.description, `maxlength="160" placeholder="${t('Что входит')}"`)}
          ${pick(t('Позвать снова'), 'sv-repeat', options(repeats, v.repeat_days || 0, repeatLabel))}
        </div>
        <p class="fine">${t('Если выбрать срок, бот сам напишет клиенту, что пора записаться снова.')}</p>
        ${s && remove ? `<div class="group own"><button class="row" id="sv-del"><div class="row-title red">${t('Удалить услугу')}</div></button></div>` : ''}`,
      foot: `<button class="btn primary" id="sv-save">${t('Сохранить')}</button>`,
    });
    const read = () => ({
      title: $('#sv-title', sheet.el).value.trim(), price: parsePrice($('#sv-price', sheet.el).value), duration: Number($('#sv-dur', sheet.el).value),
      description: $('#sv-desc', sheet.el).value.trim(), repeat_days: Number($('#sv-repeat', sheet.el).value),
    });
    const btn = $('#sv-save', sheet.el);
    const check = () => { const x = read(); btn.disabled = x.title.length < 2 || x.price == null; };
    sheet.el.addEventListener('input', check);
    check();
    btn.addEventListener('click', () => save(read(), btn));
    const del = $('#sv-del', sheet.el);
    if (del) del.addEventListener('click', () => remove(del));
  }

  function editAccountService(id) {
    const a = S.boot.account;
    const s = a.services.find((x) => x.id === id);
    openServiceSheet(s, {
      sign: S.boot.salon.currency, repeats: a.repeat_options,
      save: (x, btn) => accountCall(`/account/services${s ? '/' + s.id : ''}`, s ? 'PUT' : 'POST', x, btn, s ? t('Сохранено') : t('Услуга добавлена')),
      remove: async (btn) => {
        if (await confirmDialog(t('Удалить услугу? Уже сделанные записи останутся.'))) accountCall(`/account/services/${s.id}`, 'DELETE', null, btn, t('Услуга удалена'));
      },
    });
  }

  // ── профиль ───────────────────────────────────────────────────────────

  const CONTACT_FIELDS = () => [
    ['address', t('Адрес'), `maxlength="160" placeholder="${t('Город, улица, дом')}"`],
    ['directions', t('Как найти'), `maxlength="160" placeholder="${t('Подъезд, этаж, код')}"`],
    ['phone', t('Телефон'), 'type="tel" inputmode="tel" maxlength="25" placeholder="+"'],
    ['telegram', 'Telegram', 'maxlength="60" placeholder="@" autocapitalize="off"'],
    ['instagram', 'Instagram', 'maxlength="60" placeholder="@" autocapitalize="off"'],
  ];

  function openProfile() {
    haptic.tap();
    const a = S.boot.account, p = a.profile;
    const sheet = openSheet({
      title: t('Профиль'),
      body: `<div class="group">
          ${field(t('Имя'), 'pf-master', p.master, 'maxlength="40"')}
          ${field(t('Название##салона'), 'pf-name', p.name === p.master ? '' : p.name, `maxlength="50" placeholder="${t('Если есть салон')}"`)}
          ${field(t('О себе'), 'pf-tagline', p.tagline, `maxlength="80" placeholder="${isMono() ? t('Барбершоп в центре') : t('Маникюр в центре')}"`)}
          ${pick(t('Валюта'), 'pf-currency', options(a.currencies.map((c) => c.code), p.currency, (c) => currencyLabel(a.currencies, c)))}
        </div>
        <div class="sec-title">${t('Контакты')}</div>
        <div class="group">${CONTACT_FIELDS().map(([id, label, attrs]) => field(label, 'pf-' + id, p[id], attrs)).join('')}</div>
        <p class="fine">${t('Контакты видят клиенты. Всё, что не заполнено, просто не показывается.')}</p>`,
      foot: `<button class="btn primary" id="pf-save">${t('Сохранить')}</button>`,
    });
    const btn = $('#pf-save', sheet.el);
    btn.addEventListener('click', () => {
      const body = {};
      for (const id of ['master', 'name', 'tagline', 'currency', 'address', 'directions', 'phone', 'telegram', 'instagram']) body[id] = $('#pf-' + id, sheet.el).value.trim();
      accountCall('/account', 'PUT', body, btn, t('Сохранено'));
    });
  }

  const currencyLabel = (list, code) => { const c = list.find((x) => x.code === code); return c && c.sign !== code ? `${code}, ${c.sign}` : code; };

  // ── создание кабинета: четыре коротких шага ───────────────────────────

  let W = null;   // { step, form: ответ /signup, f: то, что ввёл мастер, busy, link }

  const WIZ = () => [
    W.more ? [t('Ещё один кабинет'), t('Свои услуги, график и ссылка для клиентов.')] : [t('Расскажите о себе'), t('Так вас увидят клиенты.')],
    [t('Услуги и цены'), t('Мы предложили частые услуги. Впишите цены, лишнее удалите.')],
    [t('Рабочее время'), t('В это время клиенты смогут записаться.')],
    [t('Куда приезжать клиентам?'), t('Адрес клиент увидит сразу, ещё до записи.')],
    [t('Выберите кошку'), t('Она будет жить в вашем кабинете, и клиенты по ссылке увидят её же.')],
  ];

  // Пояс телефона может не входить в список (например, Рим) — берём город, где время такое же зимой и летом
  function guessTz(list) {
    let mine = '';
    try { mine = Intl.DateTimeFormat().resolvedOptions().timeZone || ''; } catch (e) { /* старый браузер */ }
    if (mine === 'Europe/Kiev') mine = 'Europe/Kyiv';
    if (list.some((o) => o.id === mine)) return [mine, mine];
    const y = new Date().getFullYear();
    const moments = [Date.UTC(y, 0, 15), Date.UTC(y, 6, 15)];
    const shift = (id, ts) => {
      const p = {};
      for (const x of new Intl.DateTimeFormat('en-US', { timeZone: id, hourCycle: 'h23', year: 'numeric', month: 'numeric', day: 'numeric', hour: 'numeric', minute: 'numeric' }).formatToParts(ts)) p[x.type] = Number(x.value);
      return (Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute) - ts) / 60000;
    };
    const same = list.find((o) => { try { return moments.every((ts) => shift(o.id, ts) === -new Date(ts).getTimezoneOffset()); } catch (e) { return false; } });
    return [same ? same.id : 'Europe/Moscow', mine];
  }

  const TZ_CURRENCY = { 'Europe/Kyiv': 'UAH', 'Europe/Minsk': 'BYN', 'Asia/Almaty': 'KZT', 'Europe/Warsaw': 'PLN', 'Europe/Prague': 'CZK', 'Europe/Chisinau': 'MDL', 'Asia/Tbilisi': 'GEL',
    'Asia/Yerevan': 'AMD', 'Europe/Istanbul': 'TRY', 'Asia/Dubai': 'AED', 'Asia/Tashkent': 'UZS', 'Asia/Jerusalem': 'ILS', 'Europe/London': 'GBP', 'Europe/Berlin': 'EUR', 'Asia/Nicosia': 'EUR',
    'America/New_York': 'USD', 'America/Los_Angeles': 'USD' };

  async function openWizard() {
    haptic.tap();
    let form;
    try { form = await api('/signup'); } catch (e) { return handleError(e); }
    while (stack.length) closeSheet();
    const more = S.boot.account;   // кабинет уже есть, это ещё один
    const [tz, raw] = guessTz(form.tz_options);
    W = {
      step: 0, form, busy: false, more: !!more,
      f: { master: S.boot.user.first_name || '', name: '', craft: '', services: [], currency: TZ_CURRENCY[raw] || (tz === raw ? 'RUB' : 'EUR'),
        days: [0, 1, 2, 3, 4, 5], open: 600, close: 1140, tz, address: '', directions: '', phone: '', telegram: form.telegram, instagram: '' },
    };
    if (more) {   // человек тот же: имя, контакты и валюту второй раз не спрашиваем
      const { master, currency, address, directions, phone, telegram, instagram } = more.profile;
      Object.assign(W.f, { master, currency, address, directions, phone, telegram, instagram });
      if (form.tz_options.some((o) => o.id === S.boot.tz.id)) W.f.tz = S.boot.tz.id;
    }
    wizShow();
  }

  function wizShow() {
    renderTabbar();
    render({ keepScroll: false });
    window.scrollTo(0, 0);
  }

  function wizBack() {
    if (W.link) return wizFinish();
    haptic.select();
    if (W.step) W.step -= 1; else { W = null; setLook({ color: null, salon: salonCat(), ...S.boot.look }); }
    wizShow();
  }

  function viewWizard() {
    if (W.link) return viewWizardDone();
    const [title, sub] = WIZ()[W.step];
    const last = W.step === WIZ().length - 1;
    return `<section class="page wiz">
        <header class="hero"><div class="nav"><button class="nav-btn round" data-act="wiz-back" aria-label="${t('Назад')}">${icon(W.step ? 'back' : 'x')}</button>
          <div class="hero-kicker">${t('Шаг {n} из {total}', { n: W.step + 1, total: WIZ().length })}</div></div>
          <h1 class="hero-title">${title}</h1><p class="hero-sub">${sub}</p></header>
        ${[wizAbout, wizServices, wizTime, wizContacts, wizCat][W.step]()}
      </section>
      <div class="cta-bar show wiz-cta"><button class="btn primary ${W.busy ? 'loading' : ''}" data-act="wiz-next">${last ? t('Создать кабинет') : t('Дальше')}</button></div>`;
  }

  function wizAbout() {
    const f = W.f;
    return `<div class="group">
        ${field(t('Имя'), 'w-master', f.master, 'data-w="master" maxlength="40"')}
        ${field(t('Название##салона'), 'w-name', f.name, `data-w="name" maxlength="50" placeholder="${W.more ? t('Например, Ресницы') : t('Если есть салон')}"`)}
      </div>
      ${W.more ? `<p class="fine">${t('Если мастер тот же, время общее: запись в одном кабинете займёт его и в другом.')}</p>` : ''}
      <div class="sec-title">${t('Чем вы занимаетесь?')}</div>
      <div class="crafts" id="w-crafts">${W.form.crafts.map((c) => `<button class="${c.id === f.craft ? 'on' : ''}" data-act="wiz-craft" data-id="${c.id}" aria-pressed="${c.id === f.craft}">${esc(c.title)}</button>`).join('')}</div>`;
  }

  const wizSign = () => (W.form.currencies.find((c) => c.code === W.f.currency) || {}).sign || '';

  function wizServices() {
    const rows = W.f.services.map((s, i) => `<div class="row svc-row">
        <button class="row-main" data-act="wiz-svc" data-i="${i}"><div class="row-title">${esc(s.title)}</div><div class="row-sub">${dur(s.duration)}</div></button>
        <label class="price"><input data-price="${i}" inputmode="numeric" maxlength="10" placeholder="${t('Цена')}" value="${s.price == null ? '' : s.price}" aria-label="${t('Цена')}"><span>${esc(wizSign())}</span></label>
        <button class="svc-x" data-act="wiz-svc-del" data-i="${i}" aria-label="${t('Удалить услугу')}">${icon('x', 'ic-sm')}</button></div>`).join('');
    return `<div class="group">${pick(t('Валюта'), 'w-currency', options(W.form.currencies.map((c) => c.code), W.f.currency, (c) => currencyLabel(W.form.currencies, c)), 'data-change="wiz-currency"')}</div>
      <div class="group own">${rows}<button class="row" data-act="wiz-svc"><div class="row-title accent">${t('Добавить услугу')}</div></button></div>
      ${W.f.services.length ? `<p class="fine">${t('Нажмите на услугу, чтобы поменять название и длительность.')}</p>` : ''}`;
  }

  function wizTime() {
    const f = W.f;
    return `<div class="wdays">${WD().map((w, i) => `<button class="${f.days.includes(i) ? 'on' : ''}" data-act="wiz-day" data-wd="${i}" aria-pressed="${f.days.includes(i)}">${w}</button>`).join('')}</div>
      <div class="group">
        ${pick(t('Начало'), 'w-open', timeOptions(300, f.close - 60, f.open), 'data-change="wiz-open"')}
        ${pick(t('Конец'), 'w-close', timeOptions(f.open + 60, 1440, f.close), 'data-change="wiz-close"')}
      </div>
      <p class="fine">${t('Разные часы по дням и перерывы можно настроить потом, во вкладке «График».')}</p>
      <div class="sec-title">${t('Часовой пояс')}</div>
      <div class="group"><label class="row set-tz"><select data-change="wiz-tz" aria-label="${t('Часовой пояс')}">${W.form.tz_options.map((o) => `<option value="${esc(o.id)}" ${o.id === f.tz ? 'selected' : ''}>${esc(o.label)}</option>`).join('')}</select>
        <span class="chev">${icon('chevron', 'ic-sm')}</span></label></div>`;
  }

  function wizContacts() {
    const rows = (list) => `<div class="group">${list.map(([id, label, attrs]) => field(label, 'w-' + id, W.f[id], `data-w="${id}" ${attrs}`)).join('')}</div>`, all = CONTACT_FIELDS();
    return `${rows(all.slice(0, 2))}<p class="fine">${t('Адрес видят все, у кого есть ваша ссылка. Принимаете дома — напишите только улицу.')}</p>
      <div class="sec-title">${t('Контакты, если хотите')}</div>${rows(all.slice(2))}`;
  }

  function wizCat() {
    return `${catPicker()}<p class="fine">${t('Передумаете — поменяйте в настройках.')}</p>
      ${W.more ? `<p class="fine">${t('Подписка одна на все кабинеты, за новый платить не нужно.')}</p>`
    : `<p class="fine">${t('Первые {days} бесплатно, потом {price} за 30 дней. Сами деньги не спишутся.', { days: plural(W.form.trial_days, t('день|дня|дней')), price: esc(W.form.price) })}</p>${promoNote(W.form.later_price)}
      <p class="fine">${t('Создавая кабинет, вы принимаете {terms}.', { terms: termsLink(t('условия')) })}</p>`}`;
  }

  function viewWizardDone() {
    return `<section class="page wiz"><div class="done big"><div class="done-ic">${glyph('check')}</div>
        <h3>${t('Кабинет готов')}</h3><p>${t('Осталось отправить клиентам вашу ссылку.')}</p></div>
        ${linkCard(W.link, true)}
      </section>
      <div class="cta-bar show wiz-cta"><button class="btn soft" data-act="wiz-finish">${t('Открыть кабинет')}</button></div>`;
  }

  const wizFinish = () => reopen();

  function wizFail(text) { haptic.warn(); toast(text, 'error'); }

  async function wizNext() {
    const f = W.f;
    if (W.busy) return;
    if (W.step === 0) {
      if (f.master.trim().length < 2) { $('#w-master').focus(); return wizFail(t('Напишите имя')); }
      if (W.more && f.name.trim().length < 2) { $('#w-name').focus(); return wizFail(t('Напишите название, чтобы не путать кабинеты')); }
      if (!f.craft) return wizFail(t('Выберите, чем вы занимаетесь'));
      if (f.filled !== f.craft) {   // услуги, у которых уже есть цена, мастер вписал сам — их не трогаем
        const own = f.services.filter((s) => s.price != null);
        const more = W.form.crafts.find((c) => c.id === f.craft).services.filter((s) => !own.some((x) => x.title === s.title));
        f.services = [...own, ...more.map((s) => ({ ...s, price: null, description: '' }))];
        f.filled = f.craft;
      }
    }
    if (W.step === 1) {
      if (!f.services.length) return wizFail(t('Добавьте хотя бы одну услугу'));
      const i = f.services.findIndex((s) => s.price == null);
      if (i >= 0) { $(`[data-price="${i}"]`).focus(); return wizFail(t('Впишите цену или удалите услугу')); }
    }
    if (W.step === 2 && !f.days.length) return wizFail(t('Отметьте рабочие дни'));
    if (W.step === 3 && !f.address.trim() && !(await confirmDialog(t('Вы не написали адрес. Клиенты не узнают, куда приезжать. Продолжить без адреса?')))) { $('#w-address').focus(); return; }
    if (W.step < WIZ().length - 1) { haptic.tap(); W.step += 1; return wizShow(); }

    W.busy = true;
    $('.wiz-cta .btn').classList.add('loading');
    try {
      const { link } = await api('/signup', { method: 'POST', body: { ...f, cat: LOOK.salon, hours: [f.open, f.close] } });
      haptic.ok();
      Object.assign(W, { link, busy: false });
      S.boot.account = { link };   // чтобы «Поделиться» и «Копировать» работали уже здесь
      wizShow();
    } catch (e) {
      W.busy = false;
      $('.wiz-cta .btn').classList.remove('loading');
      handleError(e);
    }
  }

  function wizService(i) {
    const s = i == null ? null : W.f.services[i];
    openServiceSheet(s, {
      sign: wizSign(), repeats: W.form.repeat_options,
      save: (x) => {
        if (s) Object.assign(s, x); else W.f.services.push(x);
        haptic.ok();
        closeSheet();
        render();
      },
    });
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
    'pet': (el) => petCat(el),
    'fly': (el) => flyAgain(el),
    'peek': (el) => { haptic.tap(); replay(el, 'duck'); },
    'wink': (el) => { haptic.tap(); replay(el, 'wink'); },
    'toggle-how': (el) => toggleHow(el),
    'open-week': () => openWeek(),
    'week': (el) => showWeek(el.dataset.from),
    'week-day': (el) => { haptic.select(); WEEK.day = el.dataset.day; paintWeek(); },
    'set-cat': (el) => chooseCat(el.dataset.cat),
    'set-mode': (el) => chooseLook({ mode: el.dataset.id }),
    'set-ui': (el) => chooseLook({ ui: el.dataset.id === phoneUi() ? '' : el.dataset.id }),   // свой вид телефона — «как обычно»
    'set-color': (el) => chooseLook({ color: el.dataset.color }),
    'own-color': () => { haptic.tap(); paletteOpen = !$('#pal'); $('.colors').outerHTML = colorPicker(); },
    // аккаунт мастера
    'place': (el) => openPlace(/^\d+$/.test(el.dataset.to) ? Number(el.dataset.to) : el.dataset.to),
    'cabinet': (el) => openCabinet(el.dataset.kind),
    'all-requests': () => { S.allRequests = true; haptic.tap(); render(); },
    'profile-edit': () => openProfile(),
    'story': () => openStory(),
    'svc-edit': (el) => editAccountService(Number(el.dataset.id)),
    'subscribe': (el) => subscribe(el),
    'share-link': () => shareLink(),
    'copy-link': async (el) => { await copyText(S.boot.account.link); haptic.ok(); showCopied(el); toast(t('Ссылка скопирована. Вставьте её в сообщение клиенту.')); },
    'cabinets': () => openCabinets(),
    'cabinet-close': (el) => closeCabinet(el),
    'key': (el) => openKey(el),
    'new-key': (el) => newKey(el),
    'copy-key': async (el) => { await copyText(el.dataset.text); haptic.ok(); toast(t('Ключ скопирован. Вставьте его в заметки.')); },
    'enter': () => openEnter(),
    'enter-go': (el) => enterByKey(el),
    'wiz-open': () => openWizard(),
    'wiz-back': () => wizBack(),
    'wiz-next': () => wizNext(),
    'wiz-finish': () => wizFinish(),
    'wiz-craft': (el) => {
      W.f.craft = el.dataset.id;
      haptic.select();
      $$('button', $('#w-crafts')).forEach((x) => { x.classList.toggle('on', x === el); x.setAttribute('aria-pressed', x === el); });
      // барберу предлагаем чёрного кота, экран сразу чёрный; выбрать другую кошку можно на последнем шаге
      if (!W.f.cat) setLook({ salon: W.form.crafts.find((c) => c.id === W.f.craft).look || 'white' });
    },
    'wiz-svc': (el) => wizService(el.dataset.i == null ? null : Number(el.dataset.i)),
    'wiz-svc-del': (el) => { W.f.services.splice(Number(el.dataset.i), 1); haptic.select(); render(); },
    'wiz-day': (el) => {
      const wd = Number(el.dataset.wd), on = !W.f.days.includes(wd);
      W.f.days = on ? [...W.f.days, wd].sort() : W.f.days.filter((d) => d !== wd);
      el.classList.toggle('on', on);
      el.setAttribute('aria-pressed', on);
      haptic.select();
    },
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
    'cl-wait': (el) => clWait(el),
    'cl-unwait': (el) => clUnwait(el),
    'cl-time': (el) => openClientConfirm(Number(el.dataset.start)),
    'cl-other-phone': () => otherPhone(),
    'cl-send': (el) => clSend(el),
    'cl-write': async () => { await askToWrite(); const box = $('#write-note'); if (box) box.outerHTML = writeNote(); },
    'cl-cancel': (el) => clCancel(Number(el.dataset.id), el),
    'cl-route': () => openRoute(),
    'cl-repeat': (el) => {
      const b = S.my.history.find((x) => x.id === Number(el.dataset.id));
      if (b) clStartWith(b.services);
    },
    'cl-quick': (el) => clStartWith([el.dataset.id]),
    // мастер
    'pick-day': (el) => {
      S.day = el.dataset.day;
      haptic.select();
      $$('.dchip', $('#strip')).forEach((c) => ['sel', 'on'].forEach((x) => c.classList.toggle(x, c.dataset.day === S.day)));
      $('#dayhead').innerHTML = dayHead();
      $('#day').innerHTML = viewDay();
    },
    'open-booking': (el) => openBooking(Number(el.dataset.id)),
    'open-cancelled': (el) => openCancelled(Number(el.dataset.id)),
    'confirm': (el) => bookingAction(Number(el.dataset.id), 'confirm', el),
    'decline': (el) => bookingAction(Number(el.dataset.id), 'decline', el),
    'cancel': (el) => bookingAction(Number(el.dataset.id), 'cancel', el),
    'confirm-free': (el) => bookingAction(Number(el.dataset.id), 'confirm-free', el),
    'no-show': (el) => bookingAction(Number(el.dataset.id), 'no-show', el),
    'came': (el) => bookingAction(Number(el.dataset.id), 'came', el),
    'prepay': (el) => openPrepay(el.dataset.who),
    'prepay-save': (el) => savePrepay(el),
    'copy-pay': async (el) => { await copyText(el.dataset.text); haptic.ok(); toast(t('Скопировано')); },
    'cl-paid': (el) => clPaid(Number(el.dataset.id), el),
    'fill': (el) => openFill(el.dataset.day),
    'fill-send': (el) => sendFill(el),
    'import': () => openImport(),
    'import-check': (el) => importCheck(el),
    'import-edit': () => { haptic.tap(); importEdit(); },
    'import-save': (el) => importCheck(el, true),
    'close-sheet': () => closeSheet(),
    'people': (el) => { haptic.select(); S.people = el.dataset.to; render(); if (S.people === 'chats') refreshTab('clients'); },
    'open-chat': (el) => openChat(Number(el.dataset.id || 0), el.dataset.name),
    'write-client': (el) => writeToClient(el),
    'support': () => openSupport(),
    'terms': () => openTerms(),
    'terms-lang': termsLang,
    'chat-send': () => chatSend(),
    'chat-retry': (el) => chatRetry(Number(el.dataset.n)),
    'chat-link': (el) => openLink(el.dataset.url),
    'chat-menu': () => openChatMenu(),
    'chat-block': () => chatBlock(),
    'chat-delete': () => chatDelete(),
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
    'edit-day': (el) => openDaySheet(el.dataset.day),
    'day-open': async (el) => {
      el.classList.add('loading');
      try { if (!S.schedule) await loadSchedule(); await switchDay(el.dataset.day, true); } catch (e) { el.classList.remove('loading'); handleError(e); }
    },
    'week-edit': () => openWeekSheet(),
    'wk-day': (el) => { if (!twice(el)) changeWeek((w) => { const wd = Number(el.dataset.wd); ownWd.delete(wd); w.days[wd] = w.days[wd] ? null : copyShift(w.usual); }); },
    'wd-usual': (el) => changeWeek((w) => { ownWd.delete(Number(el.dataset.wd)); w.days[el.dataset.wd] = copyShift(w.usual); }),
    'brk-add': (el) => { if (!twice(el)) changeShift(el.dataset.who, (p) => { p.breaks.push(freeBreak(p)); }); },
    'brk-del': (el) => changeShift(el.dataset.who, (p) => { p.breaks.splice(Number(el.dataset.i), 1); }),
    'cal-day': (el) => openDaySheet(el.dataset.day),
    'day-set': (el) => { const { day, on } = el.dataset; if (!!on !== !!dateOf(day).hours) switchDay(day, !!on); },
    'day-once': (el) => repeatDay(el.dataset.day, !el.dataset.on),
    'cal-more': () => {
      haptic.select();
      S.monthOpen = !S.monthOpen;
      drawSchedule();
    },
    'sched-reset': async () => {
      if (!(await confirmDialog(t('Вернуть исходный график? Ваши изменения в демо-копии пропадут.')))) return;
      try { setSchedule(await api('/schedule/reset', { method: 'POST' })); } catch (e) { return handleError(e); }
      S.daysStale = true;
      drawSchedule();
      toast(t('Исходный график восстановлен'));
    },
  };

  const CHANGES = {
    'paws': () => savePaws(),
    'prepay': (el) => switchPrepay(el.checked, el),
    'auto': (el) => switchAuto(el.checked, el),
    'chat-bell': async (el) => { if (!await chatPut(chat, { muted: !el.checked })) el.checked = !el.checked; },
    'shift': (el) => shiftPick(el),
    'wiz-currency': (el) => { W.f.currency = el.value; render(); },
    'wiz-open': (el) => { W.f.open = Number(el.value); render(); },
    'wiz-close': (el) => { W.f.close = Number(el.value); render(); },
    'wiz-tz': (el) => { W.f.tz = el.value; },
    'set-tz': (el) => { if (el.value) saveSettings({ tz: el.value }); },
    'wd-own': (el) => { if (!el.value) return; ownWd.add(Number(el.value)); el.value = ''; haptic.select(); drawSchedule(); },
  };

  // телефон иногда присылает одно касание дважды: день включился бы и тут же выключился
  let lastTap = {};
  function twice(el) {
    const now = Date.now(), again = lastTap.el === el && now - lastTap.at < 300;
    lastTap = { el, at: now };
    return again;
  }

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
    if (W && e.target.dataset.w) W.f[e.target.dataset.w] = e.target.value;
    if (W && e.target.dataset.price != null) W.f.services[Number(e.target.dataset.price)].price = parsePrice(e.target.value);
    if (e.target.id === 'q') {
      S.query = e.target.value;
      const list = $('#client-list');
      if (list) list.innerHTML = clientRows();
    }
  });

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && e.target.id === 'key-in') $('[data-act="enter-go"]').click();
  });

  // ── запуск ────────────────────────────────────────────────────────────

  async function start() {
    applyTheme();
    setLang(LANG);
    enableTabDrag();
    enablePalette();
    enableRipple();
    watchKeyboard();
    if (!tg || !tg.initData) return fatal(t('Откройте приложение из Telegram'));
    tg.ready();
    tg.expand();
    if (has('7.7')) tg.disableVerticalSwipes();
    tg.onEvent('themeChanged', applyTheme);
    if (has('6.1')) tg.BackButton.onClick(onBack);

    // ссылка мастера вида t.me/бот?startapp=код открывает приложение сразу у него
    const code = tg.initDataUnsafe && tg.initDataUnsafe.start_param;
    const terms = code === 'terms';   // t.me/бот?startapp=terms — сразу условия
    if (code && !terms) await api('/place', { method: 'PUT', body: { to: code } }).catch((e) => handleError(e));
    const query = new URLSearchParams(location.search);
    // «Записаться снова» в чате: тот же мастер и те же услуги, что в прошлой записи
    const again = query.get('again') && await api(`/client/bookings/${Number(query.get('again'))}/again`, { method: 'POST' }).catch(() => null);
    // «Ответить» под уведомлением: открываем того мастера или тот кабинет, о котором речь
    const talk = Number(query.get('chat')) || 0;
    const found = talk && await api(`/chat-open/${talk}`, { method: 'POST', body: { side: query.get('role') } }).catch(() => null);
    try {
      await loadBoot();
    } catch (e) {
      return handleError(e);
    }
    // режим: из ссылки (?role=…), иначе роль, выбранная раньше в боте или здесь
    const want = query.get('role');
    let mode = want === 'client' || (want === 'master' && S.boot.can_master) ? want : S.boot.role;
    if (!S.boot.can_master) mode = 'client';
    if (S.boot.lobby) mode = null;
    if (mode) await setMode(mode, { sync: mode !== S.boot.role });
    else { renderTabbar(); render({ keepScroll: false }); }
    if (again && S.mode === 'client') clStartWith(again.services);
    if (query.get('new') && canSignUp()) await openWizard();   // кнопка «Создать свой кабинет» в чате
    else if (query.get('new') && S.boot.mine && S.boot.mine.id !== S.boot.place) await openPlace('mine');
    if (query.get('sub') && S.boot.mine) {   // кнопка «Продлить» под итогом в чате
      if (S.boot.mine.id !== S.boot.place || S.mode !== 'master') await openPlace('mine');
      openCabinet('subscription');
    }
    if (found && S.mode) openChat(S.mode === 'master' ? talk : 0);
    if (query.get('support')) openSupport();   // кнопка «Открыть переписку» под ответом поддержки
    if (query.get('enter') && canSignUp()) openEnter();   // кнопка «Войти по ключу» в чате
    if (terms) openTerms();

    // свежие данные, когда человек возвращается в приложение, и раз в минуту
    const refreshNow = async () => {
      if (stack.length || W) return;
      jumpAgain();
      const place = S.boot.place;
      await loadBoot().catch(() => {});
      if (S.boot.place !== place) reopen(); else refreshTab(S.tab);
    };
    document.addEventListener('visibilitychange', () => { if (!document.hidden) refreshNow(); });
    if (has('8.0')) tg.onEvent('activated', refreshNow);
    window.addEventListener('scroll', paintHeader, { passive: true });
    setInterval(tickCat, 5000);
    setInterval(checkNews, 15000);
    setInterval(checkUnread, 15000);
    setInterval(() => { if (!document.hidden && !stack.length && !$('#q:focus')) refreshTab(S.tab); }, 60000);
  }

  start();
})();
