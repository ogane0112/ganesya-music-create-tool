"""標準の表情PNG(透過 512x512)を作る。自分で描いた画像に差し替えるなら不要。

  python assets/make_faces.py
"""
from pathlib import Path

import bpy
import numpy as np

N = 512
SS = 3
OUT = Path(__file__).parent / "faces"
INK, WHITE, BLUSH, TEAR = (0.17, 0.13, 0.16), (1, 1, 1), (0.93, 0.50, 0.44), (0.45, 0.76, 0.95)
g = (np.arange(N * SS) + 0.5) / (N * SS)
X, Y = np.meshgrid(g, g)  # 左下が(0,0)


def ellipse(cx, cy, rx, ry):
    return ((X - cx) / rx) ** 2 + ((Y - cy) / ry) ** 2 < 1


def curve(x0, x1, fn, w):
    """y=fn(x) を太さwでなぞった線(端は丸い)。"""
    m = np.zeros_like(X, bool)
    for x in np.linspace(x0, x1, 60):
        m |= (X - x) ** 2 + (Y - fn(x)) ** 2 < (w / 2) ** 2
    return m


def save(name, layers):
    img = np.zeros((N * SS, N * SS, 4))
    img[..., :3] = INK
    for mask, color, alpha in layers:
        a = mask * alpha
        total = a + img[..., 3] * (1 - a)
        keep = np.divide(a, total, out=np.zeros_like(a, float), where=total > 0)[..., None]
        img[..., :3] = np.where(mask[..., None], np.array(color) * keep + img[..., :3] * (1 - keep), img[..., :3])
        img[..., 3] = total
    # 縮小してふちをなめらかにする(色はアルファで重み付け)
    b = img.reshape(N, SS, N, SS, 4)
    alpha = b[..., 3:].sum((1, 3))
    rgb = (b[..., :3] * b[..., 3:]).sum((1, 3)) / np.maximum(alpha, 1e-9)
    px = np.concatenate([np.where(alpha > 0, rgb, INK), alpha / SS**2], -1)
    im = bpy.data.images.new(name, N, N, alpha=True)
    im.alpha_mode = "STRAIGHT"
    im.pixels.foreach_set(px.astype(np.float32).ravel())
    im.filepath_raw, im.file_format = str(OUT / f"{name}.png"), "PNG"
    im.save()


L, R, EYE = 0.27, 0.73, 0.46
cheeks = [(ellipse(x, 0.29, 0.075, 0.045), BLUSH, 0.45) for x in (0.15, 0.85)]


def eyes(ry, dy=0.0):
    out = []
    for x in (L, R):
        out += [(ellipse(x, EYE + dy, 0.058, ry), INK, 1), (ellipse(x + 0.018, EYE + dy + ry * 0.42, 0.018, 0.024), WHITE, 1)]
    return out


save("normal", cheeks + eyes(0.095) + [(curve(0.44, 0.56, lambda x: 0.22 - 2 * (0.0036 - (x - 0.5) ** 2), 0.024), INK, 1)])
save("smile", cheeks + [(curve(x - 0.08, x + 0.08, lambda t, x=x: EYE + 0.05 - 11 * (t - x) ** 2, 0.032), INK, 1) for x in (L, R)]
     + [(ellipse(0.5, 0.26, 0.12, 0.13) & (Y < 0.26), INK, 1), (ellipse(0.5, 0.155, 0.07, 0.045) & ellipse(0.5, 0.26, 0.12, 0.13), BLUSH, 1)])
save("sad", cheeks + eyes(0.08, -0.03)
     + [(curve(L - 0.09, L + 0.08, lambda t: 0.585 + 0.42 * (t - L), 0.028), INK, 1),
        (curve(R - 0.08, R + 0.09, lambda t: 0.585 - 0.42 * (t - R), 0.028), INK, 1),
        (curve(0.40, 0.60, lambda x: 0.21 - 6 * (x - 0.5) ** 2, 0.026), INK, 1),
        (ellipse(R + 0.055, 0.305, 0.026, 0.036), TEAR, 1)])
save("surprised", cheeks + eyes(0.115, 0.01)
     + [(curve(x - 0.07, x + 0.07, lambda t, x=x: 0.635 - 5 * (t - x) ** 2, 0.024), INK, 1) for x in (L, R)]
     + [(ellipse(0.5, 0.2, 0.05, 0.068), INK, 1)])
