import numpy as np
from brush import *
W, H = 1200, 600

# общие тона суток: чем подкрасить всё и насколько, яркость, цвет дымки вдали
P = {
 'morning': dict(haze='#f0d3c4', tint='#ffd9a0', k=.16, v=1.0, water=[(0, '#ffdcb0'), (.35, '#d8c9d8'), (1, '#7fa6cf')], foam='#fff3e2',
    grass=['#4f7f45', '#86ad55', '#c6cf72', '#efdc8e'], dark='#2f5a45', hills=['#a9a8cc', '#8b9cc0', '#7f9f9a'], chalk=['#a89fb4', '#e6cfc4', '#fff1dc'], rust='#b98766', bush=['#2c5641', '#4d7d46', '#a9b95e'], flowers=['#ffffff', '#ffd2dc', '#fff0a8']),
 'day': dict(haze='#bfd8ee', tint='#ffffff', k=0, v=1.0, water=[(0, '#9fc6e8'), (.4, '#6fa5d8'), (1, '#4584b8')], foam='#ffffff',
    grass=['#4c8138', '#79ab45', '#a5c95a', '#d5dd7e'], dark='#2b5a36', hills=['#8fb2d8', '#6f9bc6', '#6d9f86'], chalk=['#8fa3bb', '#d3dbe2', '#ffffff'], rust='#a97a52', bush=['#214a30', '#3f7637', '#7fa843'], flowers=['#ffffff', '#ffe25c', '#f5a3c0']),
 'evening': dict(haze='#e88a72', tint='#ff8a55', k=.20, v=.80, water=[(0, '#ffc277'), (.3, '#e5837a'), (1, '#5c4c8c')], foam='#ffe0b8',
    grass=['#3c5038', '#6e7238', '#b58d45', '#f0b45e'], dark='#2c3346', hills=['#8d5f93', '#6d4f86', '#5c5570'], chalk=['#6b5a8a', '#c98a8c', '#ffd0a0'], rust='#8a4c50', bush=['#232c3a', '#454a38', '#a87a40'], flowers=['#ffe3c0', '#ffb08a', '#ffd06a']),
 'night': dict(haze='#33598f', tint='#1c3a78', k=.24, v=.62, water=[(0, '#4a78ae'), (.4, '#254a82'), (1, '#122a58')], foam='#c3d8f2',
    grass=['#1c3f45', '#2f5f58', '#4d8272', '#83ad9a'], dark='#0f2636', hills=['#2a4a80', '#213d6c', '#1f4356'], chalk=['#33476f', '#6f87ac', '#c3d2e4'], rust='#46485f', bush=['#0c202e', '#1c3f40', '#3f6f62'], flowers=['#d5e2f5', '#b9c8f0', '#e6e6c0']),
}
def shade(c, p): c = np.asarray(c, float) * p['v'] if p['v'] >= .8 else np.asarray(c, float); return mix(c, hexc(p['tint']), p['k'] * .5)
def pal(t, cols): return ramp(np.clip(t, 0, 1), [(i / (len(cols) - 1), c) for i, c in enumerate(cols)])
def ridge(rng, w, amp, cell, base): return base - amp * fbm(rng, 4, w, cell, 4)[1]

