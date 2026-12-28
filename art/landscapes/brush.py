"""Маленькая «масляная живопись»: мазки со щетиной поверх заранее собранной цветной основы."""
import numpy as np
from scipy import ndimage as nd

ANGLES = 36

def fbm(rng, h, w, cell, octaves=4, tile=False, sx=1.0):
    """Мягкий шум 0..1; tile — бесшовный по горизонтали; sx растягивает вдоль."""
    out = np.zeros((h, w)); amp = 1.0; total = 0
    for o in range(octaves):
        c = max(2.0, cell / 2 ** o)
        gh, gw = max(2, int(np.ceil(h / c)) + 3), max(2, int(round(w / (c * sx))))
        g = rng.random((gh, gw if tile else gw + 3))
        yy = np.arange(h) / c + 1
        xx = np.arange(w) * (gw / w if tile else 1 / (c * sx)) + (0 if tile else 1)
        Y, X = np.meshgrid(yy, xx, indexing='ij')
        if tile:
            g = np.pad(g, ((0, 0), (3, 3)), mode='wrap'); X = X + 3
        out += amp * nd.map_coordinates(g, [Y, X], order=3, mode='nearest'); total += amp; amp *= 0.5
    out /= total
    lo, hi = np.percentile(out, [1, 99])
    return np.clip((out - lo) / (hi - lo), 0, 1)

_cache = {}
def tips(rng, length, width, variants=4):
    key = (int(length), int(width))
    if key in _cache: return _cache[key]
    L, W = key; res = []
    for v in range(variants):
        br = nd.gaussian_filter1d(rng.random(W + 8), 0.8)[4:4 + W]; br = (br - br.min()) / (np.ptp(br) + 1e-6)
        streak = nd.gaussian_filter(rng.random((W, L)), (0.6, L / 7)); streak = (streak - streak.min()) / (np.ptp(streak) + 1e-6)
        x = np.linspace(0, 1, L)[None, :]; y = np.linspace(-1, 1, W)[:, None]
        start = 0.05 + 0.10 * rng.random((W, 1)); end = 0.95 - 0.30 * rng.random((W, 1)) * (0.4 + 0.6 * np.abs(y))
        a = np.clip((x - start) / 0.06, 0, 1) * np.clip((end - x) / 0.16, 0, 1) * np.clip((1 - np.abs(y) ** 2.6) * 2.2, 0, 1)
        dry = np.clip(1.25 - x * 0.75 + (streak - 0.5) * 1.3 + (br[:, None] - 0.5) * 0.7, 0, 1)
        a = a * dry
        hgt = (0.45 * br[:, None] + 0.55 * streak) * (0.6 + 0.4 * np.abs(y) ** 1.5)
        rot = []
        for k in range(ANGLES):
            ang = k * 360 / ANGLES
            ra = np.clip(nd.rotate(a, -ang, reshape=True, order=1), 0, 1); rh = np.clip(nd.rotate(hgt, -ang, reshape=True, order=1), 0, 1)
            rot.append((ra.astype(np.float32), rh.astype(np.float32)))
        res.append(rot)
    _cache[key] = res
    return res

class Canvas:
    def __init__(self, h, w, base=None, wrap=False):
        self.h, self.w, self.wrap = h, w, wrap
        self.rgb = np.zeros((h, w, 3), np.float32) if base is None else base.astype(np.float32).copy()
        self.a = np.zeros((h, w), np.float32) if base is None else np.ones((h, w), np.float32)
        self.z = np.full((h, w), 0.5, np.float32)

    def stroke(self, rng, x, y, color, angle, length, width, op=1.0):
        t = tips(rng, max(4, round(length)), max(3, round(width)))
        a, hg = t[rng.integers(len(t))][int(round(angle / (360 / ANGLES))) % ANGLES]
        h, w = a.shape; x0, y0 = int(x - w / 2), int(y - h / 2)
        spots = [x0] if not self.wrap else [x0 + d for d in (-self.w, 0, self.w)]
        for px in spots:
            xa, xb, ya, yb = max(px, 0), min(px + w, self.w), max(y0, 0), min(y0 + h, self.h)
            if xa >= xb or ya >= yb: continue
            sa = a[ya - y0:yb - y0, xa - px:xb - px] * op; sh = hg[ya - y0:yb - y0, xa - px:xb - px]
            s = (slice(ya, yb), slice(xa, xb))
            na = sa + self.a[s] * (1 - sa); k = np.where(na > 1e-4, sa / np.maximum(na, 1e-4), 0)[..., None]
            self.rgb[s] += (np.asarray(color, np.float32) - self.rgb[s]) * k
            self.a[s] = na; self.z[s] += (sh - self.z[s]) * sa * 0.85

    def finish(self, relief=0.16):
        z = nd.gaussian_filter(self.z, 0.7); gy, gx = np.gradient(z)
        lit = np.clip((-gx * 0.6 - gy) * 2.2, -1, 1)[..., None] * relief
        rgb = np.where(lit > 0, self.rgb + (1 - self.rgb) * lit * 0.8, self.rgb * (1 + lit))
        return np.clip(rgb, 0, 1), np.clip(self.a, 0, 1)

def hexc(s): s = s.lstrip('#'); return np.array([int(s[i:i + 2], 16) for i in (0, 2, 4)], float) / 255
def ramp(t, stops):
    """stops: [(позиция, '#цвет'), …] → массив цветов."""
    p = [s[0] for s in stops]; c = np.array([hexc(s[1]) for s in stops])
    return np.stack([np.interp(t, p, c[:, i]) for i in range(3)], -1)
def mix(a, b, k): return a + (b - a) * (k[..., None] if np.ndim(k) else k)

def jitter(rng, c, v=0.03, h=0.015): return np.clip(np.asarray(c) * (1 + rng.normal(0, v)) + rng.normal(0, h, 3), 0, 1)

def paint(cv, rng, target, mask, angle, passes, jv=0.03, jh=0.012, detail=None):
    """passes: [(длина, ширина, плотность, непрозрачность, только_детали)]"""
    H, W = mask.shape
    for L, B, dens, op, only in passes:
        n = int(W * H / (L * B) * dens); xs, ys = rng.uniform(0, W, n), rng.uniform(0, H, n)
        for x, y in zip(xs, ys):
            i, j = int(y), int(x)
            if mask[i, j] < rng.random() * 0.9 + 0.05: continue
            if only and detail is not None and detail[i, j] < rng.random(): continue
            s = rng.uniform(0.75, 1.3)
            cv.stroke(rng, x, y, jitter(rng, target[i, j], jv, jh), angle[i, j] + rng.normal(0, 9), round(L * s / 4) * 4, round(B * s / 2) * 2 + 1, op * min(1, mask[i, j] * 1.1))
