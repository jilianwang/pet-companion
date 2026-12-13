"""眨眼叠加：在呼吸循环上随机插入眨眼。

眨眼素材是完整角色帧，但只取眼睛区域贴到当前呼吸帧上，
避免整帧替换导致的姿势跳变。
"""
from __future__ import annotations

import glob
import os

import numpy as np
from PIL import Image, ImageFilter

# 眼睛区域（240x240 坐标系）：覆盖双眼及闭眼时的弯弧
# 实测瞳孔 y 77-88，左眼 x 42-99、右眼 x 100-159，留足余量
EYE_BOX = (34, 60, 174, 112)
# 眨眼素材的「完全睁眼」帧瞳孔比呼吸帧大，直接贴会让眼睛突然变大。
# 所以只取闭眼区段，且首尾与底帧做 alpha 融合。
BLINK_FROM = 5
BLINK_TO = 9
FADE_FRAMES = 2


class BlinkLayer:
    """眨眼素材 + 羽化 mask，负责把「闭眼」贴到任意底帧上。"""

    def __init__(self, blink_dir: str, fps: int = 24) -> None:
        self.fps = fps
        all_frames: list[Image.Image] = []
        for p in sorted(glob.glob(os.path.join(blink_dir, "*.png"))):
            all_frames.append(Image.open(p).convert("RGBA"))
        self.frames = all_frames[BLINK_FROM:BLINK_TO + 1]
        self.duration = len(self.frames) / fps if self.frames else 0.0
        self._mask = self._build_mask()
        print(f"眨眼: 用 b{BLINK_FROM:02d}-b{BLINK_TO:02d} 共 {len(self.frames)} 帧 / {self.duration:.2f}s")

    def _build_mask(self) -> Image.Image:
        """眼睛区域的羽化 mask：中间不透明，边缘渐隐。"""
        x0, y0, x1, y1 = EYE_BOX
        w, h = x1 - x0, y1 - y0
        m = Image.new("L", (w, h), 0)
        inner = Image.new("L", (w - 24, h - 24), 255)
        m.paste(inner, (12, 12))
        return m.filter(ImageFilter.GaussianBlur(9))

    def frame_at(self, t: float) -> tuple[Image.Image | None, float]:
        """返回（眨眼帧，融合权重 k）。k=0 完全用底帧，k=1 完全用眨眼帧。"""
        if not self.frames:
            return None, 0.0
        idx = min(len(self.frames) - 1, max(0, int(t * self.fps)))
        n = len(self.frames)
        k_in = min(1.0, (idx + 1) / (FADE_FRAMES + 1))
        k_out = min(1.0, (n - idx) / (FADE_FRAMES + 1))
        return self.frames[idx], min(k_in, k_out)

    def apply(self, base: Image.Image, t: float) -> Image.Image:
        """按 alpha 正确合成眨眼帧，再用 k 与底帧混合。

        注意不能用 Image.blend 直接混 RGBA——它会把 alpha 也混掉，
        导致角色外面的透明区变半透明（渲染成黑边）。
        """
        eye, k = self.frame_at(t)
        if eye is None:
            return base
        b = base.convert("RGBA")
        composed = Image.alpha_composite(b, eye.convert("RGBA"))
        return Image.blend(b, composed, max(0.0, min(1.0, k))).convert("RGB")


class BlinkScheduler:
    """决定什么时候眨眼：随机间隔，避免机械节奏。"""

    def __init__(self, rng, min_gap: float = 3.0, max_gap: float = 7.0) -> None:
        self.rng = rng
        self.min_gap = min_gap
        self.max_gap = max_gap
        self.next_at = rng.uniform(min_gap, max_gap)
        self.started_at: float | None = None

    def update(self, now: float) -> bool:
        """返回当前是否处于眨眼播放中。"""
        if self.started_at is not None:
            return True
        if now >= self.next_at:
            self.started_at = now
        return False

    def local_time(self, now: float) -> float:
        return now - (self.started_at or now)

    def finish(self, now: float, duration: float) -> None:
        if self.started_at is not None and now - self.started_at >= duration:
            self.started_at = None
            self.next_at = now + self.rng.uniform(self.min_gap, self.max_gap)
