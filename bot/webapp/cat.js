/* Дымчатая кошка — талисман. Рисунок свой, движение — в app.css (.cw). Используют виджет в приложении и аватарка. */
(() => {
  'use strict';
  const O = '#0f1114';
  const line = (w = 6) => `stroke="${O}" stroke-width="${w}" stroke-linejoin="round" stroke-linecap="round"`;
  const TAIL = 'M164 226 C208 232 223 212 215 194 C209 180 211 168 221 162';
  const EAR = 'M46 98 C38 70 38 38 48 16 C70 26 90 42 102 62 Z';
  const EAR_IN = 'M55 74 C51 56 52 42 56 32 C68 39 78 48 86 59 Z';
  const EYE = 'M110 139 C115 113 104 87 82 87 C65 87 54 98 56 112 C59 130 84 143 110 139 Z';
  const HEAD = 'M43 112 C42 74 76 50 120 50 C164 50 198 74 197 112 C197 148 164 172 120 172 C76 172 43 148 43 112 Z';
  const mirror = (html) => `<g transform="matrix(-1 0 0 1 240 0)">${html}</g>`;

  const defs = `<defs>
    <linearGradient id="c-fur" gradientUnits="userSpaceOnUse" x1="0" y1="20" x2="0" y2="172"><stop offset="0" stop-color="#a6aab1"/><stop offset="1" stop-color="#666b74"/></linearGradient>
    <linearGradient id="c-body" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#6f747d"/><stop offset="1" stop-color="#8b9098"/></linearGradient>
    <linearGradient id="c-white" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#d9dde2"/></linearGradient>
    <linearGradient id="c-eye" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1d7f9d"/><stop offset="0.5" stop-color="#2fa9ad"/><stop offset="1" stop-color="#6fe0c4"/></linearGradient>
  </defs>`;
  const pupil = (x) => `<rect x="${x - 8}" y="96" width="16" height="33" rx="8" fill="${O}"/><circle cx="${x + 5}" cy="105" r="5.2" fill="#fff"/><circle cx="${x - 3}" cy="121" r="2" fill="#fff" opacity="0.7"/>`;
  const lid = `<path d="${EYE}" fill="url(#c-eye)" ${line(6.5)}/>`;
  // уши и голова — одно целое: сначала контуры, поверх них заливка
  const ears = (inside) => ['l', 'r'].map((side) => { const g = `<g class="c-ear ${side}">${inside}</g>`; return side === 'l' ? g : mirror(g); }).join('');

  // спит, когда записей нет
  const cat = (sleep = false) => `<svg class="cat" viewBox="16 9 220 234" aria-hidden="true">${defs}
    <g class="c-tail" fill="none" stroke-linecap="round"><path d="${TAIL}" stroke="${O}" stroke-width="29"/><path d="${TAIL}" stroke="#7f848d" stroke-width="17"/><path d="M212 180 C211 172 215 166 221 162" stroke="#eef0f3" stroke-width="17"/></g>
    <path d="M68 240 C62 200 84 158 120 158 C156 158 178 200 172 240 Z" fill="url(#c-body)" ${line()}/>
    <path d="M95 168 C96 196 106 216 120 224 C134 216 144 196 145 168 Z" fill="url(#c-white)"/>
    <g class="c-head">
      ${ears(`<path d="${EAR}" fill="none" ${line(11)}/>`)}<path d="${HEAD}" fill="none" ${line(11)}/>
      ${ears(`<path d="${EAR}" fill="url(#c-fur)"/><path d="${EAR_IN}" fill="#4a4e56"/>`)}<path d="${HEAD}" fill="url(#c-fur)"/>
      <path d="M120 126 C114 104 104 88 92 73 C103 76 114 71 120 57 C126 71 137 76 148 73 C136 88 126 104 120 126 Z" fill="url(#c-white)"/>
      <path d="M120 137 C101 137 82 145 84 156 C87 165 104 169 120 169 C136 169 153 165 156 156 C158 145 139 137 120 137 Z" fill="url(#c-white)"/>
      ${sleep ? `<path d="M58 112 Q80 131 105 121 M135 121 Q160 131 182 112" fill="none" ${line(7)}/>`
        : `<g class="c-eye">${lid}${pupil(87)}</g><g class="c-eye">${mirror(lid)}${pupil(153)}</g>`}
      <path d="M112 141 H128 Q131 141 129 144 L122 150 Q120 152 118 150 L111 144 Q109 141 112 141 Z" fill="#e79aa6" ${line(3)}/>
      <path d="M120 151 V155 M105 154 Q112 163 120 155 Q128 163 135 154" fill="none" ${line(4)}/>
      <path d="M50 142 L24 137 M53 152 L28 158 M190 142 L213 137 M187 152 L208 156" fill="none" stroke="#f2f4f7" stroke-width="3" stroke-linecap="round"/>
    </g>
    <path d="M88 181 Q120 197 152 181" fill="none" stroke="${O}" stroke-width="13" stroke-linecap="round"/>
    <g class="c-tag"><rect x="104" y="184" width="32" height="30" rx="8" fill="#f7f9fb" ${line(5)}/><path d="M112 199 L118 205 L129 193" fill="none" ${line(5)}/></g>
    <path d="M74 240 C72 224 82 217 94 217 C106 217 114 224 112 240 Z M128 240 C126 224 134 217 146 217 C158 217 168 224 166 240 Z" fill="url(#c-white)" ${line()}/>
  </svg>`;

  // узор на фоне: кошки с выгнутой спиной, мордочки, лапки (каждая фигура — в поле 52×52)
  const SHAPES = {
    arch: '<path d="M6 47 C4 32 4 13 19 12 C22 12 24 12.5 25.5 14 C23.5 19 23 24 24 29 C25.5 35 30 38.5 36 39.5 V47 H30.5 L30 41 C25 38 18 37 12.5 39 L12 47 Z"/><path d="M8 25 C2 20 2 11 8 4" fill="none" stroke="currentColor" stroke-width="4.2" stroke-linecap="round"/><path fill-rule="evenodd" d="M27 28 C26 20 27 13 29 8 L35 14 H42 L48 8 C50 13 51 20 50 28 C49 34 44 37 38.5 37 C33 37 28 34 27 28 Z M33 22 a2.2 3.6 0 1 0 0.01 0 Z M44 22 a2.2 3.6 0 1 0 0.01 0 Z"/>',
    face: '<path fill-rule="evenodd" d="M4 34 C2 20 3 8 6 3 C12 6 17 10 20 13 C24 12 28 12 32 13 C35 10 40 6 46 3 C49 8 50 20 48 34 C46 44 36 49 26 49 C16 49 6 44 4 34 Z M16 23 a4 6 0 1 0 0.01 0 Z M36 23 a4 6 0 1 0 0.01 0 Z"/>',
    paw: '<ellipse cx="26" cy="35" rx="13" ry="11"/><ellipse cx="8" cy="22" rx="5" ry="7"/><ellipse cx="19" cy="11" rx="5" ry="7.5"/><ellipse cx="33" cy="11" rx="5" ry="7.5"/><ellipse cx="44" cy="22" rx="5" ry="7"/>',
  };

  window.ZCat = { cat, SHAPES };
})();
