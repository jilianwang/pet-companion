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
from .render.warp import body_squash, head_nod, head_tilt

# 每个姿态的微动作：区域形变（头/身体），不是整图平移
# nod=点头 tilt=歪头 squash=缩一下
# 微动作暂时关闭：局部形变会让角色"橡皮泥化"，比静止更假。
# 真微动需要部件分层或序列帧，见 PROGRESS.md 的"微动作路线"。
MICRO_MOTION: dict = {}


# 每个姿态专属的微动作/微表情：不换姿势，只让局部动一下
STATE_MICRO = {
    "idle": ("idle_turn", "ear_down", "squint", "tail_swish", "eyes_wide"),   # look_side 已移除：眼珠斜看太古怪
    "curious": ("curious_squint", "curious_tail"),
    "happy": ("happy_ear", "happy_tail"),
    "annoyed": ("annoyed_squint",),   # 不耐烦不摇尾巴
    "cuddle": ("cuddle_tilt", "cuddle_tail"),
}

# 权重：表情类高频，甩尾巴低频（幅度大，太频繁会显怪）
MICRO_WEIGHTS = {"squint": 3, "idle_turn": 2, "ear_down": 2, "eyes_wide": 2, "tail_swish": 1,
                 "happy_tail": 2, "cuddle_tail": 2, "curious_tail": 2,
                 "curious_squint": 2, "happy_ear": 2, "annoyed_squint": 2, "cuddle_tilt": 2}
MICRO_GAP = (3.5, 8.5)
MICRO_LEN = (0.45, 0.9)


# 小动作的第二帧与周期：静态图换成两帧交替，才会真的"动"
ACT_ANIM = {
    "lick_paw": ("lick_paw_b", 0.62),
    "scratch_ear": ("scratch_ear_b", 0.34),
}


# 待命时随机插入的小动作（活物感的关键：状态内部要会自己干别的事）
ACTS = ("scratch_ear", "lick_paw")
ACT_GAP = (28.0, 55.0)      # 两次小动作的间隔
ACT_LEN = (2.2, 3.2)       # 小动作持续时长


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
        self._next_arbitrate = -1.0   # -1 = 首次 tick 再排，避免一启动就切脸
        # 表演参数：每次进入状态时重新随机，同一个状态不会每次都一模一样
        self._perf = {"bp": 1.0, "ba": 1.0, "mf": 1.0}
        self._act_pose = None
        self._act_until = 0.0
        self._act_start = 0.0
        self._next_act_at = -1.0   # -1 = 还没初始化，第一次 tick 时再排
        self._micro_name = None
        self._micro_until = 0.0
        self._micro_start = 0.0
        self._next_micro_at = -1.0              # 下次姿态仲裁时间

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
            self._perf = {
                "bp": self.rng.uniform(0.86, 1.14),   # 呼吸周期
                "ba": self.rng.uniform(0.88, 1.18),   # 呼吸幅度
                "mf": self.rng.uniform(0.85, 1.18),   # 微动频率
            }
            self._pose = self._choose_pose()

        # 待命时每 0.35-0.6 秒仲裁一次姿态
        # 仲裁必须等过渡走完再切，否则 0.45 秒的过渡被 0.35 秒的仲裁打断 =
        # 看起来就是"眼睛突然斜一下"的抽搐感
        if self._next_arbitrate < 0:
            self._next_arbitrate = now + self.rng.uniform(1.2, 2.6)
        if (self.behavior.state == State.IDLE and self._wake_stage is None
                and now >= self._next_arbitrate
                and self.compositor.t >= 1.0):
            self._arbitrate_idle(now)
            self._next_arbitrate = now + self.rng.uniform(1.6, 3.2)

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
            period, breath_amp = 10.5, 3.0       # 趴着睡：更慢更深
        elif self._pose == "happy":
            # 笑得喘气：快而浅，不是平时的呼吸
            period, breath_amp = 1.35, 3.0
        else:
            period = 5.8 + (1.0 - self.mood.energy) * 3.0
            breath_amp = 2.1
        period *= self._perf["bp"]
        breath_amp *= self._perf["ba"]
        phase = ((now % period) / period) if period > 0 else 0.0
        breath = math.sin(2.0 * math.pi * phase)
        blink = self.behavior.blink_progress(now)

        # 小动作：待命时自己挠挠耳朵、舔舔爪子
        if self._next_act_at < 0:
            self._next_act_at = now + self.rng.uniform(*ACT_GAP)
        if (self.behavior.state == State.IDLE and self._act_pose is None
                and now >= self._next_act_at):
            self._act_pose = self.rng.choice(ACTS)
            self._act_start = now
            self._act_until = now + self.rng.uniform(*ACT_LEN)
            self._next_act_at = now + self.rng.uniform(*ACT_GAP)
            self._pose = self._act_pose
        elif self._act_pose is not None:
            if now >= self._act_until:
                self._act_pose = None
                self._pose = self._choose_pose()
            else:
                self._pose = self._act_pose

        # 小动作不是静态图：两帧来回混合（舔爪 0.62s / 挠耳 0.34s）
        micro = 0.0
        micro_name = None
        _anim = ACT_ANIM.get(self._act_pose)
        if _anim is not None:
            _variant, _period = _anim
            ph = 2.0 * math.pi * (now - self._act_start) / _period
            micro = (math.sin(ph) + 1.0) * 0.5 * 0.95
            micro_name = _variant
        if self._next_micro_at < 0:
            self._next_micro_at = now + self.rng.uniform(*MICRO_GAP)
        _cands = STATE_MICRO.get(self._pose, ())
        if (_cands and self._micro_name is None and now >= self._next_micro_at
                and self.compositor.t >= 1.0):
            names = list(_cands)
            weights = [MICRO_WEIGHTS.get(n, 2) for n in names]
            self._micro_name = self.rng.choices(names, weights=weights, k=1)[0]
            self._micro_start = now
            self._micro_until = now + self.rng.uniform(*MICRO_LEN)
            self._next_micro_at = now + self.rng.uniform(*MICRO_GAP)
        if self._micro_name is not None:
            if now >= self._micro_until:
                self._micro_name = None
            else:
                span = max(0.001, self._micro_until - self._micro_start)
                x = (now - self._micro_start) / span
                # 三角包络：淡入淡出
                env = x * 2 if x < 0.5 else (1 - x) * 2
                micro = max(0.0, min(1.0, env)) * 0.9

        img = self.compositor.render(
            self._pose, dt=dt, breath=breath, dx=0.0, dy=0.0, blink=blink,
            breath_amp=breath_amp, micro=micro,
            micro_name=(micro_name or (self._micro_name if self._micro_name else None)),
        )
        return self._apply_micro(img, now)

    def _apply_micro(self, img, now: float):
        """微动作 = 局部形变。头动、身体动，但整张图的坐标不动。"""
        motion = MICRO_MOTION.get(self._pose)
        if not motion:
            return img
        kind, amp, freq = motion
        val = math.sin(2.0 * math.pi * freq * now) * amp
        if kind == "nod":
            return head_nod(img, val)
        if kind == "tilt":
            return head_tilt(img, val)
        if kind == "squash":
            return body_squash(img, abs(val))
        return img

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
