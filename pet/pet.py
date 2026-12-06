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

# 每个姿态的微动作：kind, 幅度(px), 频率(Hz)
# sway=慢速左右晃 / shake=高频抖 / bounce=弹跳 / lean=前后倾
MICRO_MOTION = {
    "idle":      ("sway",   2.0, 0.30),
    "curious":   ("lean",   1.6, 0.55),
    "happy":     ("bounce", 2.4, 2.20),
    "annoyed":   ("shake",  1.2, 2.80),
    "cuddle":    ("sway",   2.6, 0.65),
    "sleep":     ("nod",    0.0, 0.00),
    "sleep_flat":("nod",    0.0, 0.00),
    "startled":  ("shake",  1.6, 5.00),
}


# 行为状态 -> 基础姿态
POSE_MAP = {
    State.IDLE: "idle",
    State.LOOK: "curious",
    State.CURIOUS: "curious",
    State.HAPPY: "happy",
    State.ANNOYED: "annoyed",
    State.SLEEP: "sleep",
    State.YAWN: "idle",   # 没有打哈欠素材，别突然坐下
    State.STARTLED: "startled",
    State.CUDDLE: "cuddle",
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
        self._flat_at: float | None = None      # 何时从坐转为趴
        self._wake_stage: str | None = None     # 醒来时的中转姿态
        self._wake_at: float = 0.0
        self._next_arbitrate = 0.0              # 下次姿态仲裁时间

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

    # ---------- 姿态仲裁 ----------

    def _arbitrate_idle(self, now: float) -> None:
        """待命时按心情打分选姿态：候选算分 -> 最高分 -> 滞回 -> 随机扰动。"""
        m = self.mood
        cands = {
            "idle": 0.45,
            "curious": 0.55 * m.curiosity,
            "cuddle": 0.95 * m.closeness if m.irritation < 0.35 else 0.0,
            "annoyed": 0.90 * m.irritation,
            # sleep 不参与仲裁：睡眠由行为状态机统一管，避免"坐着闭眼但状态还是待命"
        }
        # 随机扰动：同一动机下也不重复同一个动作
        for k in list(cands):
            cands[k] *= 1.0 + self.rng.uniform(-0.18, 0.18)
        best = max(cands, key=cands.get)
        # 滞回：新候选要明显高于当前才切
        if best != self._pose and cands.get(best, 0.0) < cands.get(self._pose, 0.0) + 0.15:
            return
        self._pose = best if cands.get(best, 0.0) >= 0.25 else "idle"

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

        # ② 从趴睡醒来：趴 → 坐 → 站，两段过渡，不瞬移
        if (self._pose == "sleep_flat" and self.behavior.state != State.SLEEP
                and self._wake_stage is None):
            self._wake_stage = "sit"
            self._wake_at = now + 0.6
            self._pose = "sleep"

        if self._wake_stage == "sit":
            if now >= self._wake_at:
                self._wake_stage = None
                self._pose = POSE_MAP.get(self.behavior.state, "idle")
        elif self.behavior.state != self._last_state:
            self._last_state = self.behavior.state
            self._pose = self._choose_pose()

        # 待命时每 0.35-0.6 秒仲裁一次姿态
        if (self.behavior.state == State.IDLE and self._wake_stage is None
                and now >= self._next_arbitrate):
            self._arbitrate_idle(now)
            self._next_arbitrate = now + self.rng.uniform(0.35, 0.6)

        # ⑥ 睡眠两阶段：坐 18-26 秒后趴下（随机，别掐点）
        if self.behavior.state == State.SLEEP:
            if self._pose == "sleep":
                if self._flat_at is None:
                    self._flat_at = now + self.rng.uniform(18.0, 26.0)
                elif now >= self._flat_at:
                    self._pose = "sleep_flat"
        else:
            self._flat_at = None

        # 呼吸：按姿态区分节奏与幅度
        if self._pose == "sleep_flat":
            period, breath_amp = 8.5, 3.2       # 趴着睡：更慢更深
        else:
            period = 4.0 + (1.0 - self.mood.energy) * 2.5
            breath_amp = 2.6
        phase = ((now % period) / period) if period > 0 else 0.0
        breath = math.sin(2.0 * math.pi * phase)
        dx = 0.0
        dy = 0.0

        # 微动作：每个姿态有自己的小动作
        motion = MICRO_MOTION.get(self._pose)
        if motion:
            kind, amp, freq = motion
            ph = 2.0 * math.pi * freq * now
            if kind == "sway":
                dx = amp * math.sin(ph)
            elif kind == "shake":
                dx = amp * math.sin(ph)
                dy = amp * 0.35 * math.cos(ph * 1.7)
            elif kind == "bounce":
                dy = -amp * abs(math.sin(ph))
            elif kind == "lean":
                dy = amp * 0.5 * math.sin(ph)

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
