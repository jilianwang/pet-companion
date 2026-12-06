"""Pet 门面：把心情、记忆、行为、动画、渲染串成一条流水线。"""
from __future__ import annotations

import math
import random

from PIL import Image

from .core.behavior import Behavior, State
from .core.clock import Clock, RealClock
from .core.memory import Memory
from .core.mood import Mood
from .render.animator import Animator
from .render.photo import PoseRenderer

# 行为状态 -> 基础姿态
POSE_MAP = {
    State.IDLE: "idle",
    State.LOOK: "curious",
    State.CURIOUS: "curious",
    State.HAPPY: "happy",
    State.ANNOYED: "annoyed",
    State.SLEEP: "sleep",
    State.YAWN: "sleep",
}


class Pet:
    def __init__(self, clock: Clock | None = None, seed: int | None = 20261206) -> None:
        self.clock = clock or RealClock()
        self.rng = random.Random(seed)
        self.mood = Mood()
        self.memory = Memory()
        self.behavior = Behavior(self.rng)
        self.animator = Animator()
        self.compositor = PoseRenderer()
        self.last_now = self.clock.now()

        self._pose = "idle"
        self._last_state = State.IDLE

    # ---------- 姿态选择 ----------

    def _choose_pose(self) -> str:
        """状态变化时选一次，避免每帧抖动。"""
        st = self.behavior.state
        pose = POSE_MAP.get(st, "idle")

        # 亲密度高：开心时可能撒娇，安静时偶尔凑过来
        if st == State.HAPPY and self.mood.closeness > 0.65 and self.rng.random() < 0.50:
            pose = "cuddle"
        elif st == State.IDLE and self.mood.closeness > 0.80 and self.rng.random() < 0.15:
            pose = "cuddle"

        # 烦躁：待命时可能干脆摆臭脸
        if st == State.IDLE and self.mood.irritation > 0.45 and self.rng.random() < 0.45:
            pose = "annoyed"

        return pose

    # ---------- 输入 ----------

    def press(self, key: str) -> dict:
        now = self.clock.now()
        return self.behavior.on_key(key, now, self.mood, self.memory)

    # ---------- 每帧 ----------

    def tick(self, dt: float | None = None, now: float | None = None) -> Image.Image:
        if now is None:
            now = self.clock.now()
        if dt is None:
            dt = max(0.0, now - self.last_now)
        self.last_now = now

        self.mood.tick(dt)
        self.behavior.tick(now, dt, self.mood, self.memory)

        if self.behavior.state != self._last_state:
            self._last_state = self.behavior.state
            self._pose = self._choose_pose()

        # 睡眠两阶段：先坐着打盹，睡沉了趴下
        if (self.behavior.state == State.SLEEP and self._pose == "sleep"
                and now - self.behavior.entry_at > 20.0):
            self._pose = "sleep_flat"

        # 呼吸：按姿态区分节奏与幅度
        if self._pose == "sleep_flat":
            period, breath_amp = 6.5, 2.2       # 趴着睡：慢一点，但看得出来
        else:
            period = 4.0 + (1.0 - self.mood.energy) * 2.5
            breath_amp = 2.6
        phase = ((now % period) / period) if period > 0 else 0.0
        breath = math.sin(2.0 * math.pi * phase)
        dx = 0.0   # 不做水平位移：呼吸是纵向的，左右晃会显得没对齐
        dy = 0.0

        blink = self.behavior.blink_progress(now)

        return self.compositor.render(
            self._pose, dt=dt, breath=breath, dx=dx, dy=dy, blink=blink,
            breath_amp=breath_amp,
        )

    # ---- 调试便利 ----

    def force_state(self, state: State, now: float | None = None) -> None:
        now = now if now is not None else self.clock.now()
        self.behavior.state = state
        self.behavior.entry_at = now
        self.behavior.state_until = now + 1e6
        self.behavior.last_event_at = now
        self._last_state = state
        self._pose = POSE_MAP.get(state, "idle")
        if hasattr(self.compositor, "target"):
            self.compositor.current = self._pose
            self.compositor.target = self._pose
            self.compositor.t = 1.0

    def snapshot(self) -> dict:
        return {
            "mood": self.mood.snapshot(),
            "behavior": self.behavior.snapshot(),
            "memory": self.memory.snapshot(),
            "pose": self._pose,
        }
