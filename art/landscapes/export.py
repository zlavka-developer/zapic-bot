import sys, os, numpy as np; from PIL import Image; from sky import *; import land
s, t = sys.argv[1], sys.argv[2]; out = sys.argv[3]; os.makedirs(out, exist_ok=True)
def save(name, rgb, a=None, q=72):
    im = np.clip(rgb, 0, 1) if a is None else np.dstack([np.clip(rgb, 0, 1), np.clip(a, 0, 1)])
    Image.fromarray((im * 255 + .5).astype('uint8'), 'RGB' if a is None else 'RGBA').save(f'{out}/{s}-{t}-{name}.webp', quality=q, alpha_quality=70, method=6)
save('sky', paint_sky(t, s), q=66); c, a = paint_clouds(t, s); save('clouds', c, a)
g, ga = getattr(land, s)(t); save('land', g, ga); f, fa = land.front(t, s)
if s == 'meadow': save('front', f, fa)   # трава впереди одна на оба пейзажа
