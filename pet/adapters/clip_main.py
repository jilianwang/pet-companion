"""板子入口：序列帧播放器。

核心逻辑全在 pet.core.player.Player 里，这里只负责把帧写到 framebuffer。
这样板子跑的代码和 headless 自测跑的是同一份逻辑。

用法：
    python3 -m pet.adapters.clip_main --fps 24
"""
from __future__ import annotations

import argparse
import sys
import time

from ..core.player import Player
from ..render.food_layer import FoodLayer
from ..render.raw_clip import RawClipLibrary
from .board_raw import BoardRaw


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--fb", default="/dev/fb0")
    ap.add_argument("--clips", default="/root/pet_out_clips/clips_rgb565_v2")
    ap.add_argument("--foods", default="/root/pet_out_foods")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args(argv)

    board = BoardRaw(args.fb)
    info = board.probe()
    print("probe:", info, flush=True)
    if not info.get("fb"):
        print("错误：找不到 framebuffer", file=sys.stderr)
        return 2

    lib = RawClipLibrary(args.clips)
    print(f"clips: {len(lib.names())} 个 → {', '.join(lib.names()[:6])}...", flush=True)
    if not lib.has("idle_breath"):
        print("错误：缺少 idle_breath", file=sys.stderr)
        return 3

    food_layer = FoodLayer(args.foods)
    print(f"foods: {len(food_layer.names())} 种 → {', '.join(food_layer.names())}", flush=True)

    player = Player(lib, food_layer, fps=args.fps, seed=args.seed or None)
    delay = 1.0 / args.fps
    last_report = 0.0
    t_start = time.perf_counter()

    print("clip player started", flush=True)
    try:
        while True:
            t0 = time.perf_counter()
            for raw in board.poll_keys():
                player.press(raw)
            board.show_raw(player.step())

            if player.t - last_report >= 10.0:
                last_report = player.t
                real = player.frames / (time.perf_counter() - t_start)
                print(f"  fps≈{real:.1f} (目标 {args.fps})", flush=True)

            rest = delay - (time.perf_counter() - t0)
            if rest > 0:
                time.sleep(rest)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
