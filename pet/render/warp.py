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


def ear_twitch(img: Image.Image, amount: float, side: str = "left",
               cx: float = 0.30, cy: float = 0.15,
               rx: float = 0.18, ry: float = 0.16,
               amplitude: float = 2.0) -> Image.Image:
    """耳朵微动：只让一只耳朵区域轻微位移，头和身体完全不动。

    amount ∈ [-1,1]。用法比整图平移更真：这是次级运动——身体静止时
    耳朵还在动，观众读出来就是"活的"。
    """
    if abs(amount) < 0.02:
        return img
    from PIL import ImageDraw, ImageFilter
    w, h = img.size
    cxp = (1.0 - cx) if side == "right" else cx
    box = (int((cxp - rx) * w), int((cy - ry) * h),
           int((cxp + rx) * w), int((cy + ry) * h))
    box = (max(0, box[0]), max(0, box[1]), min(w, box[2]), min(h, box[3]))
    ear = img.crop(box)
    # 羽化椭圆 mask：边缘不要硬切
    mask = Image.new("L", ear.size, 0)
    d = ImageDraw.Draw(mask)
    d.ellipse((2, 2, ear.width - 2, ear.height - 2), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(max(2, int(min(ear.size) * 0.18))))

    dx = int(round(amount * amplitude))
    dy = int(round(amount * amplitude * 0.5))
    out = img.copy()
    out.paste(ear, (box[0] + dx, box[1] + dy), mask)
    return out


def ear_swing(img: Image.Image, amount: float, side: str = "left",
              cx: float = 0.29, cy: float = 0.16,
              rx: float = 0.20, ry: float = 0.19,
              max_deg: float = 7.0) -> Image.Image:
    """耳朵摆动：以耳根为轴心的小幅旋转，根部不动、尖端动。

    这才是次级运动——平移一块区域只会产生重影，绕根旋转才读作"耳朵在动"。
    """
    if abs(amount) < 0.02:
        return img
    w, h = img.size
    cxp = (1.0 - cx) if side == "right" else cx
    box = (int((cxp - rx) * w), int((cy - ry) * h),
           int((cxp + rx) * w), int((cy + ry) * h))
    box = (max(0, box[0]), max(0, box[1]), min(w, box[2]), min(h, box[3]))
    if box[2] <= box[0] or box[3] <= box[1]:
        return img
    ear = img.crop(box)

    # 羽化椭圆 mask
    from PIL import ImageDraw, ImageFilter
    mask = Image.new("L", ear.size, 0)
    d = ImageDraw.Draw(mask)
    d.ellipse((2, 2, ear.width - 2, ear.height - 2), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(max(2, int(min(ear.size) * 0.16))))

    # 旋转轴心放在耳根（区域底部中央）
    bg = img.getpixel((2, 2))
    sign = -1.0 if side == "right" else 1.0
    deg = amount * max_deg * sign
    rotated = ear.rotate(deg, center=(ear.width // 2, ear.height),
                         resample=Image.BICUBIC, fillcolor=bg)
    out = img.copy()
    out.paste(rotated, (box[0], box[1]), mask)
    return out
