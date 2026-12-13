"""食物系统：抛物线下落、落点判定、和宠物的交互状态。

坐标系统一用 240×240。宠物脚底 y=232，头部大致在 y=60-160。
"""
from __future__ import annotations

import math
import random

SCREEN = 240
GROUND_Y = 232
GRAVITY = 420.0  # 像素/秒²，越小掉得越慢

# 宠物可接住的食物落点区域（相对屏幕）
PET_X_RANGE = (50, 195)
PET_HEAD_Y_RANGE = (70, 125)    # 嘴的高度：张嘴接
PET_SIDE_Y_RANGE = (140, 200)   # 身体两侧：爪子接
PET_SIDE_X = ((55, 90), (155, 190))
GROUND_Y = 232


class Food:
    """一颗从屏幕顶部落下、飞向目标点的食物。

    垂直方向是纯自由落体（初速 0），水平方向匀速——
    这样食物只会往下走，不会先向上飞出屏幕。
    """

    def __init__(self, name: str, x0: float, y0: float,
                 tx: float, ty: float) -> None:
        self.name = name
        self.x0, self.y0 = x0, y0
        self.tx, self.ty = tx, ty
        # 下落时间由落差决定
        fall = max(1.0, ty - y0)
        self.flight = math.sqrt(2.0 * fall / GRAVITY)
        self.t = 0.0
        self.landed = False
        self.eaten = False
        self.vx = (tx - x0) / self.flight
        self.spin = random.uniform(-1.5, 1.5)

    def update(self, dt: float) -> None:
        if self.landed:
            return
        self.t += dt
        if self.t >= self.flight:
            self.t = self.flight
            self.landed = True

    @property
    def x(self) -> float:
        return self.x0 + self.vx * self.t

    @property
    def y(self) -> float:
        return self.y0 + 0.5 * GRAVITY * self.t * self.t

    def impact(self) -> str:
        """落地时的判定：head（嘴的高度）/ side（身体两侧）/ ground / miss。"""
        if not (PET_X_RANGE[0] <= self.tx <= PET_X_RANGE[1]):
            return "miss"
        if (PET_HEAD_Y_RANGE[0] <= self.ty <= PET_HEAD_Y_RANGE[1]
                and 100 <= self.tx <= 148):
            return "head"
        for lo, hi in PET_SIDE_X:
            if lo <= self.tx <= hi and PET_SIDE_Y_RANGE[0] <= self.ty <= PET_SIDE_Y_RANGE[1]:
                return "side"
        return "ground"


def choose_target(rng: random.Random, force: str | None = None) -> tuple[float, float, str]:
    """随机选一个落点。大部分食物落在附近地面，宠物主动去吃，而不是飞进嘴里。"""
    kind = force or rng.choices(["head", "side", "ground", "miss"],
                                weights=[15, 30, 50, 5])[0]
    if kind == "head":
        return rng.uniform(105, 145), rng.uniform(80, 120), kind
    if kind == "side":
        lo, hi = rng.choice(PET_SIDE_X)
        return rng.uniform(lo, hi), rng.uniform(150, 195), kind
    if kind == "ground":
        return rng.uniform(75, 175), GROUND_Y + rng.uniform(0, 2), kind
    return rng.choice([rng.uniform(15, 48), rng.uniform(198, 225)]), GROUND_Y, kind
