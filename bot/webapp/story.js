/* Картинка «Свободные окошки» для сторис, 1080×1920: комната, окно, на подоконнике кошка, ниже — свободное время.
   Рисунок — свой SVG, буквы кладём поверх на canvas: так видно их ширину, и длинное имя не вылезет за край.
   Сверху и снизу запас: там Instagram и Telegram показывают свои кнопки. */
(() => {
  'use strict';
  const W = 1080, H = 1920;
  const SYSTEM = 'ui-rounded, "SF Pro Rounded", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Noto Sans", Arial, sans-serif';

  // Всё, что мастер настраивает сам: комната, вид из окна, кошка, три цвета, шрифт и две строки текста.
  const ROOMS = ['clean', 'cozy', 'loft'], CATS = ['white', 'black'];
  // шрифты лежат в fonts/ и загружаются, только когда понадобятся. title и body — жирность и размер относительно обычного
  const FONTS = {
    plain: { title: [800, 1], body: [700, 1] },
    strict: { file: true, title: [800, 0.9], body: [700, 0.95] },
    wide: { file: true, title: [700, 0.82], pair: 'strict' },
    narrow: { file: true, title: [600, 1.16], body: [500, 1.08] },
    slim: { file: true, title: [700, 1.24], pair: 'strict' },
    book: { file: true, title: [700, 1.14], body: [700, 1.06] },
    hand: { file: true, title: [700, 1.42], body: [700, 1.3] },
    script: { file: true, title: [400, 1.44], pair: 'strict' },
  };
  const WEIGHTS = { strict: '600 800', narrow: '500 600' };
  // вид из окна: природа, а в лофте — город
  const VIEWS = {
    morning: { sky: ['#f9c4cd', '#fde0d2', '#fff1d4'], sun: '#fff3c0', cloud: '#fff9f2', hills: ['#b9d6b8', '#9cc79b', '#7fb685'], tree: '#6aa577', town: ['#dcb0ad', '#b0868f', '#6d4f60'], lamp: '#fff0c8' },
    day: { sky: ['#6fc0f5', '#a5dbfa', '#e2f6ff'], sun: '#fff2a8', cloud: '#ffffff', hills: ['#a9dfae', '#85cf8d', '#62ba74'], tree: '#4aa365', town: ['#a7c8e2', '#7b9fbf', '#4a6a88'], lamp: '#f2f9ff' },
    evening: { sky: ['#8a63b8', '#f08fa8', '#ffd09a'], sun: '#ffe9b0', cloud: '#ffc9c4', hills: ['#a8709f', '#865a94', '#664886'], tree: '#54397a', town: ['#b77aa0', '#86598f', '#4a3166'], lamp: '#ffdc94' },
    night: { sky: ['#0f1a45', '#27407c', '#56739f'], sun: '#fff0c2', cloud: '#5d76ad', hills: ['#33538a', '#264374', '#1a325f'], tree: '#132650', town: ['#3f5f98', '#294678', '#13244a'], lamp: '#ffe2a0' },
    gray: { sky: ['#2b2b2f', '#6a6a70', '#b9b9be'], sun: '#ffffff', cloud: '#8f8f95', hills: ['#8d8d94', '#6a6a71', '#48484e'], tree: '#2e2e33', town: ['#7d7d83', '#4a4a4f', '#202023'], lamp: '#f4f4f6' },
  };

  // ── цвета ─────────────────────────────────────────────────────────────
  const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const hexOf = (c) => `#${c.map((x) => Math.round(Math.max(0, Math.min(255, x))).toString(16).padStart(2, '0')).join('')}`;
  const mix = (a, b, k) => { const x = rgb(a), y = rgb(b); return hexOf(x.map((v, i) => v + (y[i] - v) * k)); };
  const alpha = (hex, k) => `rgba(${rgb(hex).join(', ')}, ${k})`;
  const light = (hex) => { const [r, g, b] = rgb(hex).map((v) => { const x = v / 255; return x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; }); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  // тот же оттенок, но тёмный: для букв и окошек на светлой стене
  const deep = (hex, k) => { const c = rgb(hex), top = Math.max(...c), low = Math.min(...c), grey = top ? (top - low) / top : 0; const pure = c.map((v) => v / (top || 1)); const more = grey ? Math.min(3, 0.62 / grey) : 1; return hexOf(pure.map((v) => 255 * k * Math.max(0, 1 - (1 - v) * more))); };
  const onColor = (hex) => (light(hex) > 0.36 ? mix(hex, '#000000', 0.84) : '#ffffff');

  // мастер выбирает фон, а остальное подбирается само, пока он не выбрал и это
  function tones(style) {
    const wall = style.wall, dark = light(wall) < 0.3;
    const ink = style.ink || (dark ? '#ffffff' : deep(wall, 0.2)), own = rgb(wall), plain = Math.max(...own) - Math.min(...own) < 9;   // белый и серый фон: окошки чёрные
    const chip = style.chip || (dark ? mix(wall, '#ffffff', 0.9) : plain ? '#1c1c1f' : deep(wall, 0.42));
    const loft = style.room === 'loft', frame = loft ? '#0c0c0e' : dark ? mix(wall, '#ffffff', 0.9) : '#ffffff';
    return { ...VIEWS[style.view], dark, ink, chip, frame, chipInk: onColor(chip), soft: alpha(ink, 0.64), line: alpha(ink, 0.13),
      wall: [mix(wall, '#ffffff', dark ? 0.09 : 0.3), mix(wall, '#000000', dark ? 0.16 : 0.03)],
      card: dark ? 'rgba(255, 255, 255, 0.09)' : 'rgba(255, 255, 255, 0.6)', side: mix(wall, '#000000', dark ? 0.45 : 0.17), trim: loft ? (dark ? mix(wall, '#ffffff', 0.17) : '#0c0c0e') : frame,
      seam: mix(wall, '#000000', dark ? 0.55 : 0.2), cloth: dark ? [mix(wall, '#ffffff', 0.2), mix(wall, '#ffffff', 0.11), mix(wall, '#ffffff', 0.34)] : [mix(wall, deep(wall, 0.62), 0.42), mix(wall, deep(wall, 0.56), 0.6), mix(wall, deep(wall, 0.7), 0.16)],
      floor: [mix(wall, '#000000', dark ? 0.24 : 0.12), mix(wall, '#000000', dark ? 0.42 : 0.22)], yarn: [chip, mix(chip, wall, 0.45)], pot: loft && !dark ? ['#1a1a1c', '#3a3a3f'] : ['#ffffff', mix(wall, '#ffffff', 0.62)],
      leaf: style.view === 'gray' ? ['#6b6b71', '#56565c'] : ['#7fae8b', '#5f9170'] };
  }

  let ids = 0, defs = '';
  const grad = (c, turn = '') => { const id = `s${ids += 1}`; defs += `<linearGradient id="${id}" x1="0" y1="0" ${turn || 'x2="0" y2="1"'}>${c.map((x, i) => `<stop offset="${i / (c.length - 1)}" stop-color="${x}"/>`).join('')}</linearGradient>`; return `url(#${id})`; };
  const fill = (d, c, more = '') => `<path d="${d}" fill="${c}"${more}/>`;
  const line = (d, c, w, more = '') => `<path d="${d}" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"${more}/>`;
  const dot = (x, y, r, c, more = '') => `<circle cx="${x}" cy="${y}" r="${r}" fill="${c}"${more}/>`;
  const cloud = (x, y, k, c, o) => `<g transform="translate(${x} ${y}) scale(${k})" fill="${c}" opacity="${o}"><circle cx="0" cy="0" r="30"/><circle cx="38" cy="-18" r="40"/><circle cx="84" cy="-4" r="32"/><rect x="-30" y="-4" width="146" height="34" rx="17"/></g>`;

  // окно: сверху арка, снизу подоконник на высоте SILL
  const L = 118, R = 962, TOP = 414, ARC = 590, SILL = 812;
  const HOLE = `M${L} ${SILL}V${ARC}C${L} ${TOP + 46} ${L + 170} ${TOP} 540 ${TOP}S${R} ${TOP + 46} ${R} ${ARC}V${SILL}Z`;

  function nature(c, time) {
    const night = time === 'night' || time === 'gray', [sx, sy, sr] = { morning: [372, 640, 46], day: [390, 492, 42], evening: [388, 664, 56], night: [392, 494, 42], gray: [392, 494, 42] }[time];
    const stars = night ? [[190, 560], [236, 640], [410, 470], [470, 560], [610, 470], [690, 520], [520, 660], [380, 620], [800, 500], [170, 690]].map(([x, y], i) => dot(x, y, 2.4 + (i % 3) * 1.3, '#ffffff', ` opacity="${0.55 + (i % 3) * 0.2}"`)).join('') : '';
    const fir = (x, y, k) => `<g transform="translate(${x} ${y}) scale(${k})">${fill('M0 -96L26 -44H12L36 -4H-36L-12 -44H-26Z', c.tree)}<rect x="-5" y="-6" width="10" height="16" fill="${c.tree}"/></g>`;
    return `<rect x="${L}" y="${TOP}" width="${R - L}" height="${SILL - TOP}" fill="${grad(c.sky)}"/>${stars}
      ${dot(sx, sy, sr * 2.5, c.sun, ' opacity="0.16"')}${dot(sx, sy, sr * 1.65, c.sun, ' opacity="0.25"')}${night ? fill('M10 -41A42 42 0 1 0 41 14A36 36 0 1 1 10 -41Z', c.sun, ` transform="translate(${sx} ${sy})"`) : dot(sx, sy, sr, c.sun)}
      ${cloud(420, 572, 0.72, c.cloud, night ? 0.5 : 0.92)}${cloud(196, 606, 0.6, c.cloud, night ? 0.4 : 0.75)}${cloud(608, 480, 0.7, c.cloud, night ? 0.4 : 0.85)}
      ${fill(`M100 730C210 660 330 676 450 712C590 752 720 660 980 690V${SILL}H100Z`, c.hills[0])}${fir(228, 742, 0.62)}${fir(262, 750, 0.86)}${fir(196, 752, 0.5)}
      ${fill(`M100 762C260 716 380 744 520 758C700 776 800 716 980 744V${SILL}H100Z`, c.hills[1])}${fill(`M100 790C300 758 460 784 620 786C780 788 860 764 980 778V${SILL}H100Z`, c.hills[2])}`;
  }

  // город за окном: три ряда домов, в тёмных окнах горит свет
  function city(c) {
    const rows = [[[118, 92, 690], [206, 74, 640], [276, 104, 706], [376, 70, 610], [440, 96, 668], [532, 60, 566], [588, 104, 648], [688, 84, 596], [768, 108, 660], [872, 92, 624]],
      [[118, 70, 742], [184, 104, 706], [284, 82, 752], [362, 98, 690], [456, 78, 730], [530, 112, 672], [638, 86, 736], [720, 102, 700], [818, 78, 744], [892, 80, 690]],
      [[118, 128, 778], [242, 96, 752], [334, 124, 784], [454, 90, 760], [540, 130, 778], [666, 100, 748], [762, 118, 780], [876, 92, 756]]];
    let k = 7; const roll = () => { k = (k * 16807) % 2147483647; return k / 2147483647; };
    return rows.map((row, i) => fill(row.map(([x, w, y]) => `M${x} ${y}H${x + w}V${SILL}H${x}Z`).join('') + (i ? '' : 'M404 610V566H408V610ZM548 566V540H576V566ZM560 540L562 492L564 540Z'), c.town[i])
      + fill(row.map(([x, w, y]) => { let d = ''; for (let b = y + 14; b < SILL - 8; b += 18) for (let a = x + 11; a < x + w - 12; a += 15) if (roll() < [0.16, 0.26, 0.4][i]) d += `M${a} ${b}h7v9h-7Z`; return d; }).join(''), c.lamp, ` opacity="${[0.35, 0.6, 0.9][i]}"`)).join('');
  }
  const loft = (c) => `<rect x="${L}" y="${TOP}" width="${R - L}" height="${SILL - TOP}" fill="${grad(c.sky)}"/>${dot(392, 536, 118, c.sun, ' opacity="0.12"')}${dot(392, 536, 84, c.sun, ' opacity="0.2"')}${dot(392, 536, 54, c.sun)}
      ${cloud(196, 596, 0.6, c.cloud, 0.55)}${cloud(620, 486, 0.75, c.cloud, 0.6)}${cloud(420, 568, 0.5, c.cloud, 0.7)}${city(c)}`;
  // кирпичи: только швы, и только там, где нет букв
  const bricks = (c) => { let d = ''; for (let y = 360, i = 0; y < 840; y += 40, i += 1) { d += `M0 ${y}H${W}`; for (let x = i % 2 ? 0 : 54; x <= W; x += 108) d += `M${x} ${y}v40`; } return line(`${d}M0 840H${W}`, c.seam, 3.4, ' opacity="0.5"'); };

  // штора: собрана подхватом у рамы, складки — полосами светлее и темнее
  function curtain(c, flip) {
    const [main, dark, pale] = c.cloth;
    return `<g${flip ? ' transform="translate(1080 0) scale(-1 1)"' : ''}>${fill('M58 398H318C312 520 246 628 132 690C124 742 136 792 162 836H58Z', grad([main, dark]))}
      ${fill('M104 398H156C156 520 128 616 96 682C92 738 98 792 110 836H84C76 786 74 736 80 684C102 612 108 508 104 398Z', pale, ' opacity="0.55"')}${fill('M212 398H256C246 512 196 606 118 676C160 610 206 516 212 398Z', pale, ' opacity="0.5"')}
      ${line('M182 398C180 520 150 612 108 680M288 398C280 516 226 612 130 682', dark, 5, ' opacity="0.5"')}${fill('M64 668Q104 706 146 674L150 700Q106 734 62 694Z', c.frame)}</g>`;
  }

  // клубок на полу
  const yarn = (c) => `${line('M206 1846C300 1880 420 1880 520 1850S720 1806 850 1838', c.yarn[1], 6)}${dot(160, 1808, 58, c.yarn[0])}${line('M110 1790C150 1766 190 1770 214 1792M104 1816C148 1790 194 1796 218 1822M124 1848C156 1822 190 1826 206 1842M136 1758C116 1800 122 1842 146 1862M186 1758C206 1796 204 1838 184 1860', c.yarn[1], 5)}`;

  function art(style) {
    ids = 0; defs = '';
    const c = tones(style), { room } = style, loftRoom = room === 'loft', cozy = room === 'cozy';
    const cat = window.ZCat.of(style.cat === 'black').replace('class="c-lids"', 'class="c-lids" opacity="0"').replace('<svg ', '<svg x="548" y="470" width="444" height="365" ');
    const rings = [90, 160, 230, 300].flatMap((x) => [x, W - x]).map((x) => `<circle cx="${x}" cy="394" r="11" fill="none" stroke="${c.frame}" stroke-width="5"/>`).join('');
    const bars = { clean: [`M540 ${TOP}V${SILL}M${L} 632H${R}`, 9], cozy: [`M540 ${TOP}V${SILL}M${L} 632H${R}`, 15], loft: [`M329 ${TOP}V${SILL}M540 ${TOP}V${SILL}M751 ${TOP}V${SILL}M${L} 548H${R}M${L} 680H${R}`, 11] }[room];
    const body = `<rect width="${W}" height="${H}" fill="${grad(c.wall)}"/>${loftRoom ? bricks(c) : ''}
      ${fill(HOLE, c.side, ` opacity="${cozy ? 0.55 : 0.35}" transform="translate(0 ${cozy ? 10 : 12})"`)}<g clip-path="url(#hole)">${loftRoom ? loft(c) : nature(c, style.view)}${line(bars[0], c.frame, bars[1])}</g>${loftRoom ? line(HOLE, c.trim, 34) : ''}${line(HOLE, c.frame, room === 'clean' ? 18 : 26)}
      ${cozy ? `${curtain(c)}${curtain(c, true)}${line('M46 384H1034', c.frame, 13)}${dot(40, 384, 15, c.frame)}${dot(1040, 384, 15, c.frame)}${rings}` : ''}
      ${room === 'clean' ? `<rect x="92" y="${SILL + 14}" width="896" height="22" rx="8" fill="${c.side}" opacity="0.4"/><rect x="80" y="${SILL - 6}" width="920" height="28" rx="6" fill="${c.frame}"/>`
    : `<rect x="62" y="${SILL + 16}" width="956" height="34" rx="10" fill="${c.side}" opacity="0.6"/><rect x="50" y="${SILL - 6}" width="980" height="38" rx="${loftRoom ? 6 : 17}" fill="${c.trim}"/>`}
      <g transform="translate(300 ${SILL - 4})">${line('M0 -70C-6 -110 -34 -132 -66 -138M0 -70C4 -120 26 -146 58 -156M0 -66C0 -110 -4 -150 -10 -180', c.leaf[1], 6)}${[[-66, -138, -28], [58, -156, 24], [-10, -182, -4], [-40, -108, -50], [36, -112, 48]].map(([x, y, a]) => fill('M0 0C-17 -13 -19 -39 0 -56C19 -39 17 -13 0 0Z', c.leaf[0], ` transform="translate(${x} ${y + 18}) rotate(${a})"`)).join('')}
        ${fill('M-46 -74H46L36 0H-36Z', grad(c.pot))}<rect x="-52" y="-86" width="104" height="22" rx="8" fill="${c.pot[0]}"/></g>
      <ellipse cx="766" cy="${SILL + 2}" rx="178" ry="10" fill="${loftRoom ? '#000000' : c.side}" opacity="0.5"/>${cat}
      ${room === 'clean' ? '' : `<rect y="1748" width="${W}" height="172" fill="${grad(c.floor)}"/><rect y="1724" width="${W}" height="30" fill="${c.trim}"/><rect y="1752" width="${W}" height="7" fill="${c.side}" opacity="0.6"/>`}${cozy ? yarn(c) : ''}`;
    return `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}"><defs><clipPath id="hole"><path d="${HOLE}"/></clipPath>${defs}</defs>${body}</svg>`;
  }

  const load = (svg) => new Promise((ok, fail) => { const img = new Image(); img.onload = () => ok(img); img.onerror = fail; img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg); });

  // шрифт из fonts/: не загрузился — рисуем обычным
  const V = ((document.currentScript || {}).src || '').split('?')[1] || '', loaded = {};
  function loadFont(id) {
    if (!FONTS[id] || !FONTS[id].file) return Promise.resolve(false);
    if (!loaded[id]) {
      const face = new FontFace(`zb-${id}`, `url(/static/fonts/${id}.woff2?${V}) format("woff2")`, { weight: WEIGHTS[id] || String(FONTS[id].title[0]) });
      loaded[id] = face.load().then((f) => { document.fonts.add(f); return true; }, () => { delete loaded[id]; return false; });
    }
    return loaded[id];
  }

  function paperPlane(g, x, y, size, color) {
    const k = size / 48, trace = (points) => points.forEach(([a, b], i) => g[i ? 'lineTo' : 'moveTo'](x + a * k, y + b * k));
    const body = [[3, 22], [45, 4], [37, 43], [24, 34], [17, 41], [14.5, 28]], fold = [[15.5, 27.5], [38, 11.5], [20.5, 31.5], [18.5, 36.5]];
    g.save();
    g.fillStyle = g.strokeStyle = color; g.lineWidth = 3 * k; g.lineJoin = 'round';
    g.beginPath(); trace(body); g.closePath(); g.stroke();
    trace(fold); g.closePath(); g.fill('evenodd');   // сгиб — просвет в листе
    g.restore();
  }

  // style: { room, view, cat, wall, chip, ink, font }; пустые chip и ink подбираются под фон
  // data: { name, title, dates, rows: [{ wd, num, slots: ['10:00', '12:00–15:00'] }], busy, link, sign: '@ник бота' }
  async function draw(canvas, style, data) {
    const heads = FONTS[style.font] ? style.font : 'plain', texts = FONTS[heads].pair || heads;
    const [img] = await Promise.all([load(art(style)), loadFont(heads), loadFont(texts)]), c = tones(style), g = canvas.getContext('2d');
    if (canvas.width !== W || canvas.height !== H) { canvas.width = W; canvas.height = H; }
    g.drawImage(img, 0, 0, W, H);
    g.textBaseline = 'alphabetic';
    // cap — высота заглавных: по ней строка встаёт ровно по середине в любом шрифте
    let cap = 0;
    const [headWeight, headSize] = FONTS[heads].title, [textWeight, textSize] = FONTS[texts].body;
    const font = (size, weight = 700) => {
      const head = weight === 'title', own = head ? heads : texts, px = size * (head ? headSize : textSize);
      g.font = `${head ? headWeight : FONTS[own].file ? textWeight : weight} ${px.toFixed(1)}px ${FONTS[own].file ? `"zb-${own}", ` : ''}${SYSTEM}`;
      cap = g.measureText('Н').actualBoundingBoxAscent;
    };
    // уменьшаем буквы, пока строка не поместится; совсем длинную обрываем
    const fit = (text, size, weight, width, least = 0.6) => {
      let s = size; font(s, weight);
      while (g.measureText(text).width > width && s > size * least) font(s -= 2, weight);
      let out = text;
      while (g.measureText(out).width > width && out.length > 3) out = out.slice(0, -2).trimEnd() + '…';
      return out;
    };
    const put = (text, x, y, color, align = 'left') => { g.fillStyle = color; g.textAlign = align; g.fillText(text, x, y + cap / 2); };
    const box = (x, y, w, h, r, color) => { g.fillStyle = color; g.beginPath(); g.moveTo(x + r, y); g.arcTo(x + w, y, x + w, y + h, r); g.arcTo(x + w, y + h, x, y + h, r); g.arcTo(x, y + h, x, y, r); g.arcTo(x, y, x + w, y, r); g.fill(); };

    // длинные хвосты букв не должны задевать строку под заголовком
    const title = fit(data.title, 104, 'title', 940, 0.5), over = cap / 2 + g.measureText(title).actualBoundingBoxDescent - 58;
    put(title, W / 2, 236 - Math.max(0, over), c.ink, 'center');
    const under = [data.name, data.dates].filter(Boolean).join(' · ');
    put(fit(under, 42, 600, 920), W / 2, 324, c.soft, 'center');

    // список: чем меньше дней, тем просторнее строки
    const from = 886, room = 596, n = data.rows.length, step = Math.min(n < 5 ? 128 : 104, room / n), top = from + (room - step * n) / 2, X = 70, wide = W - X * 2;
    box(X, top - 10, wide, step * n + 20, style.room === 'cozy' ? 46 : 34, c.card);
    // число — за самым длинным днём недели: в английском «Wed» шире, чем «Ср»
    font(42, 800);
    const widest = (key) => Math.max(...data.rows.map((r) => g.measureText(r[key]).width)), numAt = Math.max(170, 44 + widest('wd') + 16 + widest('num')), slotsAt = numAt + 38;
    data.rows.forEach((row, i) => {
      const y = top + step * i + step / 2, free = row.slots.length > 0;
      if (i) { g.fillStyle = c.line; g.fillRect(X + 40, top + step * i - 1, wide - 80, 2); }
      font(42, 800); put(row.wd, X + 44, y + 1, free ? c.ink : c.soft); put(row.num, X + numAt, y + 1, free ? c.ink : c.soft, 'right');
      let x = X + slotsAt; const end = X + wide - 32, h = Math.min(66, step - 20);
      if (!free) { font(36, 500); put(data.busy, x + 4, y + 1, c.soft); return; }
      font(36, 700);
      const widths = row.slots.map((s) => g.measureText(s).width + 44), all = widths.reduce((a, b) => a + b + 12, -12);
      for (let k = 0; k < row.slots.length; k += 1) {
        const left = row.slots.length - k, tail = x + widths[k] + (left > 1 ? 86 : 0);
        if (x + widths[k] > end || (all > end - X - slotsAt && left > 1 && tail > end)) { put(`+${left}`, x + 6, y + 1, c.ink); break; }
        box(x, y - h / 2, widths[k], h, Math.min(24, h / 2), c.chip); put(row.slots[k], x + widths[k] / 2, y + 1, c.chipInk, 'center');
        x += widths[k] + 12;
      }
    });

    // куда записаться: место под стикер со ссылкой в Instagram остаётся ниже
    const link = fit(data.link, 40, 700, 760), w = Math.max(g.measureText(link).width, 0) + 96;
    box((W - w) / 2, 1522, w, 84, 42, c.chip); put(link, W / 2, 1564, c.chipInk, 'center');
    // бумажный самолётик и ник бота: так его найдут, даже если ссылку не нажать
    font(44, 700);
    const plane = 54, long = plane + 16 + g.measureText(data.sign).width, left = (W - long) / 2;
    paperPlane(g, left, 1666 - plane / 2, plane, c.ink);
    put(data.sign, left + plane + 16, 1666, c.ink);
    return canvas;
  }

  window.ZStory = { draw, tones, loadFont, ROOMS, CATS, FONTS: Object.keys(FONTS), VIEWS: Object.keys(VIEWS) };
})();
