"""把 Clip 渲染成一帧 240×240 RGB 图（板子屏的最终形态）。"""
from __future__ import annotations

from PIL import Image

from .clip import ClipLibrary
from .rgb565 import to_rgb565_bytes

SCREEN = 240
BG = (250, 250, 248)  # 与旧 Compositor 一致的米白底


class ClipRenderer:
    """序列帧渲染器。一个实例同时只让一个 clip 驻留内存。"""

    def __init__(self, clips_root: str, bg: tuple[int, int, int] = BG, size: int = SCREEN) -> None:
        self.lib = ClipLibrary(clips_root)
        self.bg = bg
        self.size = size

    # ---- 主入口 ----

    def render(self, name: str, t: float) -> Image.Image:
        """取 name 在播放时间 t 处的一帧，合成到背景上。"""
        clip = self.lib.use(name)
        fg = clip.frame_at(t)
        if fg.size != (self.size, self.size):
            fg = fg.resize((self.size, self.size), Image.LANCZOS)
        canvas = Image.new("RGBA", (self.size, self.size), self.bg + (255,))
        canvas.alpha_composite(fg)
        return canvas.convert("RGB")

    def render_rgb565(self, name: str, t: float) -> bytes:
        """直接给板子的 115200 字节。"""
        return to_rgb565_bytes(self.render(name, t))

    # ---- 信息 ----

    def duration(self, name: str) -> float:
        return self.lib.meta(name).duration

    def is_loop(self, name: str) -> bool:
        return self.lib.meta(name).loop

    def names(self) -> list[str]:
        return self.lib.names()

    def unload(self) -> None:
        if self.lib.current is not None:
            self.lib.current.unload()