def grass(cv, rng, p, top, y0, y1, dens=1.0, big=1.0, tone=None, flowers=0, lean=8):
    """Трава мазками снизу вверх, от дальней к ближней: чем ближе, тем длиннее."""
    n = int((y1 - y0) * W / 60 * dens); ys = np.sort(y0 + (y1 - y0) * rng.random(n) ** .85); xs = rng.uniform(-10, W + 10, n)
    tone = fbm(rng, H + 60, W, 170, 4, sx=2.2) if tone is None else tone; wind = fbm(rng, H + 60, W, 240, 2)
    for x, y in zip(xs, ys):
        j = int(np.clip(x, 0, W - 1)); i = int(np.clip(y, 0, H + 40))
        if y < top[j] + 1: continue
        near = np.clip((y - top[j]) / 170, 0, 1); L = (8 + 38 * near) * big * rng.uniform(.6, 1.35); B = (3 + 3.2 * near) * rng.uniform(.8, 1.3)
        t = np.clip(tone[i, j] * 1.05 - .08 + rng.normal(0, .15) + (rng.random() < .06) * .3, 0, 1)
        c = shade(pal(t, p['grass']), p)
        if tone[i, j] < .25 and rng.random() < .6: c = mix(c, shade(hexc(p['dark']), p), .55)
        c = mix(hexc(p['haze']), c, .55 + .45 * np.clip(near * 3, 0, 1))
        ang = -90 + lean + (wind[i, j] - .5) * 46 + rng.normal(0, 15)
        if near < .12: ang = rng.normal(0, 14) if rng.random() < .75 else ang
        cv.stroke(rng, x, y - L * .4, jitter(rng, c, .05, .012), ang, max(8, round(L / 4) * 4), max(3, round(B)), .92)
    for _ in range(flowers):
        x, y = rng.uniform(0, W), y0 + (y1 - y0) * rng.random() ** .6
        if y < top[int(min(x, W - 1))] + 30: continue
        near = np.clip((y - y0) / (y1 - y0), 0, 1); c = shade(hexc(p['flowers'][rng.integers(len(p['flowers']))]), {**p, 'k': p['k'] * .6})
        for _ in range(rng.integers(2, 5)): cv.stroke(rng, x + rng.normal(0, 4 + 5 * near), y - 10 - 18 * near + rng.normal(0, 4), jitter(rng, c, .03), rng.uniform(0, 360), 6 + 4 * round(near), 5 + round(2 * near), 1)

def water(rng, p, y0, y1, orb=None):
    yy, xx = np.mgrid[0:H, 0:W]; t = np.clip((yy - y0) / max(1, y1 - y0), 0, 1)
    tg = ramp(t + (fbm(rng, H, W, 90, 4, sx=6) - .5) * .5, p['water'])
    if orb:
        fx, col, spread, k = orb; ww = spread * (.35 + 1.2 * t); path = np.exp(-((xx - fx * W) / ww) ** 2) * np.clip(fbm(rng, H, W, 16, 3, sx=5) * 1.7 - .25, 0, 1)
        tg = mix(tg, hexc(col), path * k)
    return tg

def bush(cv, rng, p, cx, base, w, h, n=420):
    for _ in range(n):
        u = rng.normal(0, .45); v = rng.random() ** 1.1; top = h * max(0, 1 - u * u) ** .7
        x, y = cx + u * w, base - v * top; lit = np.clip(v * .75 + u * p.get('side', .15) + rng.normal(0, .18), 0, 1)
        cv.stroke(rng, x, y, jitter(rng, shade(pal(lit, p['bush']), p), .07), -90 + u * 55 + rng.normal(0, 24), rng.choice([12, 16, 20]), rng.choice([5, 7]), .95)

ORB = {'morning': (.47, '#fff0c4', 70, .9), 'day': None, 'evening': (.50, '#ffe79a', 80, .95), 'night': (.60, '#e4ecf6', 60, .85)}

