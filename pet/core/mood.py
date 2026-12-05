"""心情系统：连续值，只管数学演化，不做决策。"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .params import clamp


@dataclass
class Mood:
    """四维连续心情。所有值域 0..1。

    设计要点：
    - 没有"饥饿/健康"这类需要玩家维护的数值（没有生死）
    - energy 只会让它变困，不会让它死
    - irritation 是唯一"负面"维度，但也只是让它暂时不想理人
    """

    energy: float = 0.85       # 精力：随时间下降，睡觉/被摸恢复
    curiosity: float = 0.55    # 好奇：有刺激上升，随时间衰减
    closeness: float = 0.15    # 亲近：互动累积，慢衰减（跨会话保留由 Memory 负责）
    irritation: float = 0.0    # 烦躁：连击上升，快衰减

    # 连击计数（不参与序列化语义，仅内部用）
    combo: int = 0
    last_touch_at: float | None = None

    _history: list = field(default_factory=list, repr=False)

    # ---- 参数 ----
    ENERGY_DECAY = 0.0020      # 每秒，60s -> -0.12
    IRRITATION_TAU = 20.0      # 秒
    CLOSENESS_TAU = 600.0      # 秒
    CURIOUSITY_TAU = 180.0     # 秒
    COMBO_WINDOW = 1.5         # 秒，连击判定窗口

    def tick(self, dt: float) -> None:
        """时间推进（不含睡眠恢复）。"""
        dt = max(0.0, float(dt))
        if dt == 0.0:
            return
        self.energy = clamp(self.energy - self.ENERGY_DECAY * dt)
        self.irritation = clamp(self.irritation * math.exp(-dt / self.IRRITATION_TAU))
        self.closeness = clamp(self.closeness * math.exp(-dt / self.CLOSENESS_TAU))
        self.curiosity = clamp(self.curiosity * math.exp(-dt / self.CURIOUSITY_TAU))
        self._history.append((dt, self.energy, self.irritation))
        self._history = self._history[-64:]

    def sleep_restore(self, dt: float) -> None:
        """睡眠中恢复精力。"""
        self.energy = clamp(self.energy + 0.0060 * max(0.0, float(dt)))

    def on_touch(self, now: float) -> float:
        """被按/被摸。返回本次增加的烦躁值（用于日志与断言）。"""
        if self.last_touch_at is not None and (now - self.last_touch_at) < self.COMBO_WINDOW:
            self.combo = min(self.combo + 1, 8)
        else:
            self.combo = 0
        self.last_touch_at = now

        inc = 0.06 + 0.06 * self.combo
        self.irritation = clamp(self.irritation + inc)
        self.curiosity = clamp(self.curiosity + 0.10)
        self.closeness = clamp(self.closeness + 0.04)
        self.energy = clamp(self.energy + 0.01)
        return inc

    def on_loud_sound(self) -> None:
        """突然的大声（未来接麦克风）。"""
        self.irritation = clamp(self.irritation + 0.20)
        self.curiosity = clamp(self.curiosity + 0.15)

    def on_startle(self) -> None:
        self.curiosity = clamp(self.curiosity + 0.25)
        self.irritation = clamp(self.irritation + 0.10)

    # ---- 派生 ----

    def derived(self) -> str:
        """无滞回的瞬时倾向，Behavior 层负责滞回。"""
        if self.irritation >= 0.60:
            return "annoyed"
        if self.energy <= 0.22:
            return "sleepy"
        if self.closeness >= 0.60:
            return "affectionate"
        if self.curiosity >= 0.70:
            return "curious"
        return "neutral"

    def snapshot(self) -> dict:
        return {
            "energy": round(self.energy, 4),
            "curiosity": round(self.curiosity, 4),
            "closeness": round(self.closeness, 4),
            "irritation": round(self.irritation, 4),
        }
