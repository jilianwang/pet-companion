"""本地预览：模拟宠物真实运行，渲染成 mp4。

不依赖板子，用和板子完全相同的渲染路径（240×240 → RGB565），
唯一差别是这里把帧写进视频而不是 framebuffer。

用法：
    env -u PYTHONPATH python3 -m pet.preview --seconds 60 --out /tmp/preview.mp4
"""
from __future__ import annotations

import argparse
import os
import random

from PIL import Image

from .render.blink import BlinkLayer, BlinkScheduler
from .render.clip_renderer import ClipRenderer
from .render.rgb565 import to_rgb565_bytes

CLIPS_ROOT = os.path.expanduser("~/pet_out/clips_final")

# idle 状态下可随机触发的事件动作
IDLE_EVENTS = [
    "lick_paw", "scratch_ear", "look_around", "stretch", "yawn",
    "shake", "head_tilt", "sniff", "paw_tap", "hop", "sneeze",
    "chase_tail", "nuzzle", "roll", "face_wash",
]
BREATH = "idle_breath"
FADE_SECONDS = 0.35  # 动作结束前淡出到呼吸的默认时长
# 尾帧收不回来的动作：加长淡化盖住
FADE_BY_CLIP = {"scratch_ear": 0.70, "sneeze": 0.70}


class PreviewSim:
    def __init__(self, clips_root: str = CLIPS_ROOT, seconds: float = 60.0) -> None:
        self.r = ClipRenderer(clips_root)
        self.fps = 24
        self.total_frames = int(seconds * self.fps)
        self.rng = random.Random(20261209)

        self.event = None          # 当前播放的事件动作
        self.event_t = 0.0
        self.next_event_at = self.rng.uniform(6.0, 12.0)

        self.breath_t = 0.0
        self.frames: list[Image.Image] = []

        self.blink = BlinkLayer(os.path.expanduser("~/pet_out/clips24/blink"), fps=self.fps)
        self.blink_sched = BlinkScheduler(self.rng)
        print(f"眨眼素材 {len(self.blink.frames)} 帧 / {self.blink.duration:.2f}s")

    def step(self, dt: float) -> None:
        self.breath_t += dt

        if self.event:
            self.event_t += dt
            dur = self.r.duration(self.event)
            if self.event_t >= dur:
                print(f"  [{self.breath_t:6.1f}s] 结束 {self.event}")
                self.event = None
                self.event_t = 0.0
                self.next_event_at = self.breath_t + self.rng.uniform(8.0, 20.0)
        elif self.breath_t >= self.next_event_at:
            self.event = self.rng.choice(IDLE_EVENTS)
            self.event_t = 0.0
            print(f"  [{self.breath_t:6.1f}s] 触发 {self.event}")

    def render(self) -> Image.Image:
        now = self.breath_t
        if self.event:
            img = self.r.render(self.event, self.event_t)
            # 动作最后 FADE 秒淡出到呼吸，避免姿势硬切
            remain = self.r.duration(self.event) - self.event_t
            fade = FADE_BY_CLIP.get(self.event, FADE_SECONDS)
            if remain < fade:
                a = max(0.0, remain / fade)
                breath = self.r.render(BREATH, self.breath_t)
                img = Image.blend(breath, img, a)
            return img

        img = self.r.render(BREATH, now)
        # 眨眼只在呼吸时叠，且不和动作抢
        b = self.blink_sched
        if b.started_at is not None:
            t = now - b.started_at
            if t >= self.blink.duration:
                b.started_at = None
                b.next_at = now + self.rng.uniform(b.min_gap, b.max_gap)
            else:
                img = self.blink.apply(img.convert("RGBA"), t).convert("RGB")
        elif now >= b.next_at:
            b.started_at = now
            img = self.blink.apply(img.convert("RGBA"), 0.0).convert("RGB")
        return img

    def run(self, out: str) -> None:
        print(f"模拟 {self.total_frames} 帧 / {self.total_frames/self.fps:.0f}s")
        for i in range(self.total_frames):
            self.step(1.0 / self.fps)
            img = self.render()
            self.frames.append(img)
            if (i + 1) % 120 == 0:
                print(f"  {i+1}/{self.total_frames} 帧, clip={self.r.lib.current.name}")

        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        w, h = self.frames[0].size
        tmp = out + ".tmp.mp4"
        import subprocess
        proc = subprocess.Popen(
            ["ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
             "-s", f"{w}x{h}", "-r", str(self.fps), "-i", "-",
             "-c:v", "libx264rgb", "-qp", "0", "-pix_fmt", "rgb24", tmp],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        assert proc.stdin is not None
        for f in self.frames:
            proc.stdin.write(f.tobytes())
        proc.stdin.close()
        proc.wait()
        os.replace(tmp, out)
        print(f"完成 → {out} ({os.path.getsize(out)/1024/1024:.1f}MB)")

        # 顺带验证 RGB565 转换没有异常
        sample = to_rgb565_bytes(self.frames[len(self.frames) // 2])
        print(f"RGB565 单帧 {len(sample)} 字节（应为 115200）")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=60.0)
    ap.add_argument("--out", default="/home/agentuser/pet_out/preview/preview.mp4")
    args = ap.parse_args()
    PreviewSim(seconds=args.seconds).run(args.out)


if __name__ == "__main__":
    main()
