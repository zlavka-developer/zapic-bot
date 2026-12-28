/* Картинка «Свободные окошки» для сторис, 1080×1920: комната, окно, на подоконнике кошка, ниже — свободное время.
   Рисунок — свой SVG, буквы кладём поверх на canvas: так видно их ширину, и длинное имя не вылезет за край.
   Сверху и снизу запас: там Instagram и Telegram показывают свои кнопки. */
(() => {
  'use strict';
  const W = 1080, H = 1920;
  const FONT = 'ui-rounded, "SF Pro Rounded", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Noto Sans", Arial, sans-serif';

  // стена, рама, шторы, вид из окна, пол и цвета списка — по времени суток
  const LOOK = {
    morning: { wall: ['#fff1e2', '#ffd8c6'], dots: '#ffffff', frame: '#ffffff', side: '#f3cdb9', cloth: ['#ffb3a2', '#ff9a8d', '#ffcabd'], sky: ['#f9c4cd', '#fde0d2', '#fff1d4'], sun: '#fff3c0', cloud: '#fff9f2',
      hills: ['#b9d6b8', '#9cc79b', '#7fb685'], tree: '#6aa577', floor: ['#eeb896', '#dd9f7d'], yarn: ['#ff8f86', '#ffb9b0'], pot: ['#ffffff', '#ffe0d4'], leaf: ['#7dbb8a', '#5fa574'],
      ink: '#6d3437', soft: 'rgba(109, 52, 55, 0.62)', card: 'rgba(255, 255, 255, 0.78)', line: 'rgba(109, 52, 55, 0.12)', chip: '#ff7f73', chipInk: '#ffffff', pill: '#6d3437', pillInk: '#ffffff' },
    day: { wall: ['#ffeaf2', '#ffc9dc'], dots: '#ffffff', frame: '#ffffff', side: '#f2bcd0', cloth: ['#ff9fc4', '#ff86b4', '#ffc0d8'], sky: ['#6fc0f5', '#a5dbfa', '#e2f6ff'], sun: '#fff2a8', cloud: '#ffffff',
      hills: ['#a9dfae', '#85cf8d', '#62ba74'], tree: '#4aa365', floor: ['#eda9bf', '#db8ba8'], yarn: ['#6f9cf5', '#a4c2ff'], pot: ['#ffffff', '#ffd9e6'], leaf: ['#74c487', '#52ab6d'],
      ink: '#7c2350', soft: 'rgba(124, 35, 80, 0.6)', card: 'rgba(255, 255, 255, 0.8)', line: 'rgba(124, 35, 80, 0.12)', chip: '#f25c98', chipInk: '#ffffff', pill: '#7c2350', pillInk: '#ffffff' },
    evening: { wall: ['#eadcff', '#c3a9f2'], dots: '#ffffff', frame: '#fffaff', side: '#ad8fe0', cloth: ['#9a7ce0', '#8564d2', '#b9a0f0'], sky: ['#8a63b8', '#f08fa8', '#ffd09a'], sun: '#ffe9b0', cloud: '#ffc9c4',
      hills: ['#a8709f', '#865a94', '#664886'], tree: '#54397a', floor: ['#a385d8', '#8a69c4'], yarn: ['#ff9db5', '#ffc6d4'], pot: ['#fff4ff', '#dcc6fa'], leaf: ['#7fae9b', '#5f9384'],
      ink: '#412468', soft: 'rgba(65, 36, 104, 0.62)', card: 'rgba(255, 255, 255, 0.76)', line: 'rgba(65, 36, 104, 0.13)', chip: '#7a4fd0', chipInk: '#ffffff', pill: '#412468', pillInk: '#ffffff' },
    night: { wall: ['#2b3a72', '#161f47'], dots: '#8fa3e6', frame: '#dfe6ff', side: '#0f1738', cloth: ['#4a5aa6', '#3b4a91', '#6272c0'], sky: ['#0f1a45', '#27407c', '#56739f'], sun: '#fff0c2', cloud: '#5d76ad',
      hills: ['#33538a', '#264374', '#1a325f'], tree: '#132650', floor: ['#202b5c', '#151d42'], yarn: ['#ffc46b', '#ffdca0'], pot: ['#dfe6ff', '#a9b8ea'], leaf: ['#4f8f8a', '#3c7576'],
      ink: '#ffffff', soft: 'rgba(222, 230, 255, 0.66)', card: 'rgba(255, 255, 255, 0.1)', line: 'rgba(255, 255, 255, 0.13)', chip: '#ffd982', chipInk: '#2a2350', pill: '#ffffff', pillInk: '#1b2552' },
    // чёрное оформление: кирпич, окно в мелкую чёрную раму, за окном город
    black: { loft: true, wall: ['#1d1d20', '#0b0b0c'], seam: '#000000', frame: '#050506', trim: '#3a3a3f', side: '#000000', sky: ['#2b2b2f', '#6a6a70', '#b9b9be'], sun: '#ffffff', cloud: '#8f8f95',
      hills: ['#7d7d83', '#4a4a4f', '#202023'], lamp: '#f4f4f6', floor: ['#19191b', '#0a0a0b'], pot: ['#f2f2f4', '#a9a9ae'], leaf: ['#5a5a60', '#77777d'],
      ink: '#ffffff', soft: 'rgba(235, 235, 240, 0.64)', card: 'rgba(255, 255, 255, 0.09)', line: 'rgba(255, 255, 255, 0.14)', chip: '#ffffff', chipInk: '#0b0b0c', pill: '#ffffff', pillInk: '#0b0b0c' },
    white: { loft: true, wall: ['#ffffff', '#dedee2'], seam: '#c4c4ca', frame: '#0c0c0d', trim: '#0c0c0d', side: '#9a9aa0', sky: ['#c4c4c9', '#dedee2', '#f7f7f8'], sun: '#ffffff', cloud: '#ffffff',
      hills: ['#a9a9af', '#77777d', '#3a3a3f'], lamp: '#f4f4f6', floor: ['#b9b9bf', '#9c9ca2'], pot: ['#1a1a1c', '#3a3a3f'], leaf: ['#5a5a60', '#3f3f44'],
      ink: '#0b0b0c', soft: 'rgba(11, 11, 12, 0.6)', card: 'rgba(255, 255, 255, 0.82)', line: 'rgba(11, 11, 12, 0.12)', chip: '#0b0b0c', chipInk: '#ffffff', pill: '#0b0b0c', pillInk: '#ffffff' },
  };

  let ids = 0, defs = '';
  const grad = (c, turn = '') => { const id = `s${ids += 1}`; defs += `<linearGradient id="${id}" x1="0" y1="0" ${turn || 'x2="0" y2="1"'}>${c.map((x, i) => `<stop offset="${i / (c.length - 1)}" stop-color="${x}"/>`).join('')}</linearGradient>`; return `url(#${id})`; };
  const fill = (d, c, more = '') => `<path d="${d}" fill="${c}"${more}/>`;
  const line = (d, c, w, more = '') => `<path d="${d}" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"${more}/>`;
  const dot = (x, y, r, c, more = '') => `<circle cx="${x}" cy="${y}" r="${r}" fill="${c}"${more}/>`;
  const cloud = (x, y, k, c, o) => `<g transform="translate(${x} ${y}) scale(${k})" fill="${c}" opacity="${o}"><circle cx="0" cy="0" r="30"/><circle cx="38" cy="-18" r="40"/><circle cx="84" cy="-4" r="32"/><rect x="-30" y="-4" width="146" height="34" rx="17"/></g>`;

  // окно: сверху арка, снизу подоконник на высоте SILL
  const L = 118, R = 962, TOP = 414, ARC = 590, SILL = 812;
  const HOLE = `M${L} ${SILL}V${ARC}C${L} ${TOP + 46} ${L + 170} ${TOP} 540 ${TOP}S${R} ${TOP + 46} ${R} ${ARC}V${SILL}Z`;

  function view(c, look) {
    const night = look === 'night', [sx, sy, sr] = { morning: [372, 640, 46], day: [390, 492, 42], evening: [388, 664, 56], night: [392, 494, 42] }[look];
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
    return rows.map((row, i) => fill(row.map(([x, w, y]) => `M${x} ${y}H${x + w}V${SILL}H${x}Z`).join('') + (i ? '' : 'M404 610V566H408V610ZM548 566V540H576V566ZM560 540L562 492L564 540Z'), c.hills[i])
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

  function art(look) {
    ids = 0; defs = '';
    const c = LOOK[look];
    const spots = c.loft ? [bricks(c)] : []; for (let y = c.loft ? 1700 : 60, k = 0; y < 1700; y += 92, k += 1) for (let x = k % 2 ? 0 : 60; x <= W; x += 120) if ((y > 340 && y < 880) || y > 1490 || y < 150 || x < 60 || x > 1020) spots.push(dot(x, y, 5, c.dots, ' opacity="0.42"'));
    const cat = window.ZCat.cat().replace('class="c-lids"', 'class="c-lids" opacity="0"').replace('<svg ', '<svg x="548" y="470" width="444" height="365" ');
    const rings = [90, 160, 230, 300].flatMap((x) => [x, W - x]).map((x) => `<circle cx="${x}" cy="394" r="11" fill="none" stroke="${c.frame}" stroke-width="5"/>`).join('');
    const body = `<rect width="${W}" height="${H}" fill="${grad(c.wall)}"/>${spots.join('')}
      ${fill(HOLE, c.side, ' opacity="0.55" transform="translate(0 10)"')}<g clip-path="url(#hole)">${c.loft ? loft(c) : view(c, look)}${c.loft ? line(`M329 ${TOP}V${SILL}M540 ${TOP}V${SILL}M751 ${TOP}V${SILL}M${L} 548H${R}M${L} 680H${R}`, c.frame, 11) : line(`M540 ${TOP}V${SILL}M${L} 632H${R}`, c.frame, 15)}</g>${c.loft ? line(HOLE, c.trim, 34) : ''}${line(HOLE, c.frame, 26)}
      ${c.loft ? '' : `${curtain(c)}${curtain(c, true)}${line('M46 384H1034', c.frame, 13)}${dot(40, 384, 15, c.frame)}${dot(1040, 384, 15, c.frame)}${rings}`}
      <rect x="62" y="${SILL + 16}" width="956" height="34" rx="10" fill="${c.side}" opacity="0.6"/><rect x="50" y="${SILL - 6}" width="980" height="38" rx="${c.loft ? 6 : 17}" fill="${c.trim || c.frame}"/>
      <g transform="translate(300 ${SILL - 4})">${line('M0 -70C-6 -110 -34 -132 -66 -138M0 -70C4 -120 26 -146 58 -156M0 -66C0 -110 -4 -150 -10 -180', c.leaf[1], 6)}${[[-66, -138, -28], [58, -156, 24], [-10, -182, -4], [-40, -108, -50], [36, -112, 48]].map(([x, y, a]) => fill('M0 0C-17 -13 -19 -39 0 -56C19 -39 17 -13 0 0Z', c.leaf[0], ` transform="translate(${x} ${y + 18}) rotate(${a})"`)).join('')}
        ${fill('M-46 -74H46L36 0H-36Z', grad(c.pot))}<rect x="-52" y="-86" width="104" height="22" rx="8" fill="${c.pot[0]}"/></g>
      <ellipse cx="766" cy="${SILL + 2}" rx="178" ry="10" fill="${c.loft ? '#000000' : c.side}" opacity="0.5"/>${cat}
      <rect y="1748" width="${W}" height="172" fill="${grad(c.floor)}"/><rect y="1724" width="${W}" height="30" fill="${c.trim || c.frame}"/><rect y="1752" width="${W}" height="7" fill="${c.side}" opacity="0.6"/>
      ${c.loft ? '' : yarn(c)}`;
    return `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}"><defs><clipPath id="hole"><path d="${HOLE}"/></clipPath>${defs}</defs>${body}</svg>`;
  }

  const load = (svg) => new Promise((ok, fail) => { const img = new Image(); img.onload = () => ok(img); img.onerror = fail; img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg); });

  // data: { name, title, dates, rows: [{ wd, num, slots: ['10:00', '12:00–15:00'] }], busy, call, link, sign }
  async function draw(canvas, look, data) {
    const img = await load(art(look)), c = LOOK[look], g = canvas.getContext('2d');
    canvas.width = W; canvas.height = H;
    g.drawImage(img, 0, 0, W, H);
    g.textBaseline = 'middle';
    const font = (size, weight = 700) => { g.font = `${weight} ${size}px ${FONT}`; };
    // уменьшаем буквы, пока строка не поместится; совсем длинную обрываем
    const fit = (text, size, weight, width, least = 0.6) => {
      let s = size; font(s, weight);
      while (g.measureText(text).width > width && s > size * least) font(s -= 2, weight);
      let out = text;
      while (g.measureText(out).width > width && out.length > 3) out = out.slice(0, -2).trimEnd() + '…';
      return out;
    };
    const put = (text, x, y, color, align = 'left') => { g.fillStyle = color; g.textAlign = align; g.fillText(text, x, y); };
    const box = (x, y, w, h, r, color) => { g.fillStyle = color; g.beginPath(); g.moveTo(x + r, y); g.arcTo(x + w, y, x + w, y + h, r); g.arcTo(x + w, y + h, x, y + h, r); g.arcTo(x, y + h, x, y, r); g.arcTo(x, y, x + w, y, r); g.fill(); };

    put(fit(data.title, 104, 800, 940), W / 2, 238, c.ink, 'center');
    const under = [data.name, data.dates].filter(Boolean).join(' · ');
    put(fit(under, 42, 600, 920), W / 2, 324, c.soft, 'center');

    // список: чем меньше дней, тем просторнее строки
    const from = 886, room = 596, n = data.rows.length, step = Math.min(n < 5 ? 128 : 104, room / n), top = from + (room - step * n) / 2, X = 70, wide = W - X * 2;
    box(X, top - 10, wide, step * n + 20, 46, c.card);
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
    box((W - w) / 2, 1522, w, 84, 42, c.pill); put(link, W / 2, 1565, c.pillInk, 'center');
    font(30, 600); put(data.sign, W / 2, 1662, c.soft, 'center');
    return canvas;
  }

  const looks = (loft) => Object.keys(LOOK).filter((x) => !!LOOK[x].loft === loft);
  window.ZStory = { draw, LOOKS: { color: looks(false), mono: looks(true) } };
})();
