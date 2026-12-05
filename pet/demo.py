"""演示与验收物生成。

用法：
  python3 -m pet.demo gifs     # 生成 4 个状态 GIF
  python3 -m pet.demo sheet    # 生成表情九宫格
"""
from __future__ import annotations

import argparse
import os
import sys

from PIL import Image

from .core.behavior import State
from .core.clock import FakeClock
from .pet import Pet

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "out")


def record(state: State, seconds: float = 3.5, fps: int = 15, seed: int = 1) -> list[Image.Image]:
    pet = Pet(clock=FakeClock(), seed=seed)
    pet.force_state(state, now=0.0)
    n = int(seconds * fps)
    dt = 1.0 / fps
    frames: list[Image.Image] = []
    for i in range(n):
        now = i * dt
        pet.clock.t = now  # type: ignore[attr-defined]
        frames.append(pet.tick(dt=dt, now=now))
    return frames


def save_gif(frames: list[Image.Image], path: str, fps: int = 15) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    base = frames[0].quantize(colors=128, method=Image.MEDIANCUT)
    pframes = [f.quantize(palette=base, dither=Image.NONE) for f in frames]
    pframes[0].save(
        path,
        save_all=True,
        append_images=pframes[1:],
        duration=int(1000 / fps),
        loop=0,
        optimize=False,
        disposal=2,
    )


def cmd_gifs() -> int:
    plan = [
        ("idle", State.IDLE, 4.0),
        ("happy", State.HAPPY, 3.5),
        ("annoyed", State.ANNOYED, 3.5),
        ("sleep", State.SLEEP, 4.5),
    ]
    for name, state, secs in plan:
        frames = record(state, seconds=secs, fps=15, seed=hash(name) % 1000)
        path = os.path.join(OUT, "gifs", f"{name}.gif")
        save_gif(frames, path)
        print(f"{name}: {len(frames)} frames -> {path} ({os.path.getsize(path)//1024} KB)")
    return 0


def cmd_sheet() -> int:
    pet = Pet(clock=FakeClock(), seed=3)
    plan = [
        ("idle", State.IDLE, {}),
        ("happy", State.HAPPY, {}),
        ("annoyed", State.ANNOYED, {}),
        ("sleep", State.SLEEP, {}),
        ("curious", State.CURIOUS, {}),
        ("yawn", State.YAWN, {}),
        ("look_left", State.LOOK, {"look": -1.0}),
        ("look_right", State.LOOK, {"look": 1.0}),
        ("blink", State.IDLE, {"blink": True}),
    ]
    tiles = []
    for name, state, opt in plan:
        pet.force_state(state, now=0.0)
        pet.animator.last_now = None
        if "look" in opt:
            pet.behavior.look_target = opt["look"]
            pet.animator.look_x = opt["look"]
        if opt.get("blink"):
            pet.behavior.blink_start = 0.06
        im = pet.tick(dt=0.0, now=0.10)
        im = im.copy()
        tiles.append((name, im))

    W = 240
    pad = 6
    sheet = Image.new("RGB", (W * 3 + pad * 4, W * 3 + pad * 4), (255, 255, 255))
    for i, (name, im) in enumerate(tiles):
        x = pad + (i % 3) * (W + pad)
        y = pad + (i // 3) * (W + pad)
        sheet.paste(im, (x, y))
    path = os.path.join(OUT, "expression_sheet.png")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    sheet.save(path)
    print(f"sheet -> {path} ({os.path.getsize(path)//1024} KB)")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["gifs", "sheet"])
    args = ap.parse_args(argv)
    return cmd_gifs() if args.cmd == "gifs" else cmd_sheet()


if __name__ == "__main__":
    sys.exit(main())
