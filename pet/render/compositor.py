"""图层合成器：把 AnimParams 变成一张 240x240 的 RGB 图。"""
from __future__ import annotations

from PIL import Image

from ..core.params import AnimParams
from . import palette as P
from . import sprites


class Compositor:
    def __init__(self, parts: dict[str, Image.Image] | None = None, size: int = 240) -> None:
        self.size = size
        self.parts = parts or sprites.build_parts()
        self.bg = P.BG[:3]

    # ---- 图层准备 ----

    def _prep(self, layer: Image.Image, dx: float = 0.0, dy: float = 0.0,
              sx: float = 1.0, sy: float = 1.0, rot: float = 0.0):
        bbox = layer.getbbox()
        if not bbox:
            return None
        cropped = layer.crop(bbox)
        cx = (bbox[0] + bbox[2]) / 2.0
        cy = (bbox[1] + bbox[3]) / 2.0
        if sx != 1.0 or sy != 1.0:
            nw = max(1, int(round(cropped.width * sx)))
            nh = max(1, int(round(cropped.height * sy)))
            cropped = cropped.resize((nw, nh), Image.BICUBIC)
        if rot:
            cropped = cropped.rotate(rot, resample=Image.BICUBIC, expand=True)
        x = cx - cropped.width / 2.0 + dx
        y = cy - cropped.height / 2.0 + dy
        return cropped, int(round(x)), int(round(y))

    def _blit(self, base: Image.Image, spec) -> Image.Image:
        if spec is None:
            return base
        img, x, y = spec
        base.paste(img, (x, y), img)
        return base

    # ---- 五官选择 ----

    def _eye(self, side: str, p: AnimParams) -> Image.Image:
        if p.eye_shape == "happy":
            return self.parts[f"eye_{side}_happy"]
        if p.eye_shape == "squint":
            return self.parts[f"eye_{side}_squint"]
        closed = max(1.0 - p.eye_open, p.blink)
        if closed > 0.85:
            return self.parts[f"eye_{side}_closed"]
        if closed > 0.35:
            return self.parts[f"eye_{side}_half"]
        return self.parts[f"eye_{side}_open"]

    def _mouth(self, p: AnimParams) -> Image.Image:
        if p.eye_open < 0.2 and p.mouth == "small":
            return self.parts["mouth_small"]
        key = f"mouth_{p.mouth}"
        return self.parts.get(key, self.parts["mouth_smile"])

    # ---- 主渲染 ----

    def render(self, p: AnimParams) -> Image.Image:
        img = Image.new("RGB", (self.size, self.size), self.bg)

        bx = p.body_dx
        by = p.body_dy
        hx = bx + p.head_dx
        hy = by + p.head_dy

        # 影子
        img = self._blit(img, self._prep(self.parts["shadow"], bx * 0.35, 0))
        # 尾巴（在身体后）
        img = self._blit(img, self._prep(self.parts["tail"], bx, by, 1, 1, p.tail_rot))
        # 身体（呼吸缩放）
        img = self._blit(img, self._prep(self.parts["body"], bx, by,
                                         p.breath_scale_x, p.breath_scale_y))
        # 头压出的阴影
        img = self._blit(img, self._prep(self.parts["head_shadow"], hx * 0.9, by))
        # 四肢
        img = self._blit(img, self._prep(self.parts["limbs"], bx, by))
        # 耳朵（在头后）
        img = self._blit(img, self._prep(self.parts["ear_l"], hx, hy, 1, 1, p.ear_l_rot))
        img = self._blit(img, self._prep(self.parts["ear_r"], hx, hy, 1, 1, p.ear_r_rot))
        # 头
        img = self._blit(img, self._prep(self.parts["head"], hx, hy))
        # 腮红
        if p.blush > 0.45:
            img = self._blit(img, self._prep(self.parts["blush_l"], hx, hy))
            img = self._blit(img, self._prep(self.parts["blush_r"], hx, hy))
        # 眼睛（跟随注视方向）
        ex = p.look_x * 6.0
        ey = p.look_y * 3.0
        img = self._blit(img, self._prep(self._eye("l", p), hx + ex, hy + ey))
        img = self._blit(img, self._prep(self._eye("r", p), hx + ex, hy + ey))
        # 鼻子、嘴
        img = self._blit(img, self._prep(self.parts["nose"], hx, hy))
        img = self._blit(img, self._prep(self._mouth(p), hx, hy))
        return img
