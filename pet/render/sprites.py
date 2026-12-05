"""程序化绘制：以小兽 A（奶油团子）为参照，用 Pillow 重绘为可分层部件。

第四版：头身色彩分离、耳朵收小外移成猫耳、梨形身体、高光下移。
所有部件在 4x 超采样画布上绘制，最后缩回 240x240。
"""
from __future__ import annotations

from PIL import Image, ImageDraw, ImageFilter

from . import palette as P

SS = 4          # 超采样倍率
SIZE = 240      # 目标尺寸


def _canvas() -> Image.Image:
    return Image.new("RGBA", (SIZE * SS, SIZE * SS), (0, 0, 0, 0))


def _box(cx: float, cy: float, w: float, h: float) -> list[float]:
    return [(cx - w / 2) * SS, (cy - h / 2) * SS, (cx + w / 2) * SS, (cy + h / 2) * SS]


def _down(im: Image.Image) -> Image.Image:
    return im.resize((SIZE, SIZE), Image.LANCZOS)


def _soft(im: Image.Image, radius: float) -> Image.Image:
    return im.filter(ImageFilter.GaussianBlur(radius * SS))


# ---------------------------------------------------------------- 身体部件

def draw_shadow() -> Image.Image:
    im = _canvas()
    ImageDraw.Draw(im).ellipse(_box(120, 216, 112, 18), fill=P.SHADOW)
    return _down(_soft(im, 5))


def draw_tail() -> Image.Image:
    """粗短的尾巴，向上卷，尖端灰蓝。画在身体后面。"""
    im = _canvas()
    d = ImageDraw.Draw(im)
    pts = [(158, 198, 30), (172, 192, 28), (184, 183, 26), (193, 172, 23), (198, 161, 20)]
    for cx, cy, r in pts:
        d.ellipse(_box(cx, cy, r * 2, r * 2), fill=P.BODY)
    # 尖端灰蓝
    d.ellipse(_box(197, 163, 36, 36), fill=P.TAIL_TIP)
    d.ellipse(_box(191, 173, 26, 26), fill=P.BODY)
    return _down(im)


def draw_body() -> Image.Image:
    """梨形：三个同色椭圆叠加，上窄下宽。"""
    im = _canvas()
    d = ImageDraw.Draw(im)
    d.ellipse(_box(120, 158, 80, 52), fill=P.BODY)
    d.ellipse(_box(120, 180, 100, 66), fill=P.BODY)
    d.ellipse(_box(120, 196, 94, 44), fill=P.BODY)
    # 肚皮提亮
    d.ellipse(_box(120, 186, 62, 50), fill=P.BODY_LIGHT)
    return _down(im)


def draw_head_shadow() -> Image.Image:
    im = _canvas()
    ImageDraw.Draw(im).ellipse(_box(120, 152, 100, 28), fill=P.HEAD_SHADOW)
    return _down(_soft(im, 4))


def draw_limbs() -> Image.Image:
    im = _canvas()
    d = ImageDraw.Draw(im)
    # 脚
    d.ellipse(_box(94, 216, 36, 18), fill=P.LIMB)
    d.ellipse(_box(146, 216, 36, 18), fill=P.LIMB)
    # 手
    d.ellipse(_box(74, 194, 28, 22), fill=P.LIMB)
    d.ellipse(_box(166, 194, 28, 22), fill=P.LIMB)
    return _down(im)


def draw_head() -> Image.Image:
    im = _canvas()
    d = ImageDraw.Draw(im)
    d.ellipse(_box(120, 102, 128, 122), fill=P.HEAD, outline=(206, 192, 175, 45), width=2 * SS)
    return _down(im)


def draw_ear(side: str) -> Image.Image:
    """猫耳：圆底 + 尖顶的水滴形。画在头后面。"""
    im = _canvas()
    d = ImageDraw.Draw(im)
    cx = 70 if side == "l" else 170
    cy = 62
    angle = -14 if side == "l" else 14
    fill = P.HEAD
    # 圆底
    d.ellipse(_box(cx, cy + 14, 50, 48), fill=fill)
    # 尖顶三角
    d.polygon([
        (int((cx - 22) * SS), int((cy + 16) * SS)),
        (int((cx + 22) * SS), int((cy + 16) * SS)),
        (int(cx * SS), int((cy - 32) * SS)),
    ], fill=fill)
    # 耳内：简单椭圆（往头中心方向内移 4px）
    icx = cx + (4 if side == "l" else -4)
    d.ellipse(_box(icx, cy + 14, 27, 33), fill=P.EAR_INNER)
    im = _down(im)
    return im.rotate(angle, resample=Image.BICUBIC, center=(cx, cy))


# ---------------------------------------------------------------- 五官

def draw_eye_open(side: str) -> Image.Image:
    cx, cy = (99, 116) if side == "l" else (141, 116)
    im = _canvas()
    d = ImageDraw.Draw(im)
    d.ellipse(_box(cx, cy, 29, 33), fill=P.EYE_DARK)
    # 高光下移一点，看起来在"看你"而不是望天
    r1 = 5.4 if side == "l" else 4.4
    r2 = 2.4 if side == "l" else 2.0
    d.ellipse(_box(cx - 4, cy - 6, r1 * 2, r1 * 2), fill=P.EYE_SHINE)
    d.ellipse(_box(cx + 5, cy + 5, r2 * 2, r2 * 2), fill=P.EYE_SHINE)
    return _down(im)


