/* Кошка в шляпе — талисман. Рисунок свой, движение — в app.css (.cw). Используют виджет в приложении и аватарка. */
(() => {
  'use strict';
  const O = '#0d0f12';
  const line = (w = 6) => `stroke="${O}" stroke-width="${w}" stroke-linejoin="round" stroke-linecap="round"`;
  const TAIL = 'M170 228 C212 230 228 200 217 174 C211 160 198 158 192 166';
  const EAR = 'M42 118 C34 98 34 79 41 66 C56 73 68 88 73 104 C61 107 50 112 42 118 Z';
  const EAR_IN = 'M47 104 C43 94 43 85 46 79 C54 84 60 91 64 99 C58 100 52 102 47 104 Z';

  const defs = `<defs>
    <linearGradient id="c-fur" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#4b525c"/><stop offset="1" stop-color="#2a2e35"/></linearGradient>
    <linearGradient id="c-hat" x1="0.1" y1="0" x2="0.9" y2="1"><stop offset="0" stop-color="#8a929d"/><stop offset="0.5" stop-color="#565d68"/><stop offset="1" stop-color="#31363e"/></linearGradient>
    <linearGradient id="c-brim" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#656d78"/><stop offset="1" stop-color="#383d46"/></linearGradient>
    <linearGradient id="c-band" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#b9c0c9"/><stop offset="0.5" stop-color="#fff"/><stop offset="1" stop-color="#aeb6c0"/></linearGradient>
    <radialGradient id="c-eye" cx="0.5" cy="0.72" r="0.75"><stop offset="0" stop-color="#a5f3e4"/><stop offset="0.55" stop-color="#3cc4ba"/><stop offset="1" stop-color="#14807f"/></radialGradient>
  </defs>`;
  const HAT = 'M74 108 C78 84 88 52 112 32 C126 20 146 10 164 12 C172 13 172 20 165 23 C152 28 148 36 152 48 C158 66 164 88 167 108 C140 118 100 118 74 108 Z';
  const eye = (x) => `<g class="c-eye"><ellipse cx="${x}" cy="150" rx="17" ry="18.5" fill="url(#c-eye)" ${line(5)}/><ellipse cx="${x}" cy="151" rx="6.5" ry="13" fill="${O}"/><circle cx="${x + 5}" cy="143" r="4.6" fill="#fff"/><circle cx="${x - 5}" cy="158" r="2.2" fill="#fff" opacity="0.85"/></g>`;
  const ear = (side) => `<g ${side === 'r' ? 'transform="matrix(-1 0 0 1 240 0)"' : ''}><g class="c-ear ${side}"><path d="${EAR}" fill="url(#c-fur)" ${line()}/><path d="${EAR_IN}" fill="#aab2bd"/></g></g>`;

  // спит, когда записей нет
  const cat = (sleep = false) => `<svg class="cat" viewBox="8 2 228 241" aria-hidden="true">${defs}
    <g class="c-tail" fill="none" stroke-linecap="round"><path d="${TAIL}" stroke="${O}" stroke-width="28"/><path d="${TAIL}" stroke="#3b414a" stroke-width="16"/></g>
    <path d="M66 240 C62 206 82 184 120 184 C158 184 178 206 174 240 Z" fill="url(#c-fur)" ${line()}/>
    <path d="M100 240 C98 214 106 200 120 200 C134 200 142 214 140 240 Z" fill="#707985"/>
    <g class="c-head">
      <path d="M46 150 C44 112 78 96 120 96 C162 96 196 112 194 150 C193 184 160 202 120 202 C80 202 47 184 46 150 Z" fill="url(#c-fur)" ${line()}/>
      <path d="M120 163 C104 163 88 172 90 184 C93 195 108 198 120 198 C132 198 147 195 150 184 C152 172 136 163 120 163 Z" fill="#8b94a0"/>
      ${sleep ? `<path d="M66 152 Q83 166 100 152 M140 152 Q157 166 174 152" fill="none" ${line(6)}/>` : eye(84) + eye(156)}
      <path d="M112 168 H128 Q130 168 129 170 L122 177 Q120 179 118 177 L111 170 Q110 168 112 168 Z" fill="#f2a7b0" ${line(3)}/>
      <path d="M120 178 V182 M106 182 Q113 191 120 182 Q127 191 134 182" fill="none" ${line(4)}/>
      <path d="M58 170 L30 164 M58 179 L32 184 M182 170 L210 164 M182 179 L208 184" fill="none" stroke="#e9edf2" stroke-width="3" stroke-linecap="round" opacity="0.9"/>
      <path class="c-halo" d="${HAT}" fill="none" stroke="#c9d1da" stroke-opacity="0.55" stroke-width="10" stroke-linejoin="round"/>
      <path d="M22 112 C22 96 66 88 120 88 C174 88 218 96 218 112 C218 126 174 132 120 132 C66 132 22 126 22 112 Z" fill="url(#c-brim)" ${line()}/>
      <path d="${HAT}" fill="url(#c-hat)" ${line()}/>
      <path d="M96 84 C100 66 108 50 120 40" fill="none" stroke="#fff" stroke-width="6" stroke-linecap="round" opacity="0.35"/>
      <path d="M78 92 C104 101 138 101 164 92 L167.5 109 C140 119 100 119 74 109 Z" fill="url(#c-band)" ${line(5)}/>
      <rect x="100" y="85" width="40" height="36" rx="9" fill="#f7f9fb" ${line(5)}/>
      <path d="M110 103 L117 110 L130 96" fill="none" ${line(6)}/>
      ${ear('l')}${ear('r')}
    </g>
    <path d="M78 240 C76 222 86 214 97 214 C108 214 116 222 114 240 Z M126 240 C124 222 132 214 143 214 C154 214 164 222 162 240 Z" fill="#8b94a0" ${line()}/>
  </svg>`;

  // узор на фоне: мордочки, лапки, шляпы, луны (каждая фигура — в поле 52×52)
  const SHAPES = {
    face: '<path d="M4 34 C2 20 3 8 6 3 C12 6 17 10 20 13 C24 12 28 12 32 13 C35 10 40 6 46 3 C49 8 50 20 48 34 C46 44 36 49 26 49 C16 49 6 44 4 34 Z"/>',
    paw: '<ellipse cx="26" cy="35" rx="13" ry="11"/><ellipse cx="8" cy="22" rx="5" ry="7"/><ellipse cx="19" cy="11" rx="5" ry="7.5"/><ellipse cx="33" cy="11" rx="5" ry="7.5"/><ellipse cx="44" cy="22" rx="5" ry="7"/>',
    hat: '<path d="M2 42 C10 38 14 38 16 36 C18 24 24 12 38 6 C42 5 42 9 38 11 C34 14 35 20 37 36 C40 38 44 38 50 42 C44 47 8 47 2 42 Z"/>',
    moon: '<path d="M36 4 C20 4 8 14 8 27 C8 40 20 49 34 47 C24 42 19 35 19 26 C19 16 26 8 36 4 Z"/>',
  };

  window.ZCat = { cat, SHAPES };
})();
