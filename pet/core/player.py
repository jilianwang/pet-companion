"""播放核心：不依赖任何硬件。

板子入口和 headless 自测都用这一个类，区别只在 board 实现：
- BoardRaw    写 /dev/fb0
- VirtualBoard 收帧 + 注入脚本化按键
"""
from __future__ import annotations

import random

import numpy as np

from ..render.food import Food, choose_target
from ..render.food_layer import FoodLayer
from ..render.raw_clip import RawClipLibrary

BREATH = "idle_breath"
EVENTS = [
    "lick_paw", "scratch_ear", "look_around", "stretch", "yawn",
    "shake", "head_tilt", "sniff", "paw_tap", "hop", "sneeze",
    "chase_tail", "nuzzle", "roll", "face_wash",
]
FADE_SECONDS = 0.35
FADE_BY_CLIP = {"scratch_ear": 0.70, "sneeze": 0.70,
                "catch": 0.50, "eat": 0.50, "hit": 0.70}

KEY_ACTIONS = {
    "1": ["hop", "chase_tail", "nuzzle"],
    "3": ["roll", "face_wash", "lick_paw"],
    "4": ["paw_tap", "shake", "sneeze"],
}
# 按 2 = 喂食；保留好奇池供 5 号键（若以后有）
FEED_KEY = "2"

RAW_KEY_MAP = {
    "?105": "1", "?106": "2", "?30": "3", "?48": "4",
    "105": "1", "106": "2", "30": "3", "48": "4",
}


class Player:
    """一帧一帧推进的宠物播放器。"""

    def __init__(self, lib: RawClipLibrary, food_layer: FoodLayer,
                 fps: int = 24, seed: int | None = None,
                 force_target: str | None = None) -> None:
        self.lib = lib
        self.food_layer = food_layer
        self.fps = fps
        self.delay = 1.0 / fps
        self.rng = random.Random(seed)
        self.force_target = force_target

        self.t = 0.0
        self.event: str | None = None
        self.event_t = 0.0
        self.next_event_at = self.rng.uniform(6.0, 12.0)
        self.food: Food | None = None
        self.food_clear_at = 0.0
        self.pending_chain: str | None = None
        self.frames = 0
        self.log: list[str] = []
        self.stats = {"events": 0, "feeds": 0, "eaten": 0, "miss": 0}

    # ---------- 输入 ----------

    def press(self, raw_key: str) -> None:
        key = RAW_KEY_MAP.get(raw_key, raw_key)

        if key == FEED_KEY:
            if self.food is None and self.food_layer.names():
                name = self.rng.choice(self.food_layer.names())
                tx, ty, kind = choose_target(self.rng, self.force_target)
                self.food = Food(name, 24, 0, tx, ty)
                self.stats["feeds"] += 1
                self._log(f"喂食 {name} → 预计 {kind}")
            return

        pool = KEY_ACTIONS.get(key)
        if not pool:
            self._log(f"key {raw_key} 未映射")
            return
        candidates = [a for a in pool if self.lib.has(a)]
        if not candidates:
            return
        self._start_event(self.rng.choice(candidates),
                          f"[key {raw_key}→{key}]")

    # ---------- 推进 ----------

    def step(self) -> bytes:
        self.t += self.delay
        dt = self.delay

        # 食物
        if self.food is not None:
            self.food.update(dt)
            if self.food.landed and not self.food.eaten:
                self.food.eaten = True
                kind = self.food.impact()
                self.food_clear_at = self.t + 0.32
                if kind == "miss":
                    self.stats["miss"] += 1
                    self._log(f"食物飞偏了（{kind}）")
                else:
                    self.stats["eaten"] += 1
                    if kind == "head" and self.lib.has("catch"):
                        # 食物落在嘴的高度 → 张嘴接，接住后接着吃
                        self._start_event("catch", "张嘴接住")
                        self.pending_chain = "eat" if self.lib.has("eat") else None
                    elif kind == "side" and self.lib.has("catch_paw"):
                        # 食物落在身体侧面 → 抬爪子去够
                        self._start_event("catch_paw", "伸爪去接")
                    elif self.lib.has("eat_ground"):
                        # 落在地上 → 低头啄食
                        self._start_event("eat_ground", "低头吃地上的")
                    elif self.lib.has("hit"):
                        self._start_event("hit", f"被砸到（{kind}）")
            elif self.food.eaten and self.t >= self.food_clear_at:
                self.food = None

        # 自发事件
        if self.event is None and self.t >= self.next_event_at:
            pool = [e for e in EVENTS if self.lib.has(e)] or [BREATH]
            self._start_event(self.rng.choice(pool), "自发")

        # 取帧
        if self.event is not None:
            self.event_t += dt
            if self.event_t >= self.lib.duration(self.event):
                self._log(f"结束 {self.event}")
                self.event = None
                if self.pending_chain and self.lib.has(self.pending_chain):
                    chain = self.pending_chain
                    self.pending_chain = None
                    self._start_event(chain, "接着")
                else:
                    self.pending_chain = None
                    self.next_event_at = self.t + self.rng.uniform(10.0, 22.0)
            else:
                data = self.lib.use(self.event).frame_at(self.event_t)
                self.frames += 1
                return self._composite(data)

        data = self.lib.use(BREATH).frame_at(self.t)
        self.frames += 1
        return self._composite(data)

    # ---------- 内部 ----------

    def _start_event(self, name: str, reason: str) -> None:
        self.event = name
        self.event_t = 0.0
        self.next_event_at = self.t + self.rng.uniform(10.0, 22.0)
        self.stats["events"] += 1
        self._log(f"{reason} → {name}")

    def _composite(self, raw: bytes) -> bytes:
        if self.food is None or self.food.eaten:
            return raw
        arr = np.frombuffer(raw, dtype="<u2").reshape(240, 240).copy()
        self.food_layer.blit(arr, self.food.name, int(self.food.x), int(self.food.y))
        return arr.tobytes()

    def _log(self, msg: str) -> None:
        line = f"[{self.t:6.1f}s] {msg}"
        self.log.append(line)
        print(line, flush=True)