def draw_eye_half(side: str) -> Image.Image:
    cx, cy = (99, 118) if side == "l" else (141, 118)
    im = _canvas()
    d = ImageDraw.Draw(im)
    d.ellipse(_box(cx, cy, 24, 12), fill=P.EYE_DARK)
    d.ellipse(_box(cx - 4, cy - 1, 5, 5), fill=P.EYE_SHINE)
    return _down(im)


def draw_eye_closed(side: str) -> Image.Image:
    cx, cy = (99, 116) if side == "l" else (141, 116)
    im = _canvas()
    ImageDraw.Draw(im).arc(_box(cx, cy, 26, 18), 10, 170, fill=P.EYE_DARK, width=4 * SS)
    return _down(im)


def draw_eye_happy(side: str) -> Image.Image:
    cx, cy = (99, 118) if side == "l" else (141, 118)
    im = _canvas()
    ImageDraw.Draw(im).arc(_box(cx, cy, 28, 20), 20, 160, fill=P.EYE_DARK, width=4 * SS)
    return _down(im)


def draw_eye_squint(side: str) -> Image.Image:
    cx, cy = (99, 118) if side == "l" else (141, 118)
    im = _canvas()
    ImageDraw.Draw(im).ellipse(_box(cx, cy, 24, 9), fill=P.EYE_DARK)
    return _down(im)


def draw_blush(side: str) -> Image.Image:
    cx = 88 if side == "l" else 152
    im = _canvas()
    ImageDraw.Draw(im).ellipse(_box(cx, 147, 26, 13), fill=P.BLUSH[:3] + (130,))
    return _down(_soft(im, 2.5))


def draw_nose() -> Image.Image:
    im = _canvas()
    d = ImageDraw.Draw(im)
    d.ellipse(_box(120, 136, 12, 8), fill=P.NOSE)
    d.ellipse(_box(117, 133, 4, 3), fill=(255, 255, 255, 170))
    return _down(im)


def draw_mouth(kind: str = "smile") -> Image.Image:
    im = _canvas()
    d = ImageDraw.Draw(im)
    if kind == "smile":
        d.arc(_box(120, 150, 26, 17), 20, 160, fill=P.MOUTH_LINE, width=int(3.0 * SS))
    elif kind == "open":
        d.ellipse(_box(120, 150, 17, 14), fill=P.MOUTH_LINE)
        d.ellipse(_box(120, 154, 11, 7), fill=(222, 132, 126, 255))
    elif kind == "small":
        d.ellipse(_box(120, 149, 8, 8), fill=P.MOUTH_LINE)
    elif kind == "flat":
        d.line([(int(111 * SS), int(149 * SS)), (int(129 * SS), int(149 * SS))],
               fill=P.MOUTH_LINE, width=int(3.0 * SS))
    elif kind == "o":
        d.ellipse(_box(120, 150, 15, 17), fill=P.MOUTH_LINE)
    return _down(im)


# ---------------------------------------------------------------- 一次性构建

def build_parts() -> dict[str, Image.Image]:
    return {
        "shadow": draw_shadow(),
        "tail": draw_tail(),
        "body": draw_body(),
        "head_shadow": draw_head_shadow(),
        "limbs": draw_limbs(),
        "head": draw_head(),
        "ear_l": draw_ear("l"),
        "ear_r": draw_ear("r"),
        "eye_l_open": draw_eye_open("l"),
        "eye_r_open": draw_eye_open("r"),
        "eye_l_half": draw_eye_half("l"),
        "eye_r_half": draw_eye_half("r"),
        "eye_l_closed": draw_eye_closed("l"),
        "eye_r_closed": draw_eye_closed("r"),
        "eye_l_happy": draw_eye_happy("l"),
        "eye_r_happy": draw_eye_happy("r"),
        "eye_l_squint": draw_eye_squint("l"),
        "eye_r_squint": draw_eye_squint("r"),
        "blush_l": draw_blush("l"),
        "blush_r": draw_blush("r"),
        "nose": draw_nose(),
        "mouth_smile": draw_mouth("smile"),
        "mouth_open": draw_mouth("open"),
        "mouth_small": draw_mouth("small"),
        "mouth_flat": draw_mouth("flat"),
        "mouth_o": draw_mouth("o"),
    }


LAYER_ORDER = ("shadow", "tail", "body", "head_shadow", "limbs", "ear_l", "ear_r", "head",
               "blush_l", "blush_r", "eye_l_open", "eye_r_open", "nose", "mouth_smile")


def compose_preview(parts: dict[str, Image.Image]) -> Image.Image:
    base = Image.new("RGBA", (SIZE, SIZE), P.BG)
    for name in LAYER_ORDER:
        base = Image.alpha_composite(base, parts[name])
    return base


if __name__ == "__main__":
    import os

    parts = build_parts()
    out = os.path.join(os.path.dirname(__file__), "..", "..", "assets")
    os.makedirs(out, exist_ok=True)
    for name, im in parts.items():
        im.save(os.path.join(out, f"{name}.png"))
    compose_preview(parts).convert("RGB").save(os.path.join(out, "preview_parts.png"))
    print("parts:", len(parts), "->", os.path.abspath(out))
