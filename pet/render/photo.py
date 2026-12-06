"""姿态渲染器：7 个完整姿态 + 动作预备 + 呼吸变换 + 眨眼叠加。

关键设计：
- 姿态不是"表情"，是整套肢体语言（脸/手/尾巴/耳朵一起）
- 姿态切换带 280ms 的"预备-过渡-回弹"曲线，不是硬切
- 呼吸是连续正弦缩放，跟姿态无关
"""
from __future__ import annotations

import math
import os

from PIL import Image

from .warp import body_squash, breathe_warp

POSE_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "assets", "poses")
TRANS_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "assets", "trans")

# 有中间帧的过渡（方向可以反着用，反向时倒序播放）
TRANSITION_SETS = {
    ("idle", "happy"): ("idle_happy_25", "idle_happy_50", "idle_happy_75"),
    ("idle", "curious"): ("idle_curious_50",),
    ("idle", "annoyed"): ("idle_annoyed_50",),
    # 只用 50% 帧：25% 帧高度 214，比坐睡 197 还高，会让"坐下"先"站起来"
    ("idle", "sleep"): ("idle_sleep_50",),
    ("idle", "cuddle"): ("idle_cuddle_50",),
    # 只用 25% 帧：50% 帧高度 135，比趴睡 163 还扁，反向会"先压扁再起来"
    ("sleep", "sleep_flat"): ("sleep_flat_25",),
    ("happy", "annoyed"): ("happy_annoyed_50",),
    ("happy", "curious"): ("happy_curious_50",),
    ("happy", "cuddle"): ("happy_cuddle_50",),
}

# 可独立显示的姿态
POSES = ("idle", "curious", "happy", "annoyed", "sleep", "sleep_flat", "cuddle", "startled",
         "scratch_ear", "lick_paw")
# 叠加用的特殊帧
OVERLAYS = ("blink", "blink_curious", "blink_cuddle", "ear_down", "squint", "tail_swish", "eyes_wide", "look_side",
         "curious_squint", "happy_ear", "annoyed_squint", "cuddle_tilt",
         "happy_tail", "cuddle_tail", "curious_tail")

# 微动帧：只在 idle 上做（AI 对其他姿态的变体不可控）
MICRO_BY_POSE = {"idle": "idle_turn"}

# 每个姿态对应的眨眼帧（没列出的姿态不眨眼）
BLINK_BY_POSE = {
    "idle": "blink",
    "curious": "blink_curious",
    "cuddle": "blink_cuddle",
}

# 行为优先级：数值越小越优先
PRIORITY = {
    "startled": 0,
    "annoyed": 20,
    "happy": 30,
    "cuddle": 30,
    "curious": 40,
    "sleep": 60,
    "sleep_flat": 60,
    "idle": 90,
}

# 过渡承诺点：过了这个进度，只接受更高优先级的打断
COMMIT_POINT = 0.40


