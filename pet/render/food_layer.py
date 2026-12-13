"""把食物图层贴到 RGB565 帧上（只改食物覆盖的矩形区域）。"""
from __future__ import annotations

import os
from typing import Optional

import numpy as np
from PIL import Image

SCREEN = 240
# 食物贴图边长（屏幕宽度的 20%）。AI 原图是 2048×2048 绿幕素材，
# 必须缩到这个尺度，否则会铺满整个屏幕，且每张 RGBA 转 int16 要占 32MB 内存。
FOOD_SIZE = 48
# 色键容差：与四角背景色的 RGB 欧氏距离小于该值的像素视为背景
KEY_TOLERANCE = 60.0


class FoodSprite:
    """预编码的食物：RGB565 像素 + alpha 掩码（已抠图并缩放到屏幕尺度）。"""

    def __init__(self, path: str, size: int = FOOD_SIZE) -> None:
        self.path = path
        im = Image.open(path).convert("RGBA")
        rgba = np.asarray(im, dtype=np.uint8)
        alpha = rgba[:, :, 3]
        # 已有透明像素说明素材已抠过图（例如本地预渲染的小图），不再做色键
        if alpha.min() != 0:
            rgba = _chroma_key(rgba)
        im = Image.fromarray(rgba, "RGBA")
        if im.size != (size, size):
            im = im.resize((size, size), Image.LANCZOS)
        self.w, self.h = im.size
        a = np.asarray(im, dtype=np.int16)
        r, g, b, al = a[:, :, 0], a[:, :, 1], a[:, :, 2], a[:, :, 3]
        self.rgb565 = (((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)).astype("<u2")
        self.mask = al > 100


def _chroma_key(rgba: np.ndarray, tolerance: float = KEY_TOLERANCE) -> np.ndarray:
    """把背景色（绿幕）附近的像素设为透明。

    背景色取全图量化后的众数，而不是四角像素——AI 生成的图常带一圈
    深色描边/边框，直接取角点会把边框当成背景，导致抠图几乎失效。
    """
    rgb = rgba[:, :, :3].astype(np.float32)
    flat = rgb.reshape(-1, 3)
    quant = (flat // 24).astype(np.int32)
    keys = quant[:, 0] * 10000 + quant[:, 1] * 100 + quant[:, 2]
    vals, counts = np.unique(keys, return_counts=True)
    bg = flat[keys == vals[counts.argmax()]].mean(axis=0)
    dist = np.sqrt(((rgb - bg) ** 2).sum(axis=2))
    out = rgba.copy()
    out[:, :, 3][dist < tolerance] = 0
    return out


class FoodLayer:
    """管理食物素材加载与叠加。

    懒加载：构造时只记文件路径，首次 blit 才解码并缓存，
    避免启动时为 6 张 2048×2048 PNG 付解码与内存代价。
    """

    def __init__(self, food_dir: str) -> None:
        self.paths: dict[str, str] = {}
        self.sprites: dict[str, FoodSprite] = {}
        if os.path.isdir(food_dir):
            for fn in sorted(os.listdir(food_dir)):
                if not fn.endswith(".png") or fn == "preview.png" or fn.endswith("_preview.png"):
                    continue
                self.paths[fn[:-4]] = os.path.join(food_dir, fn)

    def names(self) -> list[str]:
        return sorted(self.paths)

    def _sprite(self, name: str) -> Optional[FoodSprite]:
        sprite = self.sprites.get(name)
        if sprite is not None:
            return sprite
        path = self.paths.get(name)
        if path is None:
            return None
        try:
            sprite = FoodSprite(path)
        except Exception:
            return None
        self.sprites[name] = sprite
        return sprite

    def blit(self, frame565: np.ndarray, name: str, cx: int, cy: int) -> np.ndarray:
        """把食物贴到 frame565（240×240 uint16）上，原地修改并返回。"""
        sprite = self._sprite(name)
        if sprite is None:
            return frame565
        h, w = sprite.h, sprite.w
        x0 = int(cx - w / 2)
        y0 = int(cy - h / 2)
        # 与屏幕求交
        sx0, sy0 = max(0, -x0), max(0, -y0)
        sx1 = w - max(0, (x0 + w) - SCREEN)
        sy1 = h - max(0, (y0 + h) - SCREEN)
        if sx1 <= sx0 or sy1 <= sy0:
            return frame565
        dx0, dy0 = x0 + sx0, y0 + sy0
        region = frame565[dy0:dy0 + (sy1 - sy0), dx0:dx0 + (sx1 - sx0)]
        m = sprite.mask[sy0:sy1, sx0:sx1]
        src = sprite.rgb565[sy0:sy1, sx0:sx1]
        region[m] = src[m]
        return frame565
