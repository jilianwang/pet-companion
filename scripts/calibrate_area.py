#!/usr/bin/env python3
"""占屏比归一化：按主体像素面积等比缩放整张图。

原则：
- 整只宠物一起缩放（等比），不单独调整头或身体
- 以 idle 的主体面积为基准，让每个姿态占据屏幕的比例一致
- 底部对齐、水平居中
"""
from __future__ import annotations

import math
import os

import numpy as np
from PIL import Image

POSE_DIR = os.path.expanduser("~/.hermes/projects/pet-companion/assets/poses")
POSES = ("idle", "curious", "happy", "annoyed", "sleep", "sleep_flat",
         "cuddle", "startled", "blink")
CANVAS = 240
BOTTOM_MARGIN = 8


def mask_of(im: Image.Image) -> np.ndarray:
    a = np.array(im.convert("RGB")).astype(np.float32)
    h, w = a.shape[:2]
    bg = np.median(np.stack([a[2, 2], a[2, w - 3], a[h - 3, 2], a[h - 3, w - 3]]), axis=0)
    return np.sqrt(((a - bg) ** 2).sum(axis=2)) > 45


def stats(im: Image.Image):
    m = mask_of(im)
    h, w = m.shape
    rows = np.nonzero(m.sum(axis=1) > w * 0.015)[0]
    cols = np.nonzero(m.sum(axis=0) > h * 0.015)[0]
    if len(rows) == 0 or len(cols) == 0:
        return (0, 0, w, h), int(m.sum())
    return (int(cols.min()), int(rows.min()), int(cols.max()), int(rows.max())), int(m.sum())


def place(im: Image.Image, path: str) -> None:
    (bx0, by0, bx1, by1), _ = stats(im)
    canvas = Image.new("RGB", (CANVAS, CANVAS), (250, 250, 248))
    subj_w = bx1 - bx0
    ox = CANVAS // 2 - subj_w // 2 - bx0
    oy = CANVAS - BOTTOM_MARGIN - by1
    canvas.paste(im, (ox, oy))
    canvas.save(path)


def main() -> None:
    base = Image.open(os.path.join(POSE_DIR, "idle.png")).convert("RGB")
    _, base_area = stats(base)
    print(f"基准面积（idle）: {base_area} px")

    for name in POSES:
        path = os.path.join(POSE_DIR, f"{name}.png")
        im = Image.open(path).convert("RGB")
        _, area = stats(im)
        if area <= 0:
            continue
        k = math.sqrt(base_area / area)
        if abs(k - 1.0) < 0.015:
            print(f"{name:10s} 面积={area:6d} 已达标")
            continue
        # 缩放后面积可能被画布裁掉一部分，先留 6% 余量再迭代一次
        for _ in range(2):
            nw, nh = max(1, int(im.width * k)), max(1, int(im.height * k))
            im2 = im.resize((nw, nh), Image.LANCZOS)
            _, a2 = stats(im2)
            k = k * math.sqrt(base_area / a2) if a2 > 0 else k
        (x0, y0, x1, y1), _ = stats(im2)
        # 限制在画布内
        if (x1 - x0) > CANVAS - 8 or (y1 - y0) > CANVAS - 8:
            shrink = min((CANVAS - 8) / (x1 - x0), (CANVAS - 8) / (y1 - y0))
            im2 = im2.resize((max(1, int(im2.width * shrink)), max(1, int(im2.height * shrink))),
                             Image.LANCZOS)
        place(im2, path)
        _, narea = stats(Image.open(path).convert("RGB"))
        print(f"{name:10s} 面积 {area:6d} -> {narea:6d} (x{k:.3f})")


if __name__ == "__main__":
    main()