def meadow(time, seed=11):
    rng = np.random.default_rng(seed); p = dict(P[time]); yy, xx = np.mgrid[0:H, 0:W]; cv = Canvas(H, W)
    HZ = 392
    far = ridge(rng, W, 62, 330, HZ - 4) + np.linspace(0, 26, W); mid = ridge(rng, W, 34, 220, HZ + 4)
    far = np.minimum(far, HZ - 2)
    base = np.zeros((H, W, 3)); mask = np.zeros((H, W)); ang = np.zeros((H, W))
    def lay(m, col, a):
        base[m] = col[m] if np.ndim(col) == 3 else col; mask[m] = 1; ang[m] = a[m] if np.ndim(a) else a
    n1 = fbm(rng, H, W, 70, 4)
    lay(yy > far[None], mix(hexc(p['hills'][0]), hexc(p['haze']), .25 + .5 * np.clip((yy - far[None]) / 60, 0, 1) + (n1 - .5) * .3), 12)
    lay(yy > mid[None], mix(hexc(p['hills'][1]), hexc(p['hills'][2]), n1), 6)
    orb = ORB[time]; lay(yy > HZ + 4, water(rng, p, HZ, 470, orb), 0)
    # полосы дальнего берега и трава у воды
    X = np.arange(W); shore = 432 + 20 * (fbm(rng, 4, W, 230, 3)[1] - .5) - 26 * np.clip((420 - X) / 420, 0, 1) + 26 * np.clip((X - 560) / 420, 0, 1)
    tone = fbm(rng, H + 60, W, 170, 4, sx=2.2); near = np.clip((yy - shore[None]) / 90, 0, 1)
    field = np.stack([np.interp(tone[:H], np.linspace(0, 1, 4), [shade(hexc(c), p)[i] for c in p['grass']]) for i in range(3)], -1)
    lay(yy > shore[None], mix(mix(hexc(p['haze']), field, .72), field * .82, near), 4)
    paint(cv, rng, base, mask, ang, [(40, 9, 3, .85, 0), (24, 5, 3.4, .85, 0)], .03, .01)
    for i in range(11):   # островки камыша
        x, y, L = rng.uniform(0, W), rng.uniform(HZ + 4, 424), rng.uniform(50, 190)
        for _ in range(int(L / 5)): cv.stroke(rng, x + rng.uniform(-L, L) / 2, y + rng.normal(0, 1.4), jitter(rng, mix(hexc(p['haze']), shade(pal(rng.uniform(.25, .8), p['grass']), p), .75), .05), rng.normal(0, 5), 16, 3, .9)
    far_p = {**p, 'bush': ['#%02x%02x%02x' % tuple((mix(hexc(p['haze']), hexc(c), .62) * 255).astype(int)) for c in p['bush']]}
    for x in (70, 96, 330, 356, 392, 604, 742, 770, 1010, 1046, 1070):   # рощицы вдали
        bush(cv, rng, far_p, x, HZ + 7, rng.uniform(16, 34), rng.uniform(9, 19), 34)
    if time in ('morning', 'day', 'evening'): p['side'] = {'morning': .3, 'day': -.2, 'evening': .3}[time]
    grass(cv, rng, p, shore + 6, 398, 640, dens=3.6, flowers=0, tone=tone)
    bush(cv, rng, p, 118, 516, 120, 118, 620); bush(cv, rng, p, 262, 520, 60, 52, 170); bush(cv, rng, p, 640, 470, 60, 30, 90); bush(cv, rng, p, 1150, 470, 70, 52, 170)
    grass(cv, rng, p, np.full(W, 500.), 505, 650, dens=2.6, big=1.05, flowers=90)
    rgb, a = cv.finish(.17); return rgb, np.clip(a * 1.05, 0, 1)

