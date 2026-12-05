"""模拟器入口。

用法：
  python3 -m pet.sim --headless --seconds 10        # 无头跑，输出帧率
  python3 -m pet.sim                                 # 窗口模式（需显示器）
"""
from __future__ import annotations

import argparse
import sys
import time

from .core.clock import FakeClock, RealClock
from .pet import Pet


def run_headless(seconds: float, fps: int, seed: int) -> int:
    pet = Pet(clock=FakeClock(), seed=seed)
    n = int(seconds * fps)
    dt = 1.0 / fps
    t0 = time.perf_counter()
    frames = 0
    for i in range(n):
        now = i * dt
        pet.clock.t = now  # type: ignore[attr-defined]
        pet.tick(dt=dt, now=now)
        frames += 1
    elapsed = time.perf_counter() - t0
    real_fps = frames / elapsed if elapsed > 0 else 0.0
    print(f"frames={frames} fps={real_fps:.1f} elapsed={elapsed:.2f}s "
          f"blinks={len(pet.behavior.blink_events)} state={pet.behavior.state.value}")
    return 0


def run_window(fps: int, seed: int) -> int:
    import tkinter as tk

    from PIL import ImageTk

    pet = Pet(clock=RealClock(), seed=seed)
    root = tk.Tk()
    root.title("赛博电子宠物")
    root.resizable(False, False)
    canvas = tk.Label(root, width=240, height=240)
    canvas.pack()

    keymap = {"a": "1", "b": "2", "c": "3", "d": "4"}

    def on_key(event):
        k = event.keysym.lower()
        if k == "escape":
            root.destroy()
        elif k in keymap:
            info = pet.press(keymap[k])
            print(f"[key {keymap[k]}] {info}")

    root.bind("<KeyPress>", on_key)
    delay = max(1, int(1000 / fps))

    def loop():
        img = pet.tick()
        photo = ImageTk.PhotoImage(img)
        canvas.configure(image=photo)
        canvas.image = photo
        root.after(delay, loop)

    root.after(0, loop)
    root.mainloop()
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="赛博电子宠物模拟器")
    ap.add_argument("--headless", action="store_true", help="无头模式")
    ap.add_argument("--seconds", type=float, default=10.0)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--seed", type=int, default=20261206)
    args = ap.parse_args(argv)

    if args.headless:
        return run_headless(args.seconds, args.fps, args.seed)
    return run_window(args.fps, args.seed)


if __name__ == "__main__":
    sys.exit(main())
