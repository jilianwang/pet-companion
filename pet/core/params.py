"""动画参数：行为层与渲染层之间唯一的契约。"""
from __future__ import annotations

from dataclasses import dataclass, field


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else hi if v > hi else v


@dataclass
class AnimParams:
    """一帧的全部可动参数。渲染层只认这些值。"""

    # 呼吸
    breath_phase: float = 0.0          # 0..1 循环相位
    breath_scale_y: float = 1.0        # 0.98..1.02
    breath_scale_x: float = 1.0

    # 整体位移
    body_dx: float = 0.0
    body_dy: float = 0.0

    # 头部
    head_dx: float = 0.0
    head_dy: float = 0.0
    head_rot: float = 0.0              # 角度
    head_tilt: float = 0.0             # 歪头（视觉上=旋转）

    # 耳朵
    ear_l_rot: float = 0.0
    ear_r_rot: float = 0.0
    ear_droop: float = 0.0             # 0=竖起 1=后压

    # 眼睛
    look_x: float = 0.0                # -1..1
    look_y: float = 0.0                # -1..1
    eye_open: float = 1.0              # 0=闭 1=睁
    eye_shape: str = "round"           # round | happy | squint
    blink: float = 0.0                 # 0..1 当前闭眼程度（覆盖 eye_open 的下限）

    # 嘴
    mouth: str = "smile"               # smile | open | small | flat | o
    mouth_open: float = 0.0            # 0..1

    # 其它
    blush: float = 0.55                # 0..1 腮红强度
    tail_rot: float = 0.0
    tail_wag: float = 0.0              # 0..1 摆动幅度
    squash: float = 1.0                # 挤压/拉伸（弹跳用）
    body_alpha: float = 1.0

    extras: dict = field(default_factory=dict)

    def copy(self) -> "AnimParams":
        from dataclasses import replace

        return replace(self, extras=dict(self.extras))
