"""动画曲线：把 Behavior / Mood 翻译成可渲染的参数。

三条驱动信号：
1. 正弦波 —— 呼吸、摆尾、微晃（连续、永不停止）
2. 随机脉冲 —— 眨眼、抖耳（由 Behavior 调度）
3. 状态切换 —— 表情（HAPPY / ANNOYED / SLEEP / ...）
"""
from __future__ import annotations

import math

from ..core.behavior import State
from ..core.params import AnimParams, clamp


class Animator:
    def __init__(self) -> None:
        self.t0 = 0.0
        self.last_now: float | None = None
        self.look_x = 0.0
        self.look_y = 0.0

    def _dt(self, now: float) -> float:
        dt = 0.0 if self.last_now is None else max(0.0, now - self.last_now)
        self.last_now = now
        return dt

    def compute(self, now: float, behavior, mood) -> AnimParams:
        dt = self._dt(now)
        p = AnimParams()

        # ---- 呼吸 ----
        period = 4.0 + (1.0 - mood.energy) * 2.5
        phase = ((now - self.t0) % period) / period
        s = math.sin(2.0 * math.pi * phase)
        p.breath_phase = phase
        p.breath_scale_y = 1.0 + 0.035 * s
        p.breath_scale_x = 1.0 - 0.012 * s

        # ---- 微晃 / 摆尾（相位差是活物感的关键）----
        p.body_dx = 1.8 * math.sin(2.0 * math.pi * now / 7.0)
        p.head_dy = 1.2 * s - 1.0 * math.sin(2.0 * math.pi * now / 4.0 + 0.35)
        p.tail_rot = 12.0 * math.sin(2.0 * math.pi * now / 2.5 - 0.3)

        # ---- 注视方向（平滑追踪）----
        target = behavior.look_target if behavior.state == State.LOOK else 0.0
        k = min(1.0, 7.0 * dt) if dt else 0.0
        self.look_x += (target - self.look_x) * k
        p.look_x = clamp(self.look_x, -1.0, 1.0)
        p.head_dx = p.look_x * 2.2

        # ---- 眨眼（覆盖层）----
        p.blink = behavior.blink_progress(now)

        # ---- 状态表情 ----
        p.eye_open = 1.0
        p.eye_shape = "round"
        p.mouth = "smile"
        p.blush = 0.55
        p.ear_l_rot = 0.0
        p.ear_r_rot = 0.0

        st = behavior.state
        if st == State.HAPPY:
            p.eye_shape = "happy"
            p.mouth = "open"
            p.blush = 0.95
            # 原地小跳两下
            hop = abs(math.sin(2.0 * math.pi * now / 0.55))
            p.body_dy = -8.0 * hop
            p.squash = 1.0 + 0.03 * (1.0 - hop)
            p.tail_rot += 12.0
        elif st == State.ANNOYED:
            p.eye_shape = "squint"
            p.mouth = "flat"
            p.blush = 0.35
            p.ear_l_rot = 10.0
            p.ear_r_rot = -10.0
            p.ear_droop = 0.8
            p.body_dx += 1.2 * math.sin(2.0 * math.pi * now / 0.12)
        elif st == State.SLEEP:
            p.eye_open = 0.0
            p.mouth = "small"
            p.blush = 0.3
            p.head_dy += 5.0
            p.body_dy = 1.0 * math.sin(2.0 * math.pi * now / 6.0)
        elif st == State.YAWN:
            t = max(0.0, now - behavior.entry_at)
            p.eye_open = 0.15
            p.mouth = "o"
            p.head_dy -= 3.0
            if t < 0.5:
                p.mouth_open = t / 0.5
            elif t < 1.4:
                p.mouth_open = 1.0
            else:
                p.mouth_open = max(0.0, 1.0 - (t - 1.4) / 0.8)
        elif st == State.CURIOUS:
            p.eye_open = 1.0
            p.mouth = "small"
            p.head_dy -= 2.5
            p.ear_l_rot = -6.0
            p.ear_r_rot = 6.0
        elif st == State.LOOK:
            p.mouth = "small" if abs(p.look_x) > 0.5 else "smile"

        # 眨眼 -> eye_open 下限
        p.eye_open = min(p.eye_open, 1.0 - p.blink)
        return p