class PoseRenderer:
    def __init__(self, pose_dir: str | None = None, size: int = 240,
                 transition_seconds: float = 0.28) -> None:
        self.size = size
        self.pose_dir = pose_dir or os.path.abspath(POSE_DIR)
        self.frames: dict[str, Image.Image] = {}
        for name in POSES + OVERLAYS:
            path = os.path.join(self.pose_dir, f"{name}.png")
            im = Image.open(path).convert("RGB")
            if im.size != (size, size):
                im = im.resize((size, size), Image.LANCZOS)
            self.frames[name] = im
        self.transition_seconds = transition_seconds
        self.trans_frames: dict[tuple[str, str], list[Image.Image]] = {}
        for key, names in TRANSITION_SETS.items():
            frames = []
            for n in names:
                path = os.path.join(TRANS_DIR, f"{n}.png")
                if not os.path.exists(path):
                    break
                im = Image.open(path).convert("RGB")
                if im.size != (size, size):
                    im = im.resize((size, size), Image.LANCZOS)
                frames.append(im)
            if len(frames) == len(names):
                self.trans_frames[key] = frames
        self.current = "idle"
        self.target = "idle"
        self.t = 1.0
        self._last_img = None
        self._frozen_img = None

    # ---------- 过渡 ----------

    # 构图差异大的切换走快速过渡，避免交叉淡化出现"双影"
    # 只对"被吓到"这类需要瞬时反应的动作用快切；
    # 坐↔趴是身体重心大动作，必须按中间帧数给足时长，否则每张中间帧只显示 1 帧＝跳帧
    FAST_POSES = {"startled"}
    FAST_SECONDS = 0.16

    # 有中间帧时，按帧数决定时长（跨度越大给得越长）
    TRANSITION_SECONDS_BY_FRAMES = {1: 0.45, 2: 0.65, 3: 0.90}

    def _duration(self, a: str, b: str) -> float:
        # 坐↔趴：素材朝向差异大，给 0.45 秒——太长会把"换了一张脸"的过程放大
        if {a, b} == {"sleep", "sleep_flat"}:
            return 0.45
        key = (a, b) if (a, b) in self.trans_frames else (b, a)
        if key in self.trans_frames:
            n = len(self.trans_frames[key])
            return self.TRANSITION_SECONDS_BY_FRAMES.get(n, 0.90)
        if a in self.FAST_POSES or b in self.FAST_POSES:
            return self.FAST_SECONDS
        return self.transition_seconds

    def _advance(self, pose: str, dt: float) -> None:
        if pose not in self.frames or pose in OVERLAYS:
            pose = "idle"
        if pose != self.target:
            # 起点必须是"屏幕上正在显示的那一张"，否则第一帧会跳
            # （呼吸/眨眼/微动都叠在上一帧上，不能用原始姿态图当起点）
            if self._last_img is not None:
                self._frozen_img = self._last_img
                if self.t < 1.0:
                    if (self.t >= COMMIT_POINT
                            and PRIORITY.get(pose, 50) >= PRIORITY.get(self.target, 50)):
                        return
            elif self.t < 1.0:
                # 正在过渡中：过承诺点后只让更高优先级打断
                if (self.t >= COMMIT_POINT
                        and PRIORITY.get(pose, 50) >= PRIORITY.get(self.target, 50)):
                    return
                # 冻结当前混合结果，从它淡向新目标（单层重定向）
                frozen, _ = self._blended()
                self.frames["__frozen__"] = frozen
                self.current = "__frozen__"
            else:
                self.current = self.target
            self._dur = self._duration(self.target, pose)
            self.target = pose
            self.t = 0.0
        if self.t < 1.0:
            dur = getattr(self, "_dur", self.transition_seconds)
            step = dt / dur if dur > 0 else 1.0
            self.t = min(1.0, self.t + step)

    def _blended(self) -> tuple[Image.Image, float]:
        """返回 (当前帧, 预备挤压系数)。"""
        if self.t >= 1.0 or self.current == self.target:
            return self.frames[self.target], 1.0
        t = self.t

        # 有中间帧：按序列播放
        key = (self.current, self.target)
        reverse = False
        if key not in self.trans_frames and (self.target, self.current) in self.trans_frames:
            key = (self.target, self.current)
            reverse = True
        mids = self.trans_frames.get(key)
        if mids:
            seq = [self.frames[key[0]]] + list(mids) + [self.frames[key[1]]]
            if reverse:
                seq = list(reversed(seq))
            n = len(seq) - 1
            pos = t * n
            i = min(n - 1, int(pos))
            u = pos - i
            u = u * u * (3 - 2 * u)  # smoothstep
            return Image.blend(seq[i], seq[i + 1], u), 1.0 - 0.02 * math.sin(math.pi * t)
        # 整段过渡有一次"下压-回弹"，模拟动作预备
        squash = 1.0 - 0.035 * math.sin(math.pi * t)
        if t < 0.28:
            return self.frames[self.current], squash
        k = (t - 0.28) / 0.72
        k = k * k * k * (k * (k * 6 - 15) + 10)  # smootherstep
        base = self._frozen_img if self._frozen_img is not None else self.frames[self.current]
        return Image.blend(base, self.frames[self.target], k), squash

    # ---------- 变换 ----------

    def _transform(self, img: Image.Image, breath: float, dx: float, dy: float,
                   squash: float = 0.0, breath_amp: float = 2.6) -> Image.Image:
        """局部形变 + 位移。不做整图缩放。"""
        img = breathe_warp(img, breath, amplitude=breath_amp)
        if squash > 0.01:
            img = body_squash(img, squash)
        if abs(dx) < 0.5 and abs(dy) < 0.5:
            return img
        canvas = Image.new("RGB", (self.size, self.size), (250, 250, 248))
        canvas.paste(img, (int(round(dx)), int(round(dy))))
        return canvas

    # ---------- 主入口 ----------

    def render(self, pose: str, dt: float = 0.04,
               breath: float = 0.0, dx: float = 0.0, dy: float = 0.0,
               blink: float = 0.0, breath_amp: float = 2.6,
               micro: float = 0.0, micro_name: str | None = None) -> Image.Image:
        self._advance(pose, dt)
        img, squash_amt = self._blended()
        if micro_name is None:
            micro_name = MICRO_BY_POSE.get(self.target)
        if micro > 0.01 and micro_name and micro_name in self.frames:
            img = Image.blend(img, self.frames[micro_name], min(0.9, micro))

        blink_name = BLINK_BY_POSE.get(self.target)
        if blink > 0.01 and blink_name and blink_name in self.frames:
            img = Image.blend(img, self.frames[blink_name], min(0.9, blink))
        self._last_img = img.copy()
        return self._transform(img, breath, dx, dy, squash=1.0 - squash_amt,
                               breath_amp=breath_amp)
