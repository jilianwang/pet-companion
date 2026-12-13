"""把食物图层贴到 RGB565 帧上（只改食物覆盖的矩形区域）。"""
from __future__ import annotations

import os

import numpy as np
from PIL import Image

SCREEN = 240


class FoodSprite:
    """预编码的食物：RGB565 像素 + alpha 掩码。"""

    def __init__(self, path: str) -> None:
        self.path = path
        im = Image.open(path).convert("RGBA")
        self.w, self.h = im.size
        a = np.asarray(im, dtype=np.int16)
        r, g, b, al = a[:, :, 0], a[:, :, 1], a[:, :, 2], a[:, :, 3]
        self.rgb565 = (((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)).astype("<u2")
        self.mask = al > 100


class FoodLayer:
    """管理食物素材加载与叠加。"""

    def __init__(self, food_dir: str) -> None:
        self.sprites: dict[str, FoodSprite] = {}
        if os.path.isdir(food_dir):
            for fn in sorted(os.listdir(food_dir)):
                if not fn.endswith(".png") or fn == "preview.png" or fn.endswith("_preview.png"):
                    continue
                name = fn[:-4]
                try:
                    self.sprites[name] = FoodSprite(os.path.join(food_dir, fn))
                except Exception:
                    continue

    def names(self) -> list[str]:
        return sorted(self.sprites)

    def blit(self, frame565: np.ndarray, name: str, cx: int, cy: int) -> np.ndarray:
        """把食物贴到 frame565（240×240 uint16）上，原地修改并返回。"""
        sprite = self.sprites.get(name)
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
