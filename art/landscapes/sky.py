import numpy as np
from scipy import ndimage as nd
from brush import *

W, H = 1200, 600
SKY = {
 'morning': [(0, '#5f8fcb'), (.25, '#86aede'), (.45, '#b9c9e6'), (.58, '#f3cfc0'), (.66, '#ffdcae'), (1, '#ffe6bd')],
 'day':     [(0, '#3f7fc6'), (.3, '#5b98d8'), (.5, '#86b7e6'), (.64, '#bfdaf0'), (1, '#d3e6f3')],
 'evening': [(0, '#34407f'), (.2, '#5b4f94'), (.36, '#a45f97'), (.48, '#e3767f'), (.57, '#ff9d62'), (.65, '#ffcb74'), (1, '#ffd98a')],
 'night':   [(0, '#0a1538'), (.3, '#132656'), (.5, '#1f3d76'), (.65, '#37609a'), (1, '#44709f')],
}
# солнце или луна: место, радиус, цвет диска, цвет сияния, размах, сила
ORB = {
 'morning': (.47, .555, 27, '#fff6d8', '#ffe2a0', 190, .75),
 'day':     None,
 'evening': (.50, .575, 34, '#fff0b4', '#ffb45a', 230, .85),
 'night':   (.60, .20, 27, '#f6f3df', '#9fc0f2', 150, .55),
}
# облака: тень, середина, свет, кайма; свет падает с (x, y, z)
CLOUD = {
 'morning': ('#a9a3c6', '#eec3bd', '#fff0dc', (-.25, .15, .75), .92),
 'day':     ('#9dbbdc', '#dfe9f4', '#ffffff', (-.45, -.75, .5), .97),
 'evening': ('#5a4a86', '#c76a86', '#ffc58c', (-.1, .8, .45), .95),
 'night':   ('#1a2f60', '#33548f', '#a9c3ea', (.3, -.8, .35), .85),
}
SEA_ORB = {'morning': .36, 'evening': .36}

def paint_sky(time, scene, seed=1):
    rng = np.random.default_rng(seed); yy, xx = np.mgrid[0:H, 0:W]
    n = fbm(rng, H, W, 260, 4, sx=1.8); t = yy / H + (n - .5) * .10
    target = ramp(t, SKY[time]); orb = ORB[time]
    if orb:
        fx, fy, r, disc, glow, spread, power = orb
        if scene == 'sea' and time in SEA_ORB: fx = SEA_ORB[time]
        d = np.hypot((xx - fx * W) * (.8 if time != 'night' else 1), yy - fy * H)
        target = mix(target, hexc(glow), np.exp(-(d / spread) ** 1.3) * power)
    ang = 8 + (fbm(rng, H, W, 300, 3) - .5) * 120
    cv = Canvas(H, W, target)
    paint(cv, rng, target, np.ones((H, W)), ang, [(84, 21, 3.2, .75, 0), (48, 11, 2.4, .6, 0)], .022, .011)
    rgb, _ = cv.finish(.12)
    if orb:
        d2 = np.hypot(xx - fx * W, yy - fy * H) + (fbm(rng, H, W, 14, 2) - .5) * 3
        a = np.clip((r - d2) / 2.2, 0, 1); face = hexc(disc) * np.ones((H, W, 3))
        if time == 'night':   # пятна на луне
            s = np.clip((fbm(rng, H, W, 17, 3) - .5) * 2.4, 0, 1); face = mix(face, hexc('#c3cbd6'), s * .75)
        rgb = mix(rgb, face, a); rgb = mix(rgb, hexc(disc), np.exp(-np.maximum(d2 - r, 0) / 16) * .5 * (1 - a))
    return np.clip(rgb, 0, 1)

def cloud_field(rng, h, w, groups):
    """Кучевые облака из шаров: высота, нормаль и плотность. По горизонтали бесшовно."""
    wx = (fbm(rng, h, w, 46, 4, True) - .5) * 44; wy = (fbm(rng, h, w, 40, 4, True) - .5) * 36
    yy, xx = np.mgrid[0:h, 0:w]; X, Y = xx + wx, yy + wy
    z = np.full((h, w), -1e9); N = np.zeros((h, w, 3)); up = np.zeros((h, w))
    for cx, base, gw, gh in groups:
        prof = nd.gaussian_filter1d(rng.random(41), 2.2); prof = (prof - prof.min()) / np.ptp(prof)
        for i in range(int(26 + gw / 5)):
            u = np.clip(rng.normal(0, .42), -1, 1); top = gh * (1 - u * u) ** .6 * (.35 + .75 * prof[int((u + 1) * 20)])
            v = rng.random() ** .8; r = gh * (.13 + .17 * (1 - v)) * rng.uniform(.7, 1.25) + 3
            px, py = cx + u * gw, base - v * max(top - r * .6, 0) - r * .35; zc = rng.uniform(-.4, .4) * r
            dx = (X - px + w / 2) % w - w / 2; dy = Y - py; q = r * r - dx * dx - dy * dy * 1.15
            m = q > 0; zz = np.where(m, zc + np.sqrt(np.maximum(q, 0)), -1e9); w_ = zz > z
            z = np.where(w_, zz, z); up = np.where(w_, np.clip((base - Y) / gh, 0, 1), up)
            for k, c in enumerate((dx / r, dy / r, np.sqrt(np.maximum(q, 0)) / r)): N[..., k] = np.where(w_, c, N[..., k])
    return (z > -1e8).astype(float), N, up

