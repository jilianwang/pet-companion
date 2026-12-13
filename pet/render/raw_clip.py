"""板子上的零解码播放器：直接读 RGB565 raw 写 framebuffer。

内存策略（按大哥要求）：
- 只保留当前 clip 的元数据，不预载全部帧
- 切换动画时立刻丢弃上一个 clip 的任何缓存
- 每次播放从磁盘读一帧（115KB，SD 卡读取 <5ms）
"""
from __future__ import annotations

import json
import os


class RawClip:
    def __init__(self, name: str, path: str, meta: dict) -> None:
        self.name = name
        self.path = path
        self.frames = int(meta.get("frames", 0))
        self.fps = int(meta.get("fps", 24))
        self.loop = bool(meta.get("loop", False))
        self.duration = self.frames / self.fps if self.fps else 0.0

    def frame_path(self, idx: int) -> str:
        return os.path.join(self.path, f"f{idx:03d}.raw")

    def frame_at(self, t: float) -> bytes:
        if self.loop and self.duration > 0:
            t = t % self.duration
        else:
            t = min(t, max(0.0, self.duration - 1e-6))
        idx = min(self.frames - 1, max(0, int(t * self.fps)))
        with open(self.frame_path(idx), "rb") as f:
            return f.read()


class RawClipLibrary:
    """同一时刻只有一个 clip 处于「已选中」状态，切换时旧的不再被引用。"""

    def __init__(self, root: str) -> None:
        self.root = root
        self.metas: dict[str, dict] = {}
        self._current: RawClip | None = None
        self._scan()

    def _scan(self) -> None:
        if not os.path.isdir(self.root):
            return
        for name in sorted(os.listdir(self.root)):
            d = os.path.join(self.root, name)
            if not os.path.isdir(d):
                continue
            cfg = os.path.join(d, "clip.json")
            if not os.path.exists(cfg):
                continue
            try:
                meta = json.load(open(cfg))
            except Exception:
                continue
            self.metas[name] = meta

    def names(self) -> list[str]:
        return sorted(self.metas)

    def has(self, name: str) -> bool:
        return name in self.metas

    def duration(self, name: str) -> float:
        m = self.metas.get(name)
        return (m["frames"] / m["fps"]) if m else 0.0

    def is_loop(self, name: str) -> bool:
        return bool(self.metas.get(name, {}).get("loop", False))

    @property
    def current(self) -> RawClip | None:
        return self._current

    def use(self, name: str) -> RawClip:
        if self._current is not None and self._current.name == name:
            return self._current
        if name not in self.metas:
            raise KeyError(f"no clip {name}")
        # 丢弃上一个 clip 的引用（它只持有元数据，不占帧内存）
        self._current = RawClip(name, os.path.join(self.root, name), self.metas[name])
        return self._current
