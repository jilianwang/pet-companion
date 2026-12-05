"""可注入时钟：所有时间逻辑必须通过它，禁止直接 time.time()。"""
from __future__ import annotations

import time


class Clock:
    """时间源接口。"""

    def now(self) -> float:
        raise NotImplementedError


class RealClock(Clock):
    """单调时钟，起点归零。"""

    def __init__(self) -> None:
        self._t0 = time.monotonic()

    def now(self) -> float:
        return time.monotonic() - self._t0


class FakeClock(Clock):
    """测试用时钟，手动推进。"""

    def __init__(self, start: float = 0.0) -> None:
        self.t = float(start)

    def now(self) -> float:
        return self.t

    def advance(self, dt: float) -> float:
        self.t += float(dt)
        return self.t