def paint_clouds(time, scene, w=1800, h=390, seed=None):
    rng = np.random.default_rng(seed or {'meadow': 34, 'sea': 21}[scene]); dark, midc, light, L, op = CLOUD[time]
    if scene == 'meadow': groups = [(230, 330, 190, 150), (640, 352, 150, 80), (1010, 300, 215, 175), (1420, 345, 170, 100), (1700, 210, 90, 48), (560, 150, 90, 40)]
    else: groups = [(330, 335, 230, 130), (860, 290, 200, 190), (1180, 350, 150, 80), (1560, 325, 200, 150), (620, 180, 80, 40), (1330, 150, 95, 44)]
    m, N, up = cloud_field(rng, h, w, groups); L = np.array(L) / np.linalg.norm(L)
    lit = np.clip(.5 + .5 * (nd.gaussian_filter(N, (5, 5, 0), mode=['nearest', 'wrap', 'nearest']) * .55 + N * .45) @ L, 0, 1)
    if L[1] < 0: lit = lit * (.55 + .5 * up)
    else: lit = lit * (1.12 - .45 * up)      # солнце у горизонта: светятся низы
    # щели между шарами затягиваем: облако должно быть цельным
    gs = lambda f, k: nd.gaussian_filter(f, k, mode=['nearest', 'wrap'])
    whole = np.clip((gs(m, 9) - .36) * 5, 0, 1); fillc = gs(lit * m, 6) / np.maximum(gs(m, 6), 1e-3); lit = np.where(m > 0, lit * .7 + fillc * .3, fillc); up = np.maximum(up, gs(up * m, 8) / np.maximum(gs(m, 8), 1e-3)); m = np.maximum(m * (gs(m, 4) > .35), whole)
    lit = np.clip(lit + (fbm(rng, h, w, 60, 3, True) - .5) * .28, 0, 1); lo, hi = np.percentile(lit[m > .5], [4, 96]); lit = np.clip((lit - lo) / (hi - lo), 0, 1)
    target = np.stack([np.interp(lit, [0, .5, 1], [hexc(c)[i] for c in (dark, midc, light)]) for i in range(3)], -1)
    # к низу облако тает в дымке
    soft = nd.gaussian_filter(m, 3.5, mode=['nearest', 'wrap']); soft = soft * np.clip((fbm(rng, h, w, 34, 3, True) + .04) * 4 + up * 3, 0, 1)
    wisps = np.clip((fbm(rng, h, w, 80, 4, True, sx=4) - .6) * 1.6, 0, .34) * np.clip(np.linspace(1.1, .2, h), 0, 1)[:, None] * (1 - soft)
    cover = np.clip(soft + wisps, 0, 1); target = mix(target, np.stack([np.interp(.8, [0, 1], [hexc(midc)[i], hexc(light)[i]]) for i in range(3)]) * np.ones((h, w, 3)), np.clip(wisps * 3, 0, 1) * (1 - soft))
    gy, gx = np.gradient(nd.gaussian_filter(lit * m + m, 4, mode=['nearest', 'wrap'])); ang = np.degrees(np.arctan2(gy, gx)) + 90
    det = np.clip(np.hypot(gx, gy) * 16, .12, 1); ang = np.where(soft < .3, -8 + (fbm(rng, h, w, 200, 2, True) - .5) * 30, ang)
    cv = Canvas(h, w, wrap=True)
    cv.rgb[:] = target; cv.a[:] = np.clip(gs(np.clip(soft * 1.3 - .35, 0, 1), 1.5), 0, 1) * .96   # подмалёвок: под мазками не просвечивает небо
    paint(cv, rng, target, cover, ang, [(44, 13, 2.4, .7, 0), (24, 9, 3.2, .8, 0), (15, 6, 2.2, .7, 1)], .02, .008, det)
    rgb, a = cv.finish(.15); a = np.clip((a - .06) * 1.12, 0, 1) * op
    a *= np.clip(np.arange(h) / 26, 0, 1)[:, None] * np.clip((h - np.arange(h)) / 30, 0, 1)[:, None]
    return rgb, a
