"""给 Board 加一条零转换的写入路径：直接写已编码好的 RGB565 字节。

原 show(img) 每帧要做 PIL → RGB565 转换（240×240 在 A53 上约 20-30ms），
24fps 的预算是 41.7ms，转换就吃掉一大半。这里绕过转换。
"""
from __future__ import annotations

from .board import Board


class BoardRaw(Board):
    def show_raw(self, data: bytes) -> None:
        if self.fb is None:
            self.fb = self._probe_fb()
        if self.fb is None:
            raise RuntimeError("no framebuffer found")
        expect = self.fb.width * self.fb.height * self.fb.bpp // 8
        if len(data) != expect:
            raise ValueError(f"帧数据长度 {len(data)} != 期望 {expect}")
        with open(self.fb.path, "r+b", buffering=0) as f:
            f.seek(0)
            f.write(data)
