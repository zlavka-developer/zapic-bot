/* Мультяшный пейзаж виджета: озеро, лес, море и холмы, утром, днём, вечером и ночью.
   Всё нарисовано здесь векторами, картинок нет. Рамка 400×150, движение — в app.css (.sc-*). */
(() => {
  'use strict';
  const SCENES = ['lake', 'sea', 'hills', 'forest'];

  // утро 5–11, день 11–17, вечер 17–22, ночь 22–5
  const part = (min) => (min < 300 || min >= 1320 ? 'night' : min < 660 ? 'morning' : min < 1020 ? 'day' : 'evening');
  // каждый день — другой пейзаж; в чёрном оформлении через день город
  let mono = false;
  const scene = (iso) => { const day = Math.floor(Date.parse(iso + 'T00:00:00Z') / 864e5); return mono ? ['city', 'lake', 'city', 'forest'][day % 4] : SCENES[day % SCENES.length]; };

  // одинаковая «случайность» при каждой перерисовке: звёзды и листья не прыгают
  const dice = (seed) => () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
  const many = (n, seed, make) => { const r = dice(seed); return Array.from({ length: n }, (_, i) => make(r, i)).join(''); };
  const f1 = (x) => +x.toFixed(1);
  const late = (s) => `animation-delay:calc(var(--t) - ${s.toFixed(1)}s);`;
  const at = (x, y, more = '') => `left:${f1(x / 4)}%;top:${f1(y / 1.5)}%;${more}`;

  // ── кисти ─────────────────────────────────────────────────────────────

  const layer = (cls, inside, w = 400) => `<svg class="sc-l ${cls}" viewBox="0 0 ${w} 150">${inside}</svg>`;
  const fill = (d, c, more = '') => `<path d="${d}" fill="${c}"${more}/>`;
  const dot = (x, y, r, c, more = '') => `<circle cx="${f1(x)}" cy="${f1(y)}" r="${f1(r)}" fill="${c}"${more}/>`;
  const oval = (x, y, a, b, c, more = '') => `<ellipse cx="${f1(x)}" cy="${f1(y)}" rx="${f1(a)}" ry="${f1(b)}" fill="${c}"${more}/>`;
  const line = (d, c, w, more = '') => `<path d="${d}" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"${more}/>`;
  // плавный переход сверху вниз
  let uid = 0;
  const shade = (a, b, draw) => { const id = `z${++uid}`; return `<linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop stop-color="${a}"/><stop offset="1" stop-color="${b}"/></linearGradient>${draw(`url(#${id})`)}`; };
  const soft = (d, [a, b]) => shade(a, b, (c) => fill(d, c));

  const CLOUDS = [
    'M7 24H63A7.5 7.5 0 0 0 64 9A10 10 0 0 0 50 5.5A15 15 0 0 0 23 6A9.5 9.5 0 0 0 10 12.5A6 6 0 0 0 7 24Z',
    'M5 20H72C78 20 78 14 71 13.5C66 13 64 11.5 60 11.5A11 11 0 0 0 41 7A13 13 0 0 0 17 11.5C12 11.5 9 13 5 14C0 15.5 0 20 5 20Z',
    'M3 13H46C50 13 50 8.5 45 8A9 9 0 0 0 30 4.5A8 8 0 0 0 16 7.5C11 7 6 8 3 9C0 10 0 13 3 13Z',
  ];
  const cloud = (k, x, y, s, [a, b], o = 1) => `<g transform="translate(${x} ${y}) scale(${s})" opacity="${o}">${soft(CLOUDS[k], [a, b])}</g>`;
  // лента облаков вдвое шире рамки: левая половина равна правой, поэтому шва нет
  const clouds = (list, c) => layer('sc-clouds', [0, 400].map((dx) => list.map(([k, x, y, s, o]) => cloud(k, x + dx, y, s, c, o)).join('')).join(''), 800);

  const sun = (x, y, r, c, halo) => `<i class="sc-sun" style="${at(x, y, `--r:${f1(r / 4)}%;--c:${c};--halo:${halo};`)}"></i>`;
  const moon = (x, y, r) => sun(x, y, r, '#fff3cf', '255, 240, 200') + layer('', dot(x - r * 0.35, y - r * 0.2, r * 0.2, '#ecdcae') + dot(x + r * 0.35, y + r * 0.3, r * 0.26, '#ecdcae') + dot(x + r * 0.25, y - r * 0.45, r * 0.13, '#ecdcae') + dot(x - r * 0.25, y + r * 0.5, r * 0.14, '#ecdcae'));
  const stars = (h = 80) => many(30, 77, (r) => { const s = 1 + r() * 1.5; return `<i class="sc-star" style="${at(r() * 400, r() * h, `width:${f1(s)}px;height:${f1(s)}px;${late(r() * 6)}`)}"></i>`; }) + '<i class="sc-meteor"></i>';
  const flock = (c) => `<span class="sc-birds" style="color:${c}">${[[0, 9, 1], [16, 3, 0.8], [28, 13, 0.85]].map(([x, y, k], i) =>
    `<svg viewBox="0 -4 20 14" style="left:${x}px;top:${y}px;width:${f1(11 * k)}px"><path d="M0 4.5Q5 -2.5 10 5Q15 -2.5 20 4.5" style="animation-delay:${-i * 0.23}s"/></svg>`).join('')}</span>`;
  const flies = () => many(10, 41, (r) => `<i class="sc-fly" style="${at(12 + r() * 215, 84 + r() * 58, late(r() * 16))}"></i>`);
  const moth = (x, y, d, c) => `<span class="sc-moth" style="${at(x, y, late(d))}color:${c}"><svg viewBox="0 0 20 16"><path d="M10 8C6 0 0 1 1 6C2 10 7 10 10 8C7 11 5 15 8 15C10 15 10 11 10 8Z"/><path d="M10 8C14 0 20 1 19 6C18 10 13 10 10 8C13 11 15 15 12 15C10 15 10 11 10 8Z"/></svg></span>`;
  // падают листья или лепестки
  const falling = (n, colors, shape, speed = 1) => many(n, 23, (r, i) => `<svg class="sc-fall" viewBox="0 0 10 10" style="${at(20 + r() * 330, -8, `--w:${f1(-30 - r() * 50)}px;width:${f1(5 + r() * 3)}px;animation-duration:${f1((11 + r() * 8) / speed)}s;${late(r() * 19)}`)}"><path d="${shape}" fill="${colors[i % colors.length]}"/></svg>`);
  const LEAF = 'M0 5C2 0 8 0 10 5C8 10 2 10 0 5Z', PETAL = 'M1 5C1 1 6 0 10 3C9 8 3 10 1 5Z';

  // ёлка из двух половинок, светлой и тёмной
  function fir(x, y, h, [a, b, trunk], n = 4) {
    const side = (s, c) => {
      let d = `M${x} ${f1(y - h)}`;
      for (let i = 1; i <= n; i++) {
        const ty = y - h + h * 0.9 * (i / n) ** 0.94, w = h * 0.31 * (0.32 + 0.68 * i / n);
        d += `Q${f1(x + s * w * 0.42)} ${f1(ty - h * 0.1)} ${f1(x + s * w)} ${f1(ty)}` + (i < n ? `L${f1(x + s * w * 0.46)} ${f1(ty - h * 0.012)}` : `Q${f1(x + s * w * 0.5)} ${f1(ty + h * 0.03)} ${x} ${f1(ty + h * 0.03)}`);
      }
      return `<path d="${d}Z" fill="${c}" stroke="${c}" stroke-width="0.8" stroke-linejoin="round"/>`;
    };
    return `<g${h > 15 ? ` class="sc-tree" style="transform-origin:${x}px ${y}px;animation-delay:${-x % 7}s"` : ''}><path d="M${f1(x - h * 0.024)} ${f1(y - h * 0.12)}h${f1(h * 0.048)}V${y}h${f1(-h * 0.048)}Z" fill="${trunk}"/>${side(-1, a)}${side(1, b)}</g>`;
  }
  const bush = (list, c) => list.map(([x, y, r]) => dot(x, y, r, c)).join('');
  const flowers = (list, colors, stem) => list.map(([x, y, s], i) => `<g class="sc-tree" style="transform-origin:${x}px ${y + 7 * s}px;animation-duration:3.4s;animation-delay:${-i * 0.7}s">${line(`M${x} ${y}V${y + 8 * s}`, stem, 0.9)}${[0, 72, 144, 216, 288].map((g) => dot(x + 1.7 * s * Math.sin(g / 57.3), y - 1.7 * s * Math.cos(g / 57.3), 1.35 * s, colors[i % colors.length])).join('')}${dot(x, y, 1.05 * s, '#ffd76a')}</g>`).join('');
  const blades = (x0, x1, y, h, c, seed) => many(Math.round((x1 - x0) / 4.2), seed, (r, i) => { const x = x0 + i * 4.2 + r() * 3, k = h * (0.55 + r() * 0.6), b = (r() - 0.4) * 5; return `<path d="M${f1(x - 1.1)} ${y}Q${f1(x)} ${f1(y - k * 0.6)} ${f1(x + b)} ${f1(y - k)}Q${f1(x + 1)} ${f1(y - k * 0.5)} ${f1(x + 1.3)} ${y}Z" fill="${c}"/>`; });
  const streaks = (list, c) => list.map(([x, y, w], i) => `<i class="sc-glint" style="${at(x, y, `width:${f1(w / 4)}%;background:${c};${late(i * 1.3)}`)}"></i>`).join('');

  // ── краски ────────────────────────────────────────────────────────────

  const C = {
    lake: {
      morning: { sky: '#f6dcc6,#fdf0d2 62%,#fbe9c4', cloud: ['#fffaf0', '#fdeedd'], far: ['#a9c9c4', '#dfe8d2'], lit: ['#c6dccd', '#e9eed8'], snow: '#fff8ea', left: ['#8fbcab', '#a9cdb0'], right: ['#7db0ab', '#93c0ae'], right2: ['#5f9a97', '#76ad9d'], shore: '#e4e79f', lake: ['#a7d3cf', '#7fb9bb'], line: '#e9f6ec', hill: ['#c3d77c', '#9fc065'], hill2: ['#8cb566', '#6f9f5c'], front: '#5e9259', fir: ['#3f7c62', '#2f6355', '#2b4a41'], bird: '#5d8c8c' },
      day: { sky: '#a9dbe8,#d3eee9 60%,#eef6dc', cloud: ['#ffffff', '#eef8f4'], far: ['#7fb8bf', '#c4e0d6'], lit: ['#a5d0c9', '#d9ebda'], snow: '#ffffff', left: ['#6fae95', '#8dc3a0'], right: ['#5fa3a4', '#7ab7a8'], right2: ['#43888f', '#5c9f98'], shore: '#dce98c', lake: ['#7cc3d3', '#55a5bd'], line: '#dcf4f4', hill: ['#b5d766', '#8fbf52'], hill2: ['#78b058', '#5b9650'], front: '#4a8a4f', fir: ['#2f7758', '#215a4c', '#24413a'], bird: '#3d7580' },
      evening: { sky: '#f3a9a4,#fbc7a2 48%,#ffe0a6', cloud: ['#ffd9c4', '#fbb5a6'], far: ['#b27fa3', '#f0b2a2'], lit: ['#d79aa8', '#f9c8a6'], snow: '#ffe6cf', left: ['#a56f94', '#c98797'], right: ['#94648f', '#b67892'], right2: ['#744e80', '#91608a'], shore: '#ffd48c', lake: ['#f0a294', '#b0789a'], line: '#ffe5b8', hill: ['#c9a068', '#997a62'], hill2: ['#7f6466', '#64506a'], front: '#54446a', fir: ['#5a4a72', '#43385f', '#352c4c'], bird: '#7d5680' },
      night: { sky: '#16224f,#2a4478 60%,#47689a', cloud: ['#5b77ab', '#435f96'], far: ['#3d5f92', '#5578a4'], lit: ['#4d72a2', '#6285ad'], snow: '#c7d8f0', left: ['#2b4f78', '#365f84'], right: ['#27486f', '#315a7e'], right2: ['#1d3a5f', '#274b6d'], shore: '#6f94a6', lake: ['#4470a0', '#284d7d'], line: '#c4dcf5', hill: ['#35696f', '#265261'], hill2: ['#214a59', '#1a3c4e'], front: '#163446', fir: ['#1d4350', '#142f42', '#10253a'], bird: '#1b2f55' },
    },
    forest: {
      morning: { sky: '#fbe3cd,#fdf1d6 60%,#f4f1cf', cloud: ['#fffaf0', '#fff1de'], rim: '#fff0b4', leaf: '#b9d378', dark: '#8fb863', mark: '#7aa658', twig: '#8c6d55', wood: ['#8b6a57', '#6e5148'], bark: '#a5826a', bird: '#6b7f73' },
      day: { sky: '#9fd3ea,#bfe4ee 60%,#d6efe6', cloud: ['#ffffff', '#ecf8f8'], rim: '#eaf0a6', leaf: '#93c150', dark: '#649c40', mark: '#4f8838', twig: '#6b5a3c', wood: ['#6d5444', '#4f3d3a'], bark: '#8a6c55', bird: '#2f5560' },
      evening: { sky: '#e9959f,#fbb99b 55%,#ffdba0', cloud: ['#ffd6bd', '#fbb7a4'], rim: '#ffce8a', leaf: '#c07f6c', dark: '#935a69', mark: '#7c4a63', twig: '#5c3a55', wood: ['#6b4560', '#4c3150'], bark: '#8a5c6c', bird: '#6d4067' },
      night: { sky: '#141f4c,#22386f 60%,#355590', cloud: ['#4c689f', '#3a5489'], rim: '#6c9aa9', leaf: '#2f6474', dark: '#214b5f', mark: '#3d7884', twig: '#142c41', wood: ['#2a3e5b', '#1a2a45'], bark: '#3f5878', bird: '#1b2f55' },
    },
    sea: {
      morning: { sky: '#f9d5cb,#fdebd0 62%,#fff4d6', cloud: ['#fffaf2', '#fde9dc'], sea: ['#c3e2dc', '#a5d2d2', '#87bfc6', '#6caab6'], line: '#ffffff', cliff: ['#f7e2cd', '#e5c0b0'], cliff2: '#d9b0a6', top: '#b9cf7f', top2: '#9dbb72', rock: '#a98f92', house: ['#fffaf0', '#ee9b86', '#8d7f91'], hill: ['#c3d77c', '#98bd66'], front: '#7aa95c', sail: '#fffaf2', hull: '#d98771', bird: '#7f8ea0', petal: ['#ffffff', '#ffc1b6'] },
      day: { sky: '#9bd6ee,#c5e9f1 60%,#e6f6ea', cloud: ['#ffffff', '#eef9fa'], sea: ['#8fd6dc', '#66bfd0', '#46a6c0', '#328dab'], line: '#ffffff', cliff: ['#f6e6cd', '#dcc3a8'], cliff2: '#c9ab93', top: '#a4cf60', top2: '#84b650', rock: '#7d8790', house: ['#ffffff', '#ee7f6c', '#596b80'], hill: ['#b5d766', '#86ba50'], front: '#639f4c', sail: '#ffffff', hull: '#d96f59', bird: '#4a7f97', petal: ['#ffffff', '#ffb4b0'] },
      evening: { sky: '#ec98a4,#fcbd9f 50%,#ffe1a4', cloud: ['#ffd8c2', '#f9b0a6'], sea: ['#f7b79c', '#dd94a0', '#b277a0', '#8a6097'], line: '#ffe8bd', cliff: ['#f3b49a', '#c98395'], cliff2: '#ad6c8b', top: '#b38a66', top2: '#93705f', rock: '#79557d', house: ['#ffe9d2', '#d9697a', '#6b4a78'], hill: ['#bd9668', '#8a6d66'], front: '#6a5268', sail: '#fff0dc', hull: '#8a4a70', bird: '#8a5a83', petal: ['#ffe3cf', '#f59a98'] },
      night: { sky: '#131e4b,#263f77 60%,#41649c', cloud: ['#526ea4', '#3d598f'], sea: ['#3f6da1', '#315a8f', '#26497c', '#1c3a69'], line: '#bcd6f3', cliff: ['#6d83ae', '#48608f'], cliff2: '#3c527f', top: '#2f6672', top2: '#265562', rock: '#263a63', house: ['#c5d3ec', '#7d6a9c', '#263459'], hill: ['#316570', '#224c5c'], front: '#193c4d', sail: '#c5d3ec', hull: '#1a2850', bird: '#1b2f55', petal: ['#a9bfe2', '#8f8cc0'] },
    },
    hills: {
      morning: { sky: '#fbd6d3,#fee9d4 60%,#fff5d9', cloud: ['#fffaf4', '#fdeae2'], far: ['#c9cfdc', '#e3e0d8'], mid: ['#b5d3b4', '#cfe0b4'], near: ['#a3c98d', '#bcd68a'], hill: ['#c6da80', '#9cc06a'], front: '#7dab5e', row: '#c8a9cf', crown: ['#fbd3d6', '#f3b3c0', '#fff0ee'], wood: '#8d6a60', wall: '#fffaf0', roof: '#e79a86', window: '#8aa5b0', ball: ['#f59c8b', '#fff3e0', '#f7c873'], bird: '#8a8ca0', petal: ['#ffd9dc', '#f7b9c6'] },
      day: { sky: '#a3d9ee,#cdecee 58%,#eff8de', cloud: ['#ffffff', '#eff9f6'], far: ['#94c4cf', '#bfdfd6'], mid: ['#8cc7a0', '#aad79c'], near: ['#83bf6c', '#a0d071'], hill: ['#b7da68', '#8bc053'], front: '#66a64f', row: '#b79bd6', crown: ['#ffc3cf', '#f59db3', '#ffe4e6'], wood: '#7d594b', wall: '#ffffff', roof: '#ec8069', window: '#6b93a8', ball: ['#ef7f6f', '#fff6e6', '#ffc75f'], bird: '#4a7f97', petal: ['#ffd0d8', '#ffa9bc'] },
      evening: { sky: '#e997ab,#fbbda5 50%,#ffe2a8', cloud: ['#ffdcc8', '#f8b2ae'], far: ['#b384ac', '#dba0a4'], mid: ['#a9789e', '#cd9395'], near: ['#96708c', '#b98a80'], hill: ['#c79f6e', '#94756a'], front: '#6f566c', row: '#8b5f9c', crown: ['#f0a0ac', '#cd7896', '#ffcdbd'], wood: '#5b3d58', wall: '#ffe7d0', roof: '#b9607a', window: '#ffe08a', ball: ['#d9667a', '#ffe6cc', '#f8b062'], bird: '#8a5a83', petal: ['#ffc6c0', '#ee94a6'] },
      night: { sky: '#151f4e,#2a427b 60%,#4a6ba2', cloud: ['#5872a8', '#425d94'], far: ['#3a5789', '#47699a'], mid: ['#2f557e', '#38668a'], near: ['#285268', '#306274'], hill: ['#33696e', '#234f5d'], front: '#1a3f4e', row: '#4c5590', crown: ['#7480b8', '#56649f', '#9aa6d6'], wood: '#1b2b48', wall: '#8ea4cd', roof: '#4a4f86', window: '#ffe08a', ball: ['#77659f', '#a9b6dc', '#8791c4'], bird: '#1b2f55', petal: ['#a4aedd', '#8791c4'] },
    },
  };

  // ── пейзажи ───────────────────────────────────────────────────────────

  const SUN = { morning: ['#fff6d2', '255, 246, 214'], day: ['#fff3c0', '255, 247, 208'], evening: ['#fff0b8', '255, 226, 160'] };
  const light = (time, spots) => (time === 'night' ? stars() + moon(...spots.night, 11) : sun(...spots[time], time === 'evening' ? 17 : 13, ...SUN[time]));

  const PLACE = {
    lake: (c, time) => `${light(time, { morning: [206, 45], day: [212, 18], evening: [204, 66], night: [212, 18] })}
      ${clouds([[1, 28, 12, 0.72, 0.75], [0, 150, 4, 0.62, 0.9], [2, 262, 6, 1, 0.9], [1, 320, 34, 0.7, 0.7]], c.cloud)}
      ${layer('', soft('M0 106V90C16 85 34 80 50 79C64 78 74 86 90 84C112 80 126 68 146 66C160 65 168 73 180 70C206 63 228 34 250 18C261 10 273 13 283 24C300 43 312 51 328 49C346 46 356 58 374 66C386 71 394 73 400 74V106Z', c.far)
        + soft('M180 70C206 63 228 34 250 18C247 36 233 46 238 60C243 76 214 82 198 106H112C140 92 160 84 180 70Z', c.lit)
        + fill('M236 30C241 26 246 21 250 18C261 10 273 13 283 24L287 28C282 32 279 27 275 30C271 34 268 27 263 31C258 36 254 28 249 32C245 35 241 28 236 30Z', c.snow)
        + soft('M0 82C28 80 62 90 92 97C114 102 136 105 152 106H0Z', c.left) + soft('M400 60C368 60 348 74 320 85C288 96 250 101 208 106H400Z', c.right)
        + bush([[8, 104, 7], [18, 105, 5], [36, 106, 6], [112, 106, 3.5], [119, 106, 5]], c.right2[0]) + soft('M400 80C372 80 352 90 330 97C310 102 290 105 262 106H400Z', c.right2)
        + [[134, 9], [141, 12], [147, 8], [168, 8]].map(([x, h]) => fir(x, 106, h, c.fir, 3)).join('')
        + fill('M0 104.6H400V108H0Z', c.shore) + soft('M0 107.4H400V150H0Z', c.lake))}
      ${streaks([[24, 113, 46], [92, 119, 30], [138, 112, 34], [62, 125, 38], [156, 122, 26], [8, 121, 22]], c.line)}
      ${layer('', soft('M0 128C28 124 62 130 98 141C112 146 122 149 132 150H0Z', c.hill2) + soft('M104 150C136 136 172 127 210 125C262 122 322 127 400 120V150Z', c.hill)
        + oval(216, 131, 13, 1.7, c.hill2[0]) + oval(193, 134, 8, 1.2, c.hill2[0]))}
      ${layer('', fir(212, 131, 47, c.fir) + fir(193, 134, 28, c.fir, 3) + fir(385, 124, 84, c.fir, 5))}`,

    forest: (c, time) => {
      const tree = (cls, x, y, list, twigs) => {   // крона: светлый край, лист, тень внутри, веточки
        const r = dice(cls.length * 7 + list.length), rim = list.map(([a, b, k]) => dot(a, b, k + 3.4, c.rim)).join(''), leaf = list.map(([a, b, k]) => dot(a, b, k, c.leaf)).join('');
        const dark = list.map(([a, b, k]) => dot(a + (x - a) * 0.2, b + (y - b) * 0.2, k * 0.62, c.dark)).join('');
        const marks = list.map(([a, b, k]) => [0, 1, 2].map(() => { const g = r() * 6.28, q = k * (0.62 + r() * 0.42); return `<path d="M-2.4 0C-1 -1.6 1 -1.6 2.4 0C1 1.6 -1 1.6 -2.4 0Z" transform="translate(${f1(a + q * Math.cos(g))} ${f1(b + q * Math.sin(g))}) rotate(${Math.round(r() * 180)})" fill="${r() < 0.4 ? c.rim : c.mark}"/>`; }).join('')).join('');
        return layer(`sc-crown ${cls}`, rim + leaf + dark + twigs.map(([d, w]) => line(d, c.twig, w)).join('') + marks).replace('viewBox', `style="transform-origin:${x / 4}% ${y / 1.5}%" viewBox`);
      };
      return `${time === 'night' ? stars(120) + moon(188, 106, 10.5) : sun(...[188, 106], 11.5, ...SUN[time])}
      ${clouds([[2, 60, 30, 1, 0.8], [1, 170, 64, 0.8, 0.7], [0, 290, 24, 0.7, 0.8]], c.cloud)}
      ${tree('a', 0, 150, [[-1, 62, 12], [-3, 84, 13], [0, 106, 14], [4, 126, 17], [22, 143, 18], [48, 152, 16], [74, 154, 14], [98, 155, 13], [122, 157, 13], [146, 156, 12], [168, 158, 11]], [['M-8 158Q10 146 14 126M2 148Q26 146 44 146M8 140Q0 118 2 98', 2.4], ['M14 132Q22 130 26 134M36 147Q50 152 72 148M3 112Q9 108 10 102M2 98Q-1 82 3 70', 1.3]])}
      ${tree('b', 40, -10, [[-3, 40, 12], [2, 20, 16], [14, 3, 18], [38, -3, 17], [62, -4, 15], [86, -6, 17], [110, -7, 14]], [['M-8 -4Q10 6 18 18M4 2Q2 20 4 36M24 -10Q36 -2 42 7M60 -12Q64 -2 60 5M80 -14Q84 -2 94 5', 1.8], ['M12 8Q22 8 28 12M34 0Q28 6 27 11M84 -2Q80 4 80 7', 1.1]])}
      ${tree('c', 170, -14, [[134, -7, 15], [157, -2, 17], [182, -5, 16], [204, -8, 15]], [['M164 -14Q160 0 150 8M168 -12Q176 -4 186 4', 1.8], ['M160 0Q164 6 168 8M178 -4Q184 -6 192 -2', 1.1]])}
      ${tree('d', 410, 10, [[226, -8, 13], [250, -1, 17], [278, 5, 20], [306, 14, 21], [334, 20, 24], [366, 28, 26], [396, 40, 26]], [['M402 -6Q360 8 316 8Q292 6 276 12M348 8Q336 20 332 32M372 2Q372 22 366 40M300 8Q288 0 268 -2', 2.6], ['M332 20Q322 26 318 26M366 26Q356 34 354 42M284 8Q276 14 270 14', 1.3]])}
      ${tree('a e', 410, 120, [[398, 84, 22], [372, 102, 20], [396, 122, 20], [350, 122, 17], [322, 136, 15], [294, 146, 12]], [['M408 104Q386 104 366 114Q346 122 326 138', 2.6], ['M388 104Q384 94 378 92M360 116Q352 112 344 114', 1.3]])}
      ${layer('', soft('M400 126C366 128 330 133 296 135C262 137 232 136 206 141C199 143 199 147 207 146.5C236 144 262 148 300 148C340 148 372 146 400 150Z', c.wood)
        + line('M250 138.5C262 138 276 138.4 286 138M318 137.6C334 136.6 348 134.8 360 133.4M300 142.6C318 142.8 330 141.8 342 141.4M232 141C238 140.4 242 140.4 246 140.6', c.bark, 1.1) + line('M226 142Q216 134 206 132M222 139Q222 132 219 127', c.wood[0], 2.2))}
      ${layer('sc-crown e', [[203, 131, 40], [207, 137, -20], [214, 128, 80], [220, 124, 110], [224, 129, 30], [198, 142, 10], [199, 135, 70]].map(([x, y, g], i) => `<path d="M-6 0C-3 -4 3 -4 6 0C3 4 -3 4 -6 0Z" transform="translate(${x} ${y}) rotate(${g})" fill="${[c.leaf, c.dark, c.rim][i % 3]}"/>`).join('')).replace('viewBox', 'style="transform-origin:58% 95%" viewBox')}`;
    },

    sea: (c, time) => {
      const wave = (y, a, n, cls, col) => { const w = 400 / n; let d = `M0 ${y}`; for (let i = 0; i < n * 2; i++) d += `q${w / 4} ${-a} ${w / 2} 0t${w / 2} 0`; return layer(`sc-wave ${cls}`, `<path d="${d}V152H0Z" fill="${col}"/>${line(d, c.line, 0.7, ' opacity="0.45"')}`, 800); };
      return `${light(time, { morning: [196, 60], day: [204, 18], evening: [190, 74], night: [204, 18] })}
      ${clouds([[0, 34, 10, 0.7, 0.8], [1, 142, 34, 0.62, 0.8], [1, 238, 8, 0.8, 0.9], [2, 340, 26, 0.9, 0.8]], c.cloud)}
      ${layer('', fill('M0 92H400V150H0Z', c.sea[0]))}
      ${streaks([[178, 95, 24], [168, 98.6, 30], [186, 101, 18], [40, 96, 26], [100, 99, 20]], c.line)}
      <svg class="sc-boat" viewBox="0 0 30 30"><path d="M14 2V20H4C8 15 12 9 14 2Z" fill="${c.sail}"/><path d="M16 6C20 10 23 15 25 20H16Z" fill="${c.sail}" opacity="0.8"/><path d="M3 22H28Q26 28 21 28H9Q4 28 3 22Z" fill="${c.hull}"/></svg>
      ${layer('', soft('M244 112C243 92 248 78 254 62C258 54 270 50 284 46C302 40 316 30 336 27C360 24 380 26 400 22V112Z', c.cliff) + line('M264 62Q260 80 262 108M288 52Q282 76 286 108M318 44Q310 70 314 106M350 34Q344 66 348 106M382 32Q376 62 380 100', c.cliff2, 1.6, ' opacity="0.55"')
        + fill('M249 66C254 54 268 49 284 45C302 40 316 29 336 26C360 22 380 24 400 20V34C382 36 364 33 346 37C326 41 314 51 296 55C280 58 262 58 249 66Z', c.top) + fill('M284 45C302 40 316 29 336 26C330 34 318 42 304 46C296 48 290 46 284 45Z', c.top2)
        + fill('M192 105C194 98 203 95 213 95C223 95 234 98 236 105Z', c.rock)
        + fill('M208.4 96L210.6 66H217.4L219.6 96Z', c.house[0]) + fill('M210 74.4H218L218.6 82H209.4ZM209 88H219L219.6 95.6H208.4Z', c.house[1]) + fill('M209 63.6H219V66.4H209ZM211.4 57H216.6V63.6H211.4Z', c.house[2]) + fill('M210 57.4Q214 50 218 57.4Z', c.house[1]) + dot(214, 60.4, 1.7, '#ffe9a0'))}
      ${time === 'evening' || time === 'night' ? '<i class="sc-beam"></i>' : ''}
      ${wave(106, 2.2, 5, 'a', c.sea[1])}${wave(117, 3, 4, 'b', c.sea[2])}${wave(130, 3.6, 4, 'c', c.sea[3])}
      ${layer('', soft('M178 150C190 137 218 130 250 129C300 127 350 132 400 124V150Z', c.hill) + fill('M178 150C190 137 218 130 250 129C228 135 214 141 210 150Z', c.front, ' opacity="0.45"'))}`;
    },

    hills: (c, time) => {
      const home = (x, y, s) => `<g transform="translate(${x} ${y}) scale(${s})">${fill('M-5 0V-6H5V0Z', c.wall)}${fill('M-6.4 -5.6L0 -11L6.4 -5.6Z', c.roof)}${fill('M-2.6 -4.6H-0.2V-2.2H-2.6ZM1 -4.6H3.4V-2.2H1Z', c.window)}</g>`;
      const pom = (x, y, r, a, b) => line(`M${x} ${y}V${y - r}`, c.wood, r * 0.22) + dot(x, y - r * 1.9, r, a) + dot(x + r * 0.22, y - r * 1.75, r * 0.72, b);
      const crown = [[372, 34, 19], [348, 50, 15], [394, 50, 18], [370, 60, 19], [352, 34, 12], [392, 28, 13]];
      return `${light(time, { morning: [176, 52], day: [188, 18], evening: [170, 80], night: [188, 18] })}
      ${clouds([[1, 22, 14, 0.74, 0.8], [0, 128, 8, 0.56, 0.85], [2, 228, 14, 1, 0.9], [0, 330, 30, 0.6, 0.7]], c.cloud)}
      <svg class="sc-ball" viewBox="0 0 24 34">${fill('M12 0C5 0 0 5 0 11.5C0 18 7 22 9 26H15C17 22 24 18 24 11.5C24 5 19 0 12 0Z', c.ball[0])}${fill('M12 0C8.4 0 6 5 6 11.5C6 18 9 22 10 26H14C15 22 18 18 18 11.5C18 5 15.6 0 12 0Z', c.ball[1])}${fill('M12 0C10.6 0 10 5 10 11.5C10 18 11 22 11.4 26H12.6C13 22 14 18 14 11.5C14 5 13.4 0 12 0Z', c.ball[2])}${line('M9.4 26L10 30M14.6 26L14 30', c.wood, 0.7)}${fill('M9.4 29.6H14.6L14 34H10Z', c.wood)}</svg>
      ${layer('', soft('M0 96C34 78 66 82 100 90C140 99 168 72 214 68C258 64 290 82 326 76C356 71 380 58 400 60V130H0Z', c.far) + soft('M0 108C40 94 82 98 122 106C166 114 204 96 250 92C300 88 350 100 400 88V140H0Z', c.mid)
        + pom(142, 109, 3.6, c.near[0], c.hill[1]) + pom(150, 109.5, 4.6, c.hill[1], c.near[0]) + home(160, 110, 0.95) + home(174, 108, 0.8) + pom(182, 107, 3.4, c.hill[1], c.near[0]) + pom(26, 101, 3.2, c.near[0], c.hill[1])
        + soft('M0 124C44 108 96 110 140 118C190 126 230 112 290 112C330 112 370 116 400 110V150H0Z', c.near)
        + ['M20 121Q50 126 66 150', 'M40 117Q74 124 94 150', 'M62 115Q100 122 124 150', 'M86 114.6Q124 122 152 150'].map((d) => line(d, c.row, 2.6, ' stroke-dasharray="0.1 3.6"')).join('')
        + soft('M150 150C170 136 206 128 250 127C300 126 350 130 400 122V150Z', c.hill) + oval(380, 129, 20, 2.2, c.front, ' opacity="0.5"'))}
      ${layer('sc-crown e', line('M376 128Q378 96 371 62M375 98Q362 84 352 62M376 92Q388 80 393 62', c.wood, 4) + line('M376 128Q378.4 112 376.6 98', c.wood, 6.4) + crown.map(([x, y, r]) => dot(x, y, r, c.crown[0])).join('') + crown.map(([x, y, r]) => dot(x + 2.4, y + 3.4, r * 0.7, c.crown[1], ' opacity="0.6"')).join('') + many(34, 9, (r) => { const [x, y, k] = crown[Math.floor(r() * 6)], g = r() * 6.28; return dot(x + k * 0.8 * Math.cos(g), y + k * 0.8 * Math.sin(g), 1.2 + r() * 1.1, c.crown[2]); })).replace('viewBox', 'style="transform-origin:94% 86%" viewBox')}`;
    },
  };

  // Небо с облаками — на экране записи у клиента: сюда на воздушном шаре спускается кошка (движение — .craft в app.css).
  // В очереди пейзажей по дням его нет
  Object.assign(C, { air: {
    morning: { sky: '#f9ccd3,#fde2d6 58%,#fff2d8', cloud: ['#fffdf9', '#fbe6e2'], bed: ['#ffffff', '#f7dcdc'], bed2: ['#fdeeea', '#f0cfd4'], ball: ['#ff9fb8', '#fff6ea', '#c3adf5', '#fff6ea'], basket: ['#d39a6b', '#ad7349', '#e9b887', '#7f5138'], bird: '#8a8ca0', tint: ['#ffd9b8', '#f7b9c6', '#c9b6f5'] },
    day: { sky: '#74c3f3,#a9ddf8 56%,#e0f5fc', cloud: ['#ffffff', '#e6f5fd'], bed: ['#ffffff', '#cfe9f8'], bed2: ['#eef9ff', '#b9ddf3'], ball: ['#ff94bd', '#fffaf0', '#a99cff', '#fffaf0'], basket: ['#d0945f', '#a86b40', '#ebb780', '#7a4b31'], bird: '#4a87ad', tint: ['#8fd8ea', '#a8c8ff', '#bdb4ff'] },
    evening: { sky: '#e58fb0,#f9b6a8 50%,#ffdfae', cloud: ['#ffe2d2', '#f5b0b4'], bed: ['#fff0e2', '#eea9b6'], bed2: ['#fbd0c8', '#d68fae'], ball: ['#f0719d', '#ffe9d4', '#9d7fd6', '#ffe9d4'], basket: ['#b67657', '#8a4f4d', '#d99c74', '#5f3444'], bird: '#8a5a83', tint: ['#ffb58f', '#ee94a6', '#b48ad6'] },
    night: { sky: '#151f4e,#2a427b 58%,#4f70a8', cloud: ['#6580b6', '#48639b'], bed: ['#a9bfe6', '#6381b8'], bed2: ['#7d98cb', '#4a659f'], ball: ['#b487c4', '#d5dcf5', '#7d80d0', '#d5dcf5'], basket: ['#7d6a80', '#564a6b', '#a08aa0', '#332b4c'], bird: '#1b2f55', tint: ['#4f78b8', '#6f78c8', '#8d79c4'] },
  } });
  // ── чёрное оформление ─────────────────────────────────────────────────
  // Краски те же, но без цвета и темнее: белые буквы читаются в любое время суток. Город есть только здесь.

  const bright = (hex) => [1, 3, 5].reduce((sum, i, k) => sum + parseInt(hex.slice(i, i + 2), 16) * [0.299, 0.587, 0.114][k], 0) / 255;
  const ash = (v) => { const h = Math.round(255 * Math.max(0, Math.min(1, v))).toString(16).padStart(2, '0'); return `#${h}${h}${h}`; };
  const NOIR = { morning: [0.12, 0.56, 1.9], day: [0.12, 0.54, 1.8], evening: [0.11, 0.55, 1.8], night: [0.12, 0.62, 1.15] };
  const noir = (x, time) => (typeof x === 'string' ? x.replace(/#[0-9a-f]{6}/g, (hex) => { const [low, high, bend] = NOIR[time]; return ash(low + high * bright(hex) ** bend); })
    : Array.isArray(x) ? x.map((v) => noir(v, time)) : Object.fromEntries(Object.entries(x).map(([k, v]) => [k, noir(v, time)])));
  // что нарисовано своим цветом (солнце, луна, лепестки) — просто без цвета
  const gray = (svg) => svg.replace(/#[0-9a-f]{6}/g, (hex) => ash(bright(hex))).replace(/--halo:[^;]+;/g, '--halo:255, 255, 255;');
  const MONO = {};
  for (const [name, times] of Object.entries(C)) MONO[name] = Object.fromEntries(Object.entries(times).map(([time, c]) => [time, noir(c, time)]));
  for (const [time, c] of Object.entries(MONO.air)) c.ball = time === 'night' ? ['#1b1b1e', '#d9d9de', '#1b1b1e', '#d9d9de'] : ['#151517', '#f2f2f4', '#151517', '#f2f2f4'];
  MONO.city = {
    morning: { sky: '#3c3c40,#77777c 62%,#a5a5aa', cloud: ['#a9a9ae', '#828287'], far: ['#707075', '#8a8a8f'], mid: ['#4b4b50', '#626267'], near: ['#28282b', '#37373b'], roof: ['#161618', '#0c0c0d'], edge: '#8d8d93', lamp: '#d9d9dd', lit: 0.18, bird: '#1c1c1f' },
    day: { sky: '#4a4a4f,#85858a 60%,#b1b1b6', cloud: ['#c9c9ce', '#9b9ba0'], far: ['#7c7c81', '#98989d'], mid: ['#515156', '#6b6b70'], near: ['#2a2a2e', '#3c3c40'], roof: ['#18181a', '#0d0d0e'], edge: '#a2a2a8', lamp: '#c6c6cb', lit: 0.1, bird: '#1c1c1f' },
    evening: { sky: '#333337,#5b5b60 55%,#98989d', cloud: ['#77777c', '#58585d'], far: ['#5f5f64', '#76767b'], mid: ['#434348', '#545459'], near: ['#28282b', '#353539'], roof: ['#161618', '#0c0c0d'], edge: '#85858b', lamp: '#f4f4f6', lit: 0.42, bird: '#161618' },
    night: { sky: '#252528,#3d3d42 58%,#66666c', cloud: ['#4c4c51', '#38383c'], far: ['#4a4a4f', '#5c5c61'], mid: ['#36363a', '#45454a'], near: ['#212124', '#2c2c30'], roof: ['#141416', '#0b0b0c'], edge: '#76767c', lamp: '#ffffff', lit: 0.5, bird: '#0b0b0c' },
  };
  // дома: [x, ширина, верх, крыша]. Крыша: 0 — плоская, 1 — уступами со шпилем, 2 — скошенная, 3 — антенна
  const FAR = [[-4, 26, 104, 0], [24, 18, 96, 0], [44, 24, 107, 0], [70, 16, 92, 3], [88, 28, 103, 0], [118, 17, 86, 0], [137, 22, 97, 2], [160, 18, 72, 3], [180, 22, 88, 0], [204, 20, 62, 0], [226, 24, 48, 1], [252, 22, 70, 0], [276, 20, 40, 3], [298, 26, 58, 2], [326, 22, 34, 0], [350, 24, 52, 1], [376, 28, 44, 0]];
  const MID = [[-6, 32, 118, 0], [28, 22, 110, 0], [52, 30, 121, 0], [84, 20, 107, 2], [106, 30, 115, 0], [138, 20, 100, 0], [160, 27, 108, 0], [189, 25, 80, 1], [216, 28, 98, 0], [246, 26, 78, 0], [274, 30, 90, 2], [306, 24, 66, 3], [332, 30, 82, 0], [364, 40, 70, 0]];
  const NEAR = [[-6, 44, 134, 0], [40, 30, 128, 0], [72, 40, 136, 0], [114, 28, 125, 0], [144, 36, 131, 0], [182, 30, 116, 0], [214, 40, 124, 0], [256, 34, 112, 0], [292, 44, 120, 0], [338, 32, 108, 0], [372, 34, 116, 0]];
  const HAT = [() => '', (x, w, y) => `M${x + w * 0.2} ${y}V${y - 6}H${x + w * 0.8}V${y}ZM${x + w * 0.36} ${y - 6}V${y - 12}H${x + w * 0.64}V${y - 6}ZM${x + w / 2 - 0.8} ${y - 12}L${x + w / 2} ${y - 27}L${x + w / 2 + 0.8} ${y - 12}Z`, (x, w, y) => `M${x} ${y}L${x + w} ${y - 9}V${y}Z`, (x, w, y) => `M${x + w * 0.62} ${y}V${y - 15}H${x + w * 0.62 + 1.1}V${y}Z`];
  function street(list, c, lamp, lit, seed, o) {
    const r = dice(seed), panes = [];
    for (const [x, w, y] of list) for (let py = y + 4; py < 134; py += 5.4) for (let px = x + 3.2; px < x + w - 3.4; px += 4.6) if (r() < lit) panes.push(`M${f1(px)} ${f1(py)}h2v2.6h-2Z`);
    return layer('', soft(list.map(([x, w, y, hat]) => `M${x} ${y}H${x + w}V151H${x}Z${HAT[hat](x, w, y)}`).join(''), c) + fill(panes.join(''), lamp, ` opacity="${o}"`));
  }
  PLACE.city = (c, time) => `${light(time, { morning: [208, 40], day: [206, 22], evening: [204, 50], night: [206, 24] })}
      ${clouds([[1, 22, 16, 0.78, 0.6], [0, 134, 8, 0.6, 0.7], [2, 246, 8, 1, 0.7], [0, 336, 26, 0.7, 0.6]], c.cloud)}
      ${street(FAR, c.far, c.lamp, c.lit * 0.5, 5, 0.35)}${street(MID, c.mid, c.lamp, c.lit * 0.8, 17, 0.55)}${street(NEAR, c.near, c.lamp, c.lit, 29, 0.85)}
      ${[[201.5, 41], [288.8, 25], [171.6, 57]].map(([x, y], i) => `<i class="sc-star" style="${at(x, y, `width:3px;height:3px;margin:-1.5px;${late(i * 1.2)}`)}"></i>`).join('')}
      ${layer('', soft('M170 151V137H400V151Z', c.roof) + line('M170 137H402', c.edge, 1.3) + [176, 192, 208, 224, 240, 256, 272, 288, 304, 320, 336, 352, 368, 384].map((x, i) => `<path d="M${x} 138V144M${x + 8} 144V151" stroke="${c.edge}" stroke-width="0.6" opacity="0.3"/>`).join('') + line('M170 144H402', c.edge, 0.6, ' opacity="0.3"')
        + line('M182 137V126M194 137V126M182 134L194 128M182 128L194 134', c.roof[0], 1.3) + soft('M179.5 126V112H196.5V126Z', c.near) + fill('M178 112.4L188 104L198 112.4Z', c.roof[0]) + line('M179.6 116.6H196.4M179.6 121.6H196.4', c.edge, 0.7, ' opacity="0.55"'))}`;

  // гряда облаков: круги разного размера одной фигурой, снизу сплошная
  const puffs = (list, c) => soft(list.map(([x, y, r]) => `M${x - r} ${y}a${r} ${r} 0 1 1 ${2 * r} 0V156H${x - r}Z`).join(''), c);
  PLACE.air = (c, time) => `${light(time, { morning: [206, 45], day: [210, 22], evening: [204, 70], night: [212, 20] })}
      ${clouds([[2, 20, 26, 1.1, 0.7], [1, 118, 60, 0.7, 0.75], [0, 206, 14, 0.8, 0.85], [2, 330, 40, 1.2, 0.8]], c.cloud)}
      ${clouds([[0, 60, 92, 0.6, 0.55], [1, 190, 96, 0.9, 0.7], [0, 316, 84, 0.8, 0.7]], c.cloud).replace('sc-clouds', 'sc-clouds near')}
      ${layer('', puffs([[-6, 150, 15], [18, 147, 16], [46, 150, 15], [73, 146, 18], [104, 146, 18], [134, 140, 22], [168, 135, 24], [205, 128, 26], [241, 133, 22], [273, 124, 27], [312, 131, 24], [347, 121, 28], [389, 127, 28]], c.bed2))}`;

  // шар: четыре пары полос, тень справа и блик слева; корзинка пустая — кошку сажает в неё app.js
  const BALLOON = ['M60 2C27 2 5 26 5 57C5 86 36 100 47 122H73C84 100 115 86 115 57C115 26 93 2 60 2Z', 'M60 2C36 2 22 26 22 57C22 86 43 102 50.5 122H69.5C77 102 98 86 98 57C98 26 84 2 60 2Z', 'M60 2C46 2 38 26 38 57C38 86 50 104 54 122H66C70 104 82 86 82 57C82 26 74 2 60 2Z', 'M60 2C55 2 52 26 52 57C52 86 57 104 58 122H62C63 104 68 86 68 57C68 26 65 2 60 2Z'];
  function balloon(time) {
    const c = colorsOf('air', time), [wood, low, rim, dark] = c.basket;
    return `<svg class="craft-ball" viewBox="0 0 120 200" aria-hidden="true">${line('M48 126L35 163M72 126L85 163M55 127L51 163M65 127L69 163', time === 'night' ? '#a9a3cf' : dark, 1.3, ' opacity="0.8"')}
      ${BALLOON.map((d, i) => fill(d, c.ball[i])).join('')}
      ${fill('M60 2C93 2 115 26 115 57C115 86 84 100 73 122H64C78 96 100 84 100 54C100 28 84 8 60 2Z', '#3b2a78', ' opacity="0.1"')}${fill('M17 58C15 38 26 20 42 13C31 25 25 40 26 60C27 72 18 70 17 58Z', '#ffffff', ' opacity="0.42"')}
      ${fill('M46 121H74L76.5 128.5Q73 131.5 69.8 128.6Q66.6 131.8 63.2 128.8Q60 131.8 56.8 128.8Q53.4 131.8 50.2 128.6Q47 131.5 43.5 128.5Z', c.ball[2])}${line('M46.5 121.6H73.5', '#ffffff', 1.6, ' opacity="0.8"')}
      ${oval(60, 163.5, 27, 4, dark)}${soft('M33 164H87L83.6 191Q83 197 77 197H43Q37 197 36.4 191Z', [wood, low])}
      ${line('M34.4 173Q60 177.5 85.6 173M35.4 181Q60 185.6 84.6 181M36.4 189Q60 193.4 83.6 189', rim, 1.7, ' opacity="0.75"')}${line('M43 167L45.4 195M51.6 168L52.8 196M60 168.4V196.4M68.4 168L67.2 196M77 167L74.6 195', dark, 1.1, ' opacity="0.3"')}
      ${line('M33.4 164.4Q60 168.6 86.6 164.4', rim, 5)}${line('M33.4 163.4Q60 167.4 86.6 163.4', '#ffffff', 1.1, ' opacity="0.45"')}</svg>`;
  }

  // Особые карточки вместо пейзажа: party — новый клиент (голубой праздник: лучи, гирлянда, конфетти, облачко под лапами),
  // alert — клиент отменил (красная тревога: круги, тучи, молнии). mood — цвет вокруг карточки.
  const CHIP = 'M0 2.4L8 1L9 6.4L1 7.8Z', SPARK = 'M5 0C5.6 3.2 6.8 4.4 10 5C6.8 5.6 5.6 6.8 5 10C4.4 6.8 3.2 5.6 0 5C3.2 4.4 4.4 3.2 5 0Z';
  const JOYS = [['#ffffff', '#8e8e94', '#d5d5da', '#5b5b61'], ['#ffffff', '#ffc4dc', '#fff0b3', '#d6ccff', '#ffffff', '#ffb3cf']];
  const joy = () => [...JOYS[mono ? 0 : 1]];
  const spark = (x, y, s, d) => `<svg class="sp-spark" viewBox="0 0 10 10" style="${at(x, y, `width:${s}%;animation-delay:-${d}s;`)}"><path d="${SPARK}" fill="#fff6c9"/></svg>`;
  // гирлянда: одна лента дугой, к ней в ряд пришиты флажки. Верх каждого повторяет изгиб ленты и не двигается,
  // кончик смотрит вниз; ветер пробегает по всем по очереди и качает только кончики
  const HEART = 'M0 8.8C-4.4 6 -3.5 3.1 -1.5 3.4C-0.7 3.5 -0.2 4 0 4.6C0.2 4 0.7 3.5 1.5 3.4C3.5 3.1 4.4 6 0 8.8Z', STAR = 'M0 2.6L1 4.8L3.3 5L1.6 6.5L2.1 8.8L0 7.6L-2.1 8.8L-1.6 6.5L-3.3 5L-1 4.8Z';
  const FLAGS = () => (mono ? [['#ffffff', '#111113'], ['#1a1a1d', '#ffffff'], ['#b9b9bf', '#111113'], ['#ffffff', '#111113'], ['#3a3a3f', '#ffffff']] : [['#ff9cc2', '#fff'], ['#fff3c4', '#ffb52e'], ['#b9a8ff', '#fff'], ['#ffffff', '#ff7fae'], ['#8fe3d6', '#fff']]);
  const swag = (x0, x1, y0, y1, sag, n, from) => {
    const y = (x) => { const t = (x - x0) / (x1 - x0); return y0 + (y1 - y0) * t + 4 * sag * t * (1 - t); }, step = (x1 - x0) / n, half = step / 2 - 0.9;
    const flag = (i) => { const x = x0 + step * (i + 0.5), top = y(x), l = f1(y(x - half) - top), r = f1(y(x + half) - top), all = FLAGS(), [cloth, mark] = all[(i + from) % all.length];
      return `<g transform="translate(${f1(x)} ${f1(top)})"><g class="sp-flag" style="animation-delay:-${f1(6 - (i + from) * 0.24)}s">${fill(`M${-half} ${l}Q0 ${f1(-(l + r) / 2)} ${half} ${r}L1.6 14.4Q0 16.6 -1.6 14.4Z`, cloth)}
        ${fill(`M0 0L${half} ${r}L1.6 14.4Q0.9 15.5 0 15.5Z`, '#3b2a78', ' opacity="0.06"')}${(i + from) % 3 === 2 ? dot(0, 5.8, 1.8, mark) : fill((i + from) % 3 || mono ? STAR : HEART, mark)}</g></g>`; };
    const tape = `M${x0} ${y0}Q${(x0 + x1) / 2} ${(y0 + y1) / 2 + 2 * sag} ${x1} ${y1}`;
    return Array.from({ length: n }, (_, i) => flag(i)).join('') + line(tape, '#2a5fa8', 3.4, ' opacity="0.16" transform="translate(0 0.9)"') + line(tape, '#ffffff', 3);
  };
  // бантик там, где лента приколота
  const bow = (x, y) => `<g transform="translate(${x} ${y})">${fill('M0 0C-3 -5 -10 -5.4 -9.4 0C-10 5 -3 4.6 0 0ZM0 0C3 -5 10 -5.4 9.4 0C10 5 3 4.6 0 0Z', '#ff8fbb')}${fill('M-0.6 0.6L-5 8.6L-1.8 7.6L0 3L1.8 7.6L5 8.6L0.6 0.6Z', '#ff78ab')}${dot(0, 0, 2.1, '#ffd0e2')}</g>`;
  const bolt = (x, y, s, d) => `<svg class="sp-bolt" viewBox="0 0 20 34" style="${at(x, y, `width:${s}%;animation-delay:-${d}s;`)}"><path d="M12 1L2 19H9L6 33L18 13H11L15 1Z" fill="#ffe27a" stroke="#ffe27a" stroke-width="1.6" stroke-linejoin="round"/></svg>`;
  const SPECIAL = {
    party: {
      back: () => (mono ? '#1b1b1e, #434348 50%, #8f8f96' : '#2388ea, #4fb2fb 50%, #a8e2ff'),
      behind: () => `<i class="sp-rays" style="${at(300, 80)}"></i>${clouds([[1, 20, 60, 1, 0.35], [0, 150, 40, 0.8, 0.3], [2, 330, 46, 1.2, 0.5]], ['#ffffff', '#e4f5ff'])}
        ${layer('sp-flags', swag(200, 410, 5, 4, 8, 10, 10))}
        ${layer('', soft('M178 150C176 137 190 130 202 133C205 122 224 119 233 128C243 117 266 118 272 128C282 118 304 119 310 129C320 119 342 120 346 131C358 124 374 128 376 137C390 134 404 140 404 150Z', mono ? ['#f2f2f4', '#9a9aa0'] : ['#ffffff', '#d3edff']))}
        ${spark(206, 52, 3.4, 0.4)}${spark(170, 116, 2.6, 1.3)}${spark(20, 132, 2.6, 2.1)}${falling(10, joy(), CHIP, 2.1)}`,
      // левая дуга — поверх дымки, что под буквами: иначе флажки тускнеют
      front: () => layer('sp-flags', swag(-10, 200, 4, 5, 8, 10, 0) + bow(200, 5.6)) + falling(7, joy().reverse(), mono ? CHIP : PETAL, 2.4),
      mood: { light: ['#d2ecff', '#a5d9ff', '#bfeaf9', '#b9dcff', '#d5e6ff'], dark: ['#0c2440', '#134a80', '#124f66', '#1a4078', '#1b3a70'] },
    },
    alert: {
      back: () => '#a80f2b, #dc2338 50%, #ff6b57',
      behind: () => `${[0, 1.1, 2.2].map((d) => `<i class="sp-ring" style="${at(300, 84, `animation-delay:-${d}s;`)}"></i>`).join('')}${clouds([[0, 14, 6, 0.9, 0.85], [1, 116, 0, 0.8, 0.7], [0, 214, 4, 0.8, 0.9], [2, 318, 12, 1, 0.8]], ['#b3163a', '#8d0d2c'])}${bolt(196, 14, 4.6, 0)}${bolt(176, 96, 3.2, 1.7)}`,
      front: () => '',
      mood: { light: ['#ffdcd9', '#ffb0aa', '#ffc7b2', '#ffbcc4', '#ffcdbd'], dark: ['#380d17', '#74182a', '#6b2a20', '#5e1530', '#6a1c26'] },
    },
  };

  const begin = () => `<span class="sc-in" style="--t:-${(Date.now() / 1000 % 5000).toFixed(1)}s">`;
  const sky = (c) => { const [a, b, d] = c.sky.split(','); return `background:linear-gradient(${a}, ${b}, ${d})`; };

  // тревога красная и в чёрном оформлении
  const ready = (svg, name) => (mono && name !== 'alert' ? gray(svg) : svg);
  const colorsOf = (name, time) => (mono ? MONO : C)[name][time];

  function html(name, time) {
    const special = SPECIAL[name];
    if (special) return ready(`<span class="sc" style="background:linear-gradient(100deg, ${special.back()})" aria-hidden="true">${begin()}${special.behind()}</span><i class="sc-haze"></i></span>`, name);
    const c = colorsOf(name, time);
    return ready(`<span class="sc" style="${sky(c)}" aria-hidden="true">${begin()}${PLACE[name](c, time)}${time === 'night' ? '' : flock(c.bird)}</span><i class="sc-haze"></i></span>`);
  }
  // поверх кошки: трава у лап, цветы, светлячки, бабочки, лепестки
  const front = (name, time) => ready(over(name, time), name);
  function over(name, time) {
    if (SPECIAL[name]) return `<span class="sc" aria-hidden="true">${begin()}${SPECIAL[name].front()}</span></span>`;
    if (name === 'city') return '';
    const c = colorsOf(name, time), night = time === 'night';
    if (name === 'air') return `<span class="sc" aria-hidden="true">${begin()}${[0, 1].map((k) => [[214, 126, 0], [236, 134, 1], [262, 136, 0], [288, 133, 1], [306, 125, 0]].map(([x, y, i]) => `<i class="air-puff ${k ? 'b' : 'a'}" style="${at(x + k * 34, y, `--x:${(x - 260) / 2}px;background:${c.bed[i]};`)}"></i>`).join('')).join('')}
      ${layer('', puffs([[176, 156, 13], [195, 150, 15], [220, 148, 14], [244, 150, 17], [271, 146, 14], [296, 149, 18], [325, 145, 14], [350, 149, 17], [377, 145, 15], [402, 147, 17]], c.bed))}${night ? '' : falling(4, mono ? ['#ffffff', '#c9c9ce'] : [c.ball[0], c.ball[2], '#ffffff'], PETAL)}</span></span>`;
    const grass = name === 'forest' ? '' : layer('sc-grass', blades(186, 400, 151, name === 'lake' ? 11 : 9, c.front, 5))
      + (name === 'lake' || mono ? '' : layer('', flowers([[240, 138, 1], [254, 142, 0.8], [292, 141, 0.9], [330, 139, 1], [344, 143, 0.8], [388, 136, 1]], c.petal, c.front)));
    const air = night ? flies() : name === 'forest' ? falling(5, [c.leaf, c.rim, c.dark], LEAF) : name === 'hills' ? falling(6, c.petal, PETAL) : time === 'evening' || mono ? '' : moth(178, 118, 0, '#fff') + moth(226, 112, 7, '#ffe08a');
    return `<span class="sc" aria-hidden="true">${begin()}${grass}${air}</span></span>`;
  }

  // Цвет вокруг карточки — оттенки самого пейзажа: небо, земля, вода или листва. Меняем только яркость:
  // пастель для светлого вида, глубокий тон для тёмного. Первый цвет — верх экрана, им же красим шапку Telegram.
  const FROM = {
    lake: (c) => [c.hill[0], c.lit[0], c.left[0]], sea: (c) => [c.hill[0], c.sea[0], c.sea[2]],
    forest: (c, time) => [c.leaf, time === 'day' ? c.mark : c.rim, time === 'evening' ? c.twig : c.dark], hills: (c) => [c.hill[0], c.near[0], c.mid[0]], air: (c) => c.tint,
  };
  const tone = (hex, light, sat) => {
    const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255), hi = Math.max(r, g, b), d = hi - Math.min(r, g, b);
    const hue = d ? (hi === r ? (g - b) / d + 6 : hi === g ? (b - r) / d + 2 : (r - g) / d + 4) % 6 : 0, a = sat * Math.min(light, 1 - light);
    return '#' + [0, 8, 4].map((n) => { const k = (n + hue * 2) % 12; return Math.round(255 * (light - a * Math.max(-1, Math.min(k - 3, 9 - k, 1)))).toString(16).padStart(2, '0'); }).join('');
  };
  const GRAYS = { light: ['#e6e6e9', '#c9c9ce', '#d6d6da', '#cfcfd4', '#dcdce0'], dark: ['#1d1d20', '#4d4d53', '#3f3f44', '#48484e', '#38383d'] };
  const mood = (name, time, scheme) => {
    if (mono && name !== 'alert') return GRAYS[scheme];
    if (SPECIAL[name]) return SPECIAL[name].mood[scheme];
    if (!C[name]) name = 'lake';   // на экране ещё ночной город, а кошку уже сменили на белую: он есть только чёрно-белым
    const c = C[name][time], [sky, haze, low] = c.sky.split(',').map((x) => x.slice(0, 7)), dawn = time === 'morning';
    let [one, two, three] = FROM[name](c, time);
    if (dawn) [two, three] = [haze, low];   // утром всё в персиковой дымке: зелень и вода рядом с ней дают грязь
    if (scheme === 'light') return [tone(sky, 0.9, 0.73), tone(sky, 0.81, 0.74), tone(one, 0.82, 0.64), tone(two, dawn ? 0.87 : 0.82, dawn ? 0.8 : 0.6), tone(three, dawn ? 0.88 : 0.84, dawn ? 0.8 : 0.6)];
    // в темноте персик и роза темнеют в бурый — берём их тише, а вечером верх сиреневый, как дальний берег
    if (dawn) return [tone(sky, 0.13, 0.26), tone(sky, 0.28, 0.32), tone(low, 0.24, 0.3), tone(haze, 0.23, 0.28), tone(sky, 0.24, 0.28)];
    if (time === 'evening') return [tone(three, 0.14, 0.34), tone(three, 0.28, 0.38), tone(one, 0.24, 0.36), tone(sky, 0.27, 0.36), tone(three, 0.25, 0.36)];
    return [tone(sky, 0.13, 0.5), tone(sky, 0.25, 0.55), tone(one, 0.21, 0.42), tone(two, 0.21, 0.42), tone(three, 0.21, 0.42)];
  };

  window.ZScene = { part, scene, html, front, mood, balloon, mono: (on) => { mono = on; }, SCENES, PARTS: ['morning', 'day', 'evening', 'night'] };
})();
