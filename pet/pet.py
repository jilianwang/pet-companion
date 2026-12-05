"""Pet 门面：把心情、记忆、行为、动画、渲染串成一条流水线。"""
from __future__ import annotations

import random

from PIL import Image

from .core.behavior import Behavior, State
from .core.clock import Clock, RealClock
from .core.memory import Memory
from .core.mood import Mood
from .render.animator import Animator
from .render.compositor import Compositor


class Pet:
    def __init__(self, clock: Clock | None = None, seed: int | None = 20261206) -> None:
        self.clock = clock or RealClock()
        self.rng = random.Random(seed)
        self.mood = Mood()
        self.memory = Memory()
        self.behavior = Behavior(self.rng)
        self.animator = Animator()
        self.compositor = Compositor()
        self.last_now = self.clock.now()

    def press(self, key: str) -> dict:
        now = self.clock.now()
        return self.behavior.on_key(key, now, self.mood, self.memory)

    def tick(self, dt: float | None = None, now: float | None = None) -> Image.Image:
        if now is None:
            now = self.clock.now()
        if dt is None:
            dt = max(0.0, now - self.last_now)
        self.last_now = now
        self.mood.tick(dt)
        self.behavior.tick(now, dt, self.mood, self.memory)
        params = self.animator.compute(now, self.behavior, self.mood)
        return self.compositor.render(params)

    # ---- 调试便利 ----

    def force_state(self, state: State, now: float | None = None) -> None:
        now = now if now is not None else self.clock.now()
        self.behavior.state = state
        self.behavior.entry_at = now
        self.behavior.state_until = now + 1e6
        self.behavior.last_event_at = now

    def snapshot(self) -> dict:
        return {
            "mood": self.mood.snapshot(),
            "behavior": self.behavior.snapshot(),
            "memory": self.memory.snapshot(),
        }
