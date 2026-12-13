"""序列帧动画（Clip）的加载与播放。

设计要点（按大哥要求）：
- 内存里只保留当前 clip 的帧。切换动画时先释放旧的再加载新的。
- 帧从磁盘懒加载，不预读全部。
- 播放逻辑与渲染解耦：Clip 只回答「第 t 秒该显示哪一帧」。
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

from PIL import Image


@dataclass
class ClipMeta:
    name: str
    frames: int
    fps: int = 24
    loop: bool = False
    duration_s: float = 0.0

    @property
    def duration(self) -> float:
        return self.duration_s or (self.frames / self.fps)


class Clip:
    """一个动画：元数据 + 按需加载的帧。"""

    def __init__(self, name: str, path: str, meta: ClipMeta) -> None:
        self.name = name
        self.path = path
        self.meta = meta
        self._frames: list[Image.Image] | None = None

    # ---- 帧访问 ----

    def load(self) -> None:
        """把整段帧读进内存（一个 clip 约 12MB）。"""
        if self._frames is not None:
            return
        frames = []
        for i in range(self.meta.frames):
            p = os.path.join(self.path, f"f{i:03d}.png")
            frames.append(Image.open(p).convert("RGBA"))
        self._frames = frames

    def unload(self) -> None:
        """释放帧，保留元数据。"""
        self._frames = None

    @property
    def loaded(self) -> bool:
        return self._frames is not None

    def frame(self, index: int) -> Image.Image:
        if self._frames is None:
            self.load()
        assert self._frames is not None
        idx = max(0, min(index, len(self._frames) - 1))
        return self._frames[idx]

    def frame_at(self, t: float) -> Image.Image:
        """按播放时间取帧；loop=True 时自动回绕。"""
        dur = self.meta.duration
        if self.meta.loop and dur > 0:
            t = t % dur
        else:
            t = min(t, max(0.0, dur - 1e-6))
        idx = int(t * self.meta.fps)
        return self.frame(idx)

    @property
    def finished(self) -> bool:
        return False  # 由播放器用 elapsed 判断


class ClipLibrary:
    """动画库：管理所有 clip，同一时刻只让一个 clip 驻留内存。

    用法：
        lib = ClipLibrary("/path/to/clips")
        clip = lib.use("yawn")      # 自动卸载上一个
        img = clip.frame_at(0.5)
    """

    def __init__(self, root: str) -> None:
        self.root = root
        self._metas: dict[str, ClipMeta] = {}
        self._current: Clip | None = None
        self._scan()

    def _scan(self) -> None:
        if not os.path.isdir(self.root):
            return
        for name in sorted(os.listdir(self.root)):
            d = os.path.join(self.root, name)
            if not os.path.isdir(d):
                continue
            files = [f for f in os.listdir(d) if f.startswith("f") and f.endswith(".png")]
            if not files:
                continue
            fps, loop = 24, False
            cfg = os.path.join(d, "clip.json")
            if os.path.exists(cfg):
                try:
                    with open(cfg) as f:
                        data = json.load(f)
                    fps = int(data.get("fps", 24))
                    loop = bool(data.get("loop", False))
                except Exception:
                    pass
            n = len(files)
            self._metas[name] = ClipMeta(name=name, frames=n, fps=fps, loop=loop,
                                         duration_s=round(n / fps, 3))

    # ---- 查询 ----

    def names(self) -> list[str]:
        return sorted(self._metas)

    def meta(self, name: str) -> ClipMeta:
        return self._metas[name]

    def has(self, name: str) -> bool:
        return name in self._metas

    @property
    def current(self) -> Clip | None:
        return self._current

    # ---- 切换（关键：先卸后载）----

    def use(self, name: str, keep: str | None = None) -> Clip:
        """切到 name，卸载除 keep 之外的所有已加载 clip。"""
        if name not in self._metas:
            raise KeyError(f"没有这个 clip: {name}（可用：{', '.join(self.names()[:6])}...）")
        if self._current is not None and self._current.name == name:
            return self._current
        # 先释放
        if self._current is not None and self._current.name != keep:
            self._current.unload()
        clip = Clip(name, os.path.join(self.root, name), self._metas[name])
        self._current = clip
        return clip
