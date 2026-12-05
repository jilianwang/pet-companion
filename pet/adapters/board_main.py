"""板子上运行的入口：读按键 -> 推进宠物 -> 写 framebuffer。

用法（板子上）：
    python3 -m pet.adapters.board_main [--fps 15]
"""
from __future__ import annotations

import argparse
import sys
import time

from ..pet import Pet
from .board import Board


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fps", type=int, default=15)
    ap.add_argument("--fb", default="/dev/fb0")
    args = ap.parse_args(argv)

    board = Board(args.fb)
    info = board.probe()
    print("probe:", info, flush=True)
    if not info["fb"]:
        print("错误：找不到 framebuffer", file=sys.stderr)
        return 2

    pet = Pet()
    delay = 1.0 / args.fps
    print("pet started", flush=True)

    try:
        while True:
            t0 = time.perf_counter()
            for key in board.poll_keys():
                info_k = pet.press(key)
                print(f"[key {key}] {info_k}", flush=True)
            img = pet.tick()
            board.show(img)
            rest = delay - (time.perf_counter() - t0)
            if rest > 0:
                time.sleep(rest)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
