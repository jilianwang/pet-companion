#!/usr/bin/env python3
"""头宽终校：在第一轮归一化之后，再按实测头宽统一一次。

为什么需要：第一轮按"主体高度"归一，但 AI 生成的各姿态头身比例略有差异，
高度一致了头宽仍会差 5-10%，切换时看起来像镜头推拉。
这一步只调头宽，不再动高度基准。
"""
from __future__ import annotations

import os

import numpy as np
from PIL import Image

POSE_DIR = os.path.expanduser("~/.hermes/projects/pet-companion/assets/poses")
POSES = ("idle", "curious", "happy", "annoyed", "sleep", "sleep_flat",
         "cuddle", "startled", "blink")
TARGET_HEAD_W = 152
CANVAS = 240
BOTTOM_MARGIN = 8
# 趴姿头被爪子挡住，测量值偏小，不参与校准
SKIP = {"sleep_flat"}


def mask_of(im: Image.Image) -> np.ndarray:
    a = np.array(im.convert("RGB")).astype(np.float32)
    h, w = a.shape[:2]
    bg = np.median(np.stack([a[2, 2], a[2, w - 3], a[h - 3, 2], a[h - 3, w - 3]]), axis=0)
    return np.sqrt(((a - bg) ** 2).sum(axis=2)) > 45


def measure(im: Image.Image) -> tuple[tuple[int, int, int, int], int]:
    m = mask_of(im)
    h, w = m.shape
    rows = np.nonzero(m.sum(axis=1) > w * 0.015)[0]
    cols = np.nonzero(m.sum(axis=0) > h * 0.015)[0]
    if len(rows) == 0 or len(cols) == 0:
        return (0, 0, w, h), 0
    x0, y0, x1, y1 = int(cols.min()), int(rows.min()), int(cols.max()), int(rows.max())
    mid = y0 + int((y1 - y0) * 0.42)
    ws = []
    for yy in range(y0, max(y0 + 1, mid)):
        idx = np.nonzero(m[yy])[0]
        if len(idx) >= 12:
            ws.append(int(idx.max() - idx.min()))
    hw = int(np.median(ws)) if ws else 0
    return (x0, y0, x1, y1), hw


def main() -> None:
    for name in POSES:
        path = os.path.join(POSE_DIR, f"{name}.png")
        im = Image.open(path).convert("RGB")
        (x0, y0, x1, y1), hw = measure(im)
        if hw <= 0:
            print(f"{name}: 测不到头宽，跳过")
            continue
        if name in SKIP:
            print(f"{name:10s} 头宽={hw:3d} 跳过（趴姿）")
            continue
        k = TARGET_HEAD_W / hw
        if abs(k - 1.0) < 0.012:
            print(f"{name:10s} 头宽={hw:3d} 已达标")
            continue
        nw, nh = max(1, int(im.width * k)), max(1, int(im.height * k))
        im2 = im.resize((nw, nh), Image.LANCZOS)
        (bx0, by0, bx1, by1), hw2 = measure(im2)
        canvas = Image.new("RGB", (CANVAS, CANVAS), (250, 250, 248))
        subj_w = bx1 - bx0
        ox = CANVAS // 2 - subj_w // 2 - bx0
        oy = CANVAS - BOTTOM_MARGIN - by1
        canvas.paste(im2, (ox, oy))
        canvas.save(path)
        print(f"{name:10s} 头宽 {hw} -> {hw2} (x{k:.3f})")


if __name__ == "__main__":
    main()