def sea(time, seed=23):
    rng = np.random.default_rng(seed); p = dict(P[time]); yy, xx = np.mgrid[0:H, 0:W]; cv = Canvas(H, W); X = np.arange(W); HZ = 372
    base = np.zeros((H, W, 3)); mask = np.zeros((H, W)); ang = np.zeros((H, W)); base[:] = water(rng, p, HZ, 600, (ORB[time] and (.36 if time != 'night' else .60, *ORB[time][1:])))
    m = yy > HZ; mask[m] = 1; base[:HZ + 10] = mix(base[:HZ + 10], hexc(p['haze']), .35)
    # три меловых мыса: чем ближе, тем выше
    capes = [(560, 340, 366, .62), (700, 296, 392, .35), (880, 226, 440, .08)]
    paint(cv, rng, base, mask, ang + (fbm(rng, H, W, 120, 2) - .5) * 10, [(44, 9, 3, .85, 0), (26, 5, 3.4, .85, 0)], .035, .01)
    for k, (x0, topy, foot, hz) in enumerate(capes):
        r2 = np.random.default_rng(seed + 7 * k); top = topy - 16 * k * np.clip((X - x0) / 300, 0, 1) + 14 * (fbm(r2, 4, W, 110, 4)[1] - .5) + 60 * np.clip(1 - (X - x0) / 34, 0, 1) ** 2
        edge = x0 + 16 * (fbm(r2, 4, H, 40, 3)[1] - .5)[:, None]; bottom = foot + 9 * (fbm(r2, 4, W, 60, 3)[1] - .5) + (X - x0) * .06
        cm = (yy > top[None]) & (yy < bottom[None]) & (xx > edge); ribs = fbm(r2, H, W, 200, 4, sx=.16); v = np.clip((yy - top[None]) / np.maximum(1, bottom - top)[None], 0, 1)
        light = np.clip(ribs * 1.15 - .1 - .25 * v + (.25 if time != 'night' else .1) * np.exp(-((xx - x0) / 60) ** 2), 0, 1); col = pal(light, p['chalk'])
        rust = np.clip((fbm(r2, H, W, 60, 4, sx=.5) - .55) * 3, 0, 1) * (1 - v) ** 1.2; col = mix(col, hexc(p['rust']), rust * .8); col = mix(col, hexc(p['haze']), hz); col = mix(col, hexc(p['tint']), p['k'] * .5)
        paint(cv, r2, col, cm.astype(float), 88 + (fbm(r2, H, W, 60, 2) - .5) * 30, [(26, 9, 4, .9, 0), (18, 5, 5, .9, 0)], .035, .01)
        cap = (yy > top[None] - 5) & (yy < top[None] + 7 + 5 * k) & (xx > x0 + 4); gc = mix(shade(pal(fbm(r2, H, W, 50, 3), p['grass']), p), hexc(p['haze']), hz)
        paint(cv, r2, gc, cap.astype(float), np.full((H, W), 4.), [(20, 6, 7, .95, 0)], .05, .01)
        for _ in range(int(150 + 90 * k)):   # пена у подножия
            x = r2.uniform(x0 - 70 - 25 * k, W); y = bottom[int(np.clip(x, x0, W - 1))] + abs(r2.normal(0, 5 + 5 * k)) - 1
            cv.stroke(r2, x, y, jitter(r2, mix(hexc(p['foam']), hexc(p['haze']), hz * .6), .02), r2.normal(-3, 7), r2.choice([12, 16, 24]), r2.choice([3, 5]), r2.uniform(.55, .95))
    for _ in range(190):   # барашки
        y = HZ + 14 + (H - HZ) * rng.random() ** 1.3; s = (y - HZ) / 200; cv.stroke(rng, rng.uniform(0, W), y, jitter(rng, hexc(p['foam']), .02), rng.normal(0, 5), max(8, round((10 + 34 * s) / 4) * 4), 3 + round(2 * s), rng.uniform(.25, .7))
    # маяк на дальнем мысу
    lx, ly = 640, 338; c = mix(hexc(p['chalk'][2]), hexc(p['haze']), .2); red = mix(shade(hexc('#c2483f'), p), hexc(p['haze']), .2)
    for i in range(34): f = i / 33; cv.stroke(rng, lx + rng.normal(0, .5), ly - f * 44, red if .30 < f < .52 or f > .93 else c, rng.normal(0, 2), max(8, round((15 - 6 * f) / 4) * 4), 3, 1)
    for d in (-2, 0, 2): cv.stroke(rng, lx + d, ly - 51, hexc('#fff0b0') if time in ('evening', 'night') else mix(c, hexc('#5b7ea0'), .6), 90, 8, 3, 1)
    cv.stroke(rng, lx, ly - 58, red, 0, 12, 5, 1)
    # ближний берег: сюда садится кошка
    near = 566 - 74 * (1 / (1 + np.exp(-(X - 640) / 120))) + 14 * (fbm(rng, 4, W, 160, 3)[1] - .5) + 40 * np.clip(1 - X / 260, 0, 1)
    lip = (yy > near[None]) ; p['side'] = .1
    paint(cv, rng, shade(pal(fbm(rng, H, W, 60, 3) * .6, p['grass']), p), lip.astype(float), np.full((H, W), 8.), [(34, 13, 4, .95, 0)], .05, .01)
    grass(cv, rng, p, near, 470, 650, dens=4.2, big=1.0, flowers=130); bush(cv, rng, p, 1168, 520, 66, 62, 240)
    rgb, a = cv.finish(.17); return rgb, np.clip(a * 1.05, 0, 1)

def front(time, scene, seed=31, h=150):
    """Пучки травы перед кошкой: отдельный слой, чтобы качался."""
    rng = np.random.default_rng(seed); p = P[time]; cv = Canvas(h, W); hump = fbm(rng, 4, W, 90, 3)[1]
    for i in range(2300):
        x = rng.uniform(-10, W + 10); u = hump[int(np.clip(x, 0, W - 1))]; L = (22 + 74 * u ** 1.5) * rng.uniform(.5, 1.15); t = np.clip(rng.normal(.42 + .3 * (i / 2300), .2), 0, 1)
        c = shade(pal(t, p['grass']), p); c = mix(c, shade(hexc(p['dark']), p), .55 if rng.random() < .35 else 0)
        cv.stroke(rng, x, h - L * .45 + 4, jitter(rng, c, .05), -90 + rng.normal(4, 17), max(8, round(L / 4) * 4), rng.choice([3, 4, 5]), .95)
    rgb, a = cv.finish(.17); return rgb, a * np.clip((np.arange(h)[:, None]) / 12, 0, 1)
