/* Живой пейзаж виджета. Небо, облака, земля и трава — свои картины слоями (папка scene),
   остальное — птицы, лодка, звёзды, блики — рисуется здесь, движение — в app.css (.sc-*). */
(() => {
  'use strict';
  const SCENES = ['meadow', 'sea'];
  const V = (document.currentScript && document.currentScript.src.split('?')[1]) || '';
  const url = (name) => `/static/scene/${name}.webp${V ? '?' + V : ''}`;

  // утро 5–11, день 11–17, вечер 17–22, ночь 22–5
  const part = (min) => (min < 300 || min >= 1320 ? 'night' : min < 660 ? 'morning' : min < 1020 ? 'day' : 'evening');
  // каждый день — другой пейзаж
  const scene = (iso) => SCENES[Math.floor(Date.parse(iso + 'T00:00:00Z') / 864e5) % SCENES.length];

  // одинаковая «случайность» при каждой перерисовке: звёзды и блики не прыгают
  const dice = (seed) => () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
  const many = (n, seed, make) => { const r = dice(seed); return Array.from({ length: n }, () => make(r)).join(''); };
  const at = (x, y, more = '') => `left:${x.toFixed(1)}%;top:${y.toFixed(1)}%;${more}`;
  const late = (s) => `animation-delay:calc(var(--t) - ${s.toFixed(1)}s);`;

  const layer = (cls, name) => `<i class="sc-l ${cls}" style="background-image:url(${url(name)})"></i>`;
  const BIRD = 'M0 5Q5 -1.5 10 4.5Q15 -1.5 20 5Q15 1.5 10 6Q5 1.5 0 5Z';
  const flock = () => `<span class="sc-birds">${[[0, 9, 1], [15, 3, 0.8], [27, 13, 0.9], [42, 6, 0.7], [54, 17, 0.75]].map(([x, y, k], i) =>
    `<svg viewBox="0 -4 20 14" style="left:${x}px;top:${y}px;width:${(12 * k).toFixed(1)}px"><path d="${BIRD}" style="animation-delay:${-i * 0.23}s"/></svg>`).join('')}</span>`;
  const boat = () => '<svg class="sc-boat" viewBox="0 0 30 30"><path class="b-sail" d="M14 2V20H3C7 15 12 9 14 2Z"/><path class="b-sail two" d="M16 5C20 10 23 15 25 20H16Z"/><path class="b-hull" d="M2 22H28L24 28H7Z"/></svg>';
  const stars = () => many(34, 77, (r) => { const s = 0.9 + r() * 1.2; return `<i class="sc-star" style="${at(r() * 100, r() * 52, `width:${s.toFixed(1)}px;height:${s.toFixed(1)}px;${late(r() * 6)}`)}"></i>`; }) + '<i class="sc-meteor"></i>';
  const flies = () => many(9, 41, (r) => `<i class="sc-fly" style="${at(4 + r() * 57, 68 + r() * 26, late(r() * 16))}"></i>`);
  const butterfly = (x, y, d) => `<span class="sc-moth" style="${at(x, y, late(d))}"><svg viewBox="0 0 20 16"><path d="M10 8C6 0 0 1 1 6C2 10 7 10 10 8C7 11 5 15 8 15C10 15 10 11 10 8Z"/><path d="M10 8C14 0 20 1 19 6C18 10 13 10 10 8C13 11 15 15 12 15C10 15 10 11 10 8Z"/></svg></span>`;
  // блики: на море — слева, на озере — справа; на закате и ночью больше под солнцем и луной
  const glints = (name, time) => many(name === 'sea' ? 20 : 11, 19, (r) => {
    const sun = { morning: 36, evening: 36, night: 60 }[time];
    const x = name === 'sea' ? (sun === 36 && r() < 0.6 ? 30 + r() * 13 : 3 + r() * 43) : 44 + r() * 54, y = name === 'sea' ? 64 + r() * 21 : 66.3 + r() * 3.4;
    return `<i class="sc-glint" style="${at(x, y, `width:${(4 + r() * 9).toFixed(1)}px;${late(r() * 5)}`)}"></i>`;
  });

  function html(name, time) {
    const day = time !== 'night', pic = `${name}-${time}`;
    return `<span class="sc" aria-hidden="true"><span class="sc-in" style="--t:-${(Date.now() / 1000 % 5000).toFixed(1)}s">
        ${layer('sc-sky', pic + '-sky')}${day ? '' : stars()}${time === 'day' ? '' : '<i class="sc-glow"></i>'}
        <span class="sc-air"><span class="sc-l sc-hole">${layer('sc-clouds', pic + '-clouds')}</span></span>${day ? flock() : ''}
        ${layer('sc-land', pic + '-land')}${name === 'sea' ? '<i class="sc-beam"></i>' + boat() : ''}${glints(name, time)}
        ${time === 'morning' ? '<i class="sc-mist"></i><i class="sc-mist two"></i>' : ''}</span></span>`;
  }
  // поверх кошки: трава, светлячки, бабочки
  function front(name, time) {
    const grass = url(`meadow-${time}-front`);
    return `<span class="sc" aria-hidden="true"><span class="sc-in" style="--t:-${(Date.now() / 1000 % 5000).toFixed(1)}s">
        <i class="sc-l sc-grass back" style="background-image:url(${grass})"></i><i class="sc-l sc-grass" style="background-image:url(${grass})"></i>
        ${time === 'night' ? flies() : time === 'evening' ? '' : (name === 'sea' ? butterfly(43, 84, 0) + butterfly(55, 83, 7) : butterfly(38, 74, 0) + butterfly(52, 82, 7))}</span></span>`;
  }

  window.ZScene = { part, scene, html, front, SCENES, PARTS: ['morning', 'day', 'evening', 'night'] };
})();
