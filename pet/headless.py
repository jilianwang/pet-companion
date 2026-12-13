"""无头自测：不需要板子，跑真实的 Player 并输出 mp4 + 事件日志。

用法：
    env -u PYTHONPATH python3 -m pet.headless --seconds 20 --out /tmp/pet.mp4
    env -u PYTHONPATH python3 -m pet.headless --seconds 30 --keys "3:2,10:1,18:2"

--keys 格式：秒:按键码，逗号分隔。按键码与板子一致（1/2/3/4）。
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys

import numpy as np

from .core.player import Player
from .render.food_layer import FoodLayer
from .render.raw_clip import RawClipLibrary

DEFAULT_CLIPS = os.path.expanduser("~/pet_out/clips_rgb565_v2")
DEFAULT_FOODS = os.path.expanduser("~/pet_out/foods")


class VirtualBoard:
    """收集帧 + 按时间线注入按键。"""

    def __init__(self, key_script: list[tuple[float, str]], fps: int) -> None:
        self.frames: list[bytes] = []
        self.key_script = sorted(key_script)
        self.fps = fps
        self._cursor = 0

    def poll_keys(self, now: float) -> list[str]:
        out = []
        while self._cursor < len(self.key_script) and self.key_script[self._cursor][0] <= now:
            out.append(self.key_script[self._cursor][1])
            self._cursor += 1
        return out


def rgb565_to_rgb888(data: bytes) -> bytes:
    a = np.frombuffer(data, dtype="<u2").astype(np.uint32)
    r = ((a >> 11) & 0x1F) << 3
    g = ((a >> 5) & 0x3F) << 2
    b = (a & 0x1F) << 3
    rgb = np.stack([r, g, b], axis=-1).astype(np.uint8)
    return rgb.tobytes()


def parse_keys(spec: str) -> list[tuple[float, str]]:
    out = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        t, k = part.split(":")
        out.append((float(t), k.strip()))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=20.0)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--clips", default=DEFAULT_CLIPS)
    ap.add_argument("--foods", default=DEFAULT_FOODS)
    ap.add_argument("--out", default="/tmp/pet_headless.mp4")
    ap.add_argument("--keys", default="")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--target", default=None,
                    choices=["head", "side", "ground", "miss"],
                    help="强制食物落点类型（测试用）")
    ap.add_argument("--qp", type=int, default=12)
    args = ap.parse_args(argv)

    lib = RawClipLibrary(args.clips)
    food_layer = FoodLayer(args.foods)
    print(f"clips: {len(lib.names())} 个 | foods: {len(food_layer.names())} 种", flush=True)
    if not lib.has("idle_breath"):
        print("错误：缺少 idle_breath", file=sys.stderr)
        return 2

    board = VirtualBoard(parse_keys(args.keys), args.fps)
    player = Player(lib, food_layer, fps=args.fps, seed=args.seed,
                    force_target=args.target)

    total = int(args.seconds * args.fps)
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "240x240",
         "-r", str(args.fps), "-i", "-",
         "-c:v", "libx264rgb", "-qp", str(args.qp), "-pix_fmt", "rgb24", args.out],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    assert proc.stdin is not None

    for i in range(total):
        for k in board.poll_keys(player.t):
            player.press(k)
        data = player.step()
        board.frames.append(data)
        proc.stdin.write(rgb565_to_rgb888(data))

    proc.stdin.close()
    proc.wait()

    size = os.path.getsize(args.out) if os.path.exists(args.out) else 0
    print(f"\n=== 完成 {total} 帧 / {args.seconds:.0f}s → {args.out} ({size/1024/1024:.1f}MB) ===")
    print(f"事件 {player.stats['events']} 次 | 喂食 {player.stats['feeds']} 次 | "
          f"吃到 {player.stats['eaten']} | 飞偏 {player.stats['miss']}")

    # 自检
    problems = []
    if (player.stats["feeds"] > 0 and player.stats["eaten"] == 0
            and args.target != "miss"):
        problems.append("喂了食但一次都没吃到")
    if player.frames != total:
        problems.append(f"帧数不符：{player.frames} != {total}")
    if size < 100_000:
        problems.append(f"输出文件过小：{size} 字节")
    if problems:
        print("❌ " + "; ".join(problems))
        return 1
    print("✅ 自检通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
