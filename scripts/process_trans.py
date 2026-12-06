#!/usr/bin/env python3
"""把过渡中间帧处理成和其他姿态同规格的 240x240 素材（头宽、底部对齐）。"""
from __future__ import annotations

import os

import numpy as np
from PIL import Image

SRC = "/home/agentuser/.hermes/generated_images/pet_trans"
OUT = os.path.expanduser("~/.hermes/projects/pet-companion/assets/trans")
FILES = {
    "idle_happy_25": os.path.join(SRC, "idle_happy_25.png"),
    "idle_happy_50": os.path.join(SRC, "idle_happy_50.png"),
    "idle_happy_75": os.path.join(SRC, "idle_happy_75.png"),
    "idle_curious_50": os.path.join(SRC, "idle_curious_50.png"),
    "idle_annoyed_50": os.path.join(SRC, "idle_annoyed_50.png"),
    "idle_sleep_50": os.path.join(SRC, "idle_sleep_50.png"),
    "idle_cuddle_50": os.path.join(SRC, "idle_cuddle_50.png"),
    "idle_sleep_25": os.path.join(SRC, "idle_sleep_25.png"),
    "idle_sleep_75": os.path.join(SRC, "idle_sleep_75.png"),
    "happy_annoyed_50": os.path.join(SRC, "happy_annoyed_50.png"),
    "happy_curious_50": os.path.join(SRC, "happy_curious_50.png"),
    "happy_cuddle_50": os.path.join(SRC, "happy_cuddle_50.png"),
}
CANVAS = 240
TARGET_HEAD_W = 152
BOTTOM = 232


def body(im: Image.Image):
    a = np.array(im.convert("RGB")).astype(np.float32)
    h, w = a.shape[:2]
    bg = np.median(np.stack([a[2, 2], a[2, w - 3], a[h - 3, 2], a[h - 3, w - 3]]), axis=0)
    m = np.sqrt(((a - bg) ** 2).sum(axis=2)) > 45
    rows = np.nonzero(m.sum(axis=1) > w * 0.015)[0]
    cols = np.nonzero(m.sum(axis=0) > h * 0.015)[0]
    x0, y0, x1, y1 = int(cols.min()), int(rows.min()), int(cols.max()), int(rows.max())
    mid = y0 + int((y1 - y0) * 0.42)
    ws = [int(np.nonzero(m[y])[0].max() - np.nonzero(m[y])[0].min())
          for y in range(y0, mid) if m[y].sum() >= 12]
    hw = int(np.median(ws)) if ws else (x1 - x0)
    return (x0, y0, x1, y1), hw


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    for name, path in FILES.items():
        im = Image.open(path).convert("RGB")
        (x0, y0, x1, y1), hw = body(im)
        # 先按头宽缩到目标
        k = TARGET_HEAD_W / hw if hw > 0 else 1.0
        im2 = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS)
        (bx0, by0, bx1, by1), hw2 = body(im2)
        canvas = Image.new("RGB", (CANVAS, CANVAS), (250, 250, 248))
        subj_w = bx1 - bx0
        ox = CANVAS // 2 - subj_w // 2 - bx0
        oy = BOTTOM - by1
        canvas.paste(im2, (ox, oy))
        canvas.save(os.path.join(OUT, f"{name}.png"))
        print(f"{name}: 头宽 {hw}->{hw2}, 主体 {subj_w}x{by1-by0}")


if __name__ == "__main__":
    main()
