"""局部形变：让身体中段起伏，而不是整张图放大缩小。

原理：对每一行做独立的垂直位移重采样（remap + 双线性插值）。
位移权重用钟形曲线，保证：
- 头部区域（上方）位移趋近 0
- 脚部区域（下方）位移为 0
- 只有身体中段在动
"""
from __future__ import annotations

import numpy as np
from PIL import Image


def breathe_warp(img: Image.Image, amount: float,
                 body_top: float = 0.42, body_bottom: float = 0.94,
                 amplitude: float = 2.6) -> Image.Image:
    """amount ∈ [-1, 1]，正值=吸气（胸腔上抬）。"""
    if abs(amount) < 0.01:
        return img
    a = np.asarray(img.convert("RGB"), dtype=np.float32)
    h, w = a.shape[:2]
    ys = np.arange(h, dtype=np.float32)

    t = np.clip((ys - h * body_top) / max(1e-6, (h * body_bottom - h * body_top)), 0.0, 1.0)
    weight = np.sin(np.pi * t)  # 两端 0，中间 1
    disp = -amount * amplitude * weight

    src_y = np.clip(ys - disp, 0, h - 1)
    y0 = np.floor(src_y).astype(np.int32)
    y1 = np.minimum(y0 + 1, h - 1)
    frac = (src_y - y0)[:, None, None]

    out = a[y0] * (1.0 - frac) + a[y1] * frac
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


def body_squash(img: Image.Image, amount: float,
                body_top: float = 0.40, body_bottom: float = 0.96) -> Image.Image:
    """过渡预备动作：身体中段轻微压缩（amount ∈ [0,1]）。"""
    if amount < 0.01:
        return img
    return breathe_warp(img, -amount * 0.6, body_top, body_bottom, amplitude=4.0)
