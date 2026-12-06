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


def head_nod(img: Image.Image, amount: float,
             head_top: float = 0.04, head_bottom: float = 0.46,
             amplitude: float = 3.0) -> Image.Image:
    """头部上下点动（打瞌睡/惊吓）：只有头在动，脖子以下不动。

    amount ∈ [-1, 1]，正值=低头。与 breathe_warp 同一套重采样，
    只是作用区域换成头部，颈部用钟形权重自然过渡。
    """
    if abs(amount) < 0.01:
        return img
    a = np.asarray(img.convert("RGB"), dtype=np.float32)
    h, _ = a.shape[:2]
    ys = np.arange(h, dtype=np.float32)
    t = np.clip((ys - h * head_top) / max(1e-6, h * (head_bottom - head_top)), 0.0, 1.0)
    weight = np.sin(np.pi * t)
    disp = amount * amplitude * weight
    src_y = np.clip(ys - disp, 0, h - 1)
    y0 = np.floor(src_y).astype(np.int32)
    y1 = np.minimum(y0 + 1, h - 1)
    frac = (src_y - y0)[:, None, None]
    out = a[y0] * (1.0 - frac) + a[y1] * frac
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


def head_tilt(img: Image.Image, amount: float,
              head_top: float = 0.03, head_bottom: float = 0.48,
              feather: float = 0.12, amplitude: float = 3.2) -> Image.Image:
    """头部左右歪（好奇/撒娇）：逐行横向剪切，越靠上位移越大。

    不是整图平移——头顶动、脖子不动，所以耳朵和脸一起歪，身体是稳的。
    """
    if abs(amount) < 0.01:
        return img
    a = np.asarray(img.convert("RGB"), dtype=np.float32)
    h, w = a.shape[:2]
    bg = a[2, 2].copy()
    out = a.copy()
    for i in range(h):
        y = i / h
        if y < head_top or y > head_bottom:
            continue
        t = (head_bottom - y) / max(1e-6, head_bottom - head_top)  # 顶部 1，颈部 0
        if y < head_top + feather:                                  # 头顶羽化
            t *= (y - head_top) / feather
        shift = int(round(amount * amplitude * t))
        if shift > 0:
            out[i, shift:] = a[i, :w - shift]
            out[i, :shift] = bg
        elif shift < 0:
            out[i, :w + shift] = a[i, -shift:]
            out[i, w + shift:] = bg
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
