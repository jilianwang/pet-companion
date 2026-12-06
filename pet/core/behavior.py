"""行为状态机：决定"此刻在做什么"。

六大活物原则在这里落地：
1. 慢一拍   —— 所有按键都进 pending 队列，延迟 120-220ms 才生效
2. 有盲区   —— 眨眼/打哈欠时收到的按键不会被"立刻"处理
3. 会拒绝   —— irritation >= 0.7 时按键被丢弃
4. 有惯性   —— 状态有最短持续时间，不会一闪而过
5. 记不清   —— 由 Memory 提供 recognition_delay
6. 会主动   —— idle 时按泊松过程自发眨眼/张望/打哈欠
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from enum import Enum

from .memory import Memory
from .mood import Mood


class State(str, Enum):
    IDLE = "idle"
    LOOK = "look"
    YAWN = "yawn"
    SLEEP = "sleep"
    HAPPY = "happy"
    ANNOYED = "annoyed"
    CURIOUS = "curious"
    STARTLED = "startled"
    CUDDLE = "cuddle"


@dataclass
class Pending:
    due_at: float
    kind: str
    payload: dict = field(default_factory=dict)


class Behavior:
    REJECT_THRESHOLD = 0.70
    MIN_DWELL = 1.2          # 状态最短停留（秒），防抖动
    RAPID_PRESS = 0.18       # 双击判定窗口
    # 主动性分级（借鉴 aibo：视线 / 走近 / 蹭）
    INITIATIVE_GAP = (20.0, 32.0)   # 每 20-32 秒判定一次
    L2_COOLDOWN = 480.0             # 二级主动：8 分钟
    L3_COOLDOWN = 1500.0            # 三级主动：25 分钟
    HESITATE_CHANCE = 0.08          # 按键后迟疑的概率
    HAPPY_ENTER = 0.30
    HAPPY_EXIT = 0.24

    # 行为层优先级：数值越小越优先
    STATE_PRIORITY = {
        State.STARTLED: 0,
        State.ANNOYED: 20,
        State.HAPPY: 30,
        State.CUDDLE: 30,
        State.LOOK: 40,
        State.CURIOUS: 40,
        State.YAWN: 60,
        State.SLEEP: 60,
        State.IDLE: 90,
    }
    ANNOYED_ENTER = 0.60
    ANNOYED_EXIT = 0.35
    IDLE_TO_SLEEP = 45.0
    BLINK_MEAN_GAP = 3.5
    BLINK_MIN_GAP = 1.2
    BLINK_MAX_GAP = 9.0
    BLINK_CLOSE = 0.08
    BLINK_HOLD = 0.02
    BLINK_OPEN = 0.12

    def __init__(self, rng: random.Random | None = None) -> None:
        self.rng = rng or random.Random()
        self.state = State.IDLE
        self.state_until: float | None = None
        self.pending: list[Pending] = []
        self.last_event_at = 0.0
        self.last_key_at: float | None = None
        self.next_initiative_at = 0.0
        self.last_l2_at = -1e9
        self.last_l3_at = -1e9
        self.entry_at = 0.0

        self.blink_start: float | None = None
        self.blink_events: list[float] = []
        self.next_blink_at = self._next_blink(0.0)
        self.next_idle_at = 0.0 + self.rng.uniform(4.0, 9.0)

        self.look_target = 0.0
        self.log: list[dict] = []

    # ---------- 输入 ----------

    def on_key(self, key: str, now: float, mood: Mood, memory: Memory) -> dict:
        """四键输入。返回本次调度摘要（便于测试与日志）。"""
        memory.record_interaction(now)
        rapid = self.last_key_at is not None and (now - self.last_key_at) < self.RAPID_PRESS
        self.last_key_at = now
        if rapid and self.state != State.STARTLED:
            self._enter(State.STARTLED, now, duration=1.2)
            self._log(now, "startled", reason="rapid_double_press")
            return {"delay": 0.05, "outcome": "startled"}
        was_sleeping = self.state == State.SLEEP
        if was_sleeping:
            # 被吵醒：有点起床气
            mood.irritation = min(1.0, mood.irritation + 0.12)
            self._enter(State.IDLE, now)
        self.last_event_at = now

        base = 0.12 + self.rng.uniform(0.0, 0.10)
        recog = memory.recognition_delay(now, self.rng)
        delay = base + recog + (0.25 if was_sleeping else 0.0)
        # 偶尔迟疑：太即时反而像程序
        if self.rng.random() < self.HESITATE_CHANCE:
            delay += self.rng.uniform(1.2, 2.0)
            self._log(now, "hesitate", extra=round(delay, 2))

        if recog > 0:
            gap = memory.gap_since_last(now) or 0.0
            self._log(now, "recognition_delay", gap_s=round(gap, 2), extra=round(recog, 3))

        if mood.irritation >= self.REJECT_THRESHOLD:
            self.pending.append(Pending(now + delay, "reject", {"key": key}))
            self._log(now, "key", key=key, queued="reject", delay=round(delay, 3))
            return {"delay": delay, "outcome": "reject"}

        self.pending.append(Pending(now + delay, "touch", {"key": key}))
        self._log(now, "key", key=key, queued="touch", delay=round(delay, 3))
        return {"delay": delay, "outcome": "touch"}

    # ---------- 时间推进 ----------

    def tick(self, now: float, dt: float, mood: Mood, memory: Memory) -> None:
        # 1) 处理到期的 pending（慢一拍在这里兑现）
        while self.pending and self.pending[0].due_at <= now:
            p = self.pending.pop(0)
            self._apply(p, now, mood, memory)

        # 2) 睡眠恢复 / 进入睡眠
        if self.state == State.SLEEP:
            mood.sleep_restore(dt)
        elif now - self.last_event_at > self.IDLE_TO_SLEEP:
            self._enter(State.SLEEP, now, duration=None)
            self._log(now, "enter_sleep", idle_s=round(now - self.last_event_at, 1))

        # 3) 状态超时回 idle；看完你之后，亲密度高可能主动凑过来
        if self.state != State.SLEEP and self.state_until is not None and now >= self.state_until:
            if (self.state in (State.LOOK, State.CURIOUS)
                    and mood.closeness > 0.55
                    and self.rng.random() < 0.35):
                self._enter(State.CUDDLE, now, duration=2.4)
                self._log(now, "follow_up", action="cuddle")
            else:
                self._enter(State.IDLE, now)

        # 3.5) 主动性分级：视线（L1，由自发行为实现）→ 凑近（L2）→ 撒娇（L3）
        if self.state == State.IDLE and now >= self.next_initiative_at:
            self.next_initiative_at = now + self.rng.uniform(*self.INITIATIVE_GAP)
            self._try_initiative(now, mood)

        # 4) 自发眨眼
        if now >= self.next_blink_at:
            self._trigger_blink(now)
            self.next_blink_at = self._next_blink(now)

        # 5) 自发小动作
        if self.state == State.IDLE and now >= self.next_idle_at:
            self._idle_action(now, mood)
            self.next_idle_at = now + self._next_idle_gap()

        # 6) 眨眼结束后清空
        if self.blink_start is not None and now - self.blink_start > self.blink_duration():
            self.blink_start = None

    # ---------- 内部 ----------

    def blink_duration(self) -> float:
        return self.BLINK_CLOSE + self.BLINK_HOLD + self.BLINK_OPEN

    def blink_progress(self, now: float) -> float:
        """0=睁 1=闭。返回当前闭眼程度。"""
        if self.blink_start is None:
            return 0.0
        t = now - self.blink_start
        if t < 0 or t > self.blink_duration():
            return 0.0
        if t < self.BLINK_CLOSE:
            p = t / self.BLINK_CLOSE
            return p * p  # ease-in
        t -= self.BLINK_CLOSE
        if t < self.BLINK_HOLD:
            return 1.0
        t -= self.BLINK_HOLD
        p = t / self.BLINK_OPEN
        return 1.0 - (p * p)  # ease-out

    def _trigger_blink(self, now: float) -> None:
        if self.state == State.SLEEP:
            return
        self.blink_start = now
        self.blink_events.append(now)
        self._log(now, "blink")
        # 20% 概率连眨两下
        if self.rng.random() < 0.2:
            self.next_blink_at = now + 0.28
        else:
            self.next_blink_at = self._next_blink(now)

    def _next_blink(self, now: float) -> float:
        g = self.rng.expovariate(1.0 / self.BLINK_MEAN_GAP)
        return now + min(max(g, self.BLINK_MIN_GAP), self.BLINK_MAX_GAP)

    def _next_idle_gap(self) -> float:
        g = self.rng.expovariate(1.0 / 8.0)
        return min(max(g, 3.0), 20.0)

    def _poisson_interval(self, mood: Mood) -> float:
        """指数分布间隔：自然的东西没有"固定节奏"。均值随心情变。"""
        mean = 7.0 * (1.0 - 0.35 * mood.curiosity) * (1.0 + 1.2 * (1.0 - mood.energy))
        mean = max(3.0, min(20.0, mean))
        gap = -mean * math.log(1.0 - self.rng.random())
        return max(1.5, gap)   # 最小间隔，避免两个动作挤一起

    def _try_initiative(self, now: float, mood: Mood) -> None:
        """主动找人：越亲近、越主动。冷却决定"多久能主动一次"。"""
        # L3：撒娇（25 分钟冷却，需要较高亲密度）
        if (now - self.last_l3_at > self.L3_COOLDOWN
                and mood.closeness > 0.55
                and mood.irritation < 0.4
                and self.rng.random() < 0.12):
            self._enter(State.CUDDLE, now, duration=2.6)
            self.last_l3_at = now
            self._log(now, "initiative_l3", action="cuddle")
            return
        # L2：好奇地凑近（8 分钟冷却）
        if (now - self.last_l2_at > self.L2_COOLDOWN
                and mood.irritation < 0.5
                and self.rng.random() < 0.25):
            self._enter(State.CURIOUS, now, duration=2.2)
            self.last_l2_at = now
            self._log(now, "initiative_l2", action="curious")

    def _idle_action(self, now: float, mood: Mood) -> None:
        """自发行为：概率随心情变化，不是固定表。"""
        w_look = 0.45 + 0.30 * mood.curiosity
        w_curious = 0.25 * mood.curiosity
        w_yawn = 0.20 + 0.50 * (1.0 - mood.energy)
        w_ear = 0.20
        w_none = 0.15
        total = w_look + w_curious + w_yawn + w_ear + w_none
        r = self.rng.random() * total

        if r < w_look:
            self.look_target = self.rng.choice([-1.0, -0.6, 0.6, 1.0])
            self._enter(State.LOOK, now, duration=self.rng.uniform(1.0, 2.2))
            self._log(now, "idle_look", target=round(self.look_target, 2))
        elif r < w_look + w_curious:
            self._enter(State.CURIOUS, now, duration=self.rng.uniform(1.5, 2.5))
            self._log(now, "idle_curious")
        elif r < w_look + w_curious + w_yawn:
            self._enter(State.YAWN, now, duration=2.2)
            self._log(now, "idle_yawn")
        elif r < w_look + w_curious + w_yawn + w_ear:
            self._log(now, "idle_ear_twitch")
        # 剩下的：什么都不做（有盲区、会发呆）

    def _apply(self, p: Pending, now: float, mood: Mood, memory: Memory) -> None:
        if p.kind == "reject":
            self._enter(State.ANNOYED, now, duration=1.4)
            memory.rejected_count += 1
            self._log(now, "reject", reason="irritation")
            return

        if p.kind == "touch":
            inc = mood.on_touch(now)
            memory.touches += 1
            self._log(now, "touch_applied", irritation_inc=round(inc, 3),
                      mood=mood.snapshot())
            if mood.irritation >= self.ANNOYED_ENTER:
                self._enter(State.ANNOYED, now, duration=1.8)
            elif mood.closeness >= (self.HAPPY_EXIT if self.state == State.HAPPY else self.HAPPY_ENTER):
                if mood.closeness > 0.70 and self.rng.random() < 0.45:
                    self._enter(State.CUDDLE, now, duration=2.4)
                else:
                    self._enter(State.HAPPY, now, duration=2.4)
            else:
                # 猫系默认：看你一眼，不一定凑过来
                self.look_target = 0.0
                self._enter(State.LOOK, now, duration=1.4)

    def _enter(self, state: State, now: float, duration: float | None = None) -> None:
        # 最小驻留：刚进状态 1.2 秒内，低优先级的新状态不许抢
        if (self.state != state
                and now - self.entry_at < self.MIN_DWELL
                and self.STATE_PRIORITY.get(state, 50) >= self.STATE_PRIORITY.get(self.state, 50)):
            return
        self.state = state
        self.entry_at = now
        self.state_until = None if duration is None else now + duration
        self._log(now, "enter_state", state=state.value)

    def _log(self, now: float, event: str, **kw) -> None:
        entry = {"t": round(now, 4), "event": event}
        entry.update(kw)
        self.log.append(entry)
        self.log = self.log[-400:]

    # ---------- 查询 ----------

    def recent_blink_intervals(self) -> list[float]:
        ev = self.blink_events
        return [round(ev[i + 1] - ev[i], 3) for i in range(len(ev) - 1)]

    def snapshot(self) -> dict:
        return {
            "state": self.state.value,
            "pending": len(self.pending),
            "blinks": len(self.blink_events),
            "look_target": self.look_target,
        }
