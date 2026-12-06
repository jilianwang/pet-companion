#!/usr/bin/env python3
"""统一每条过渡序列内部的主体宽度，避免播放时忽大忽小。

头宽检测在趴姿/遮挡情况下不可靠，所以过渡帧改为按"主体宽度"对齐，
并且以序列内已有姿态的宽度为基准。
"""
from __future__ import annotations

import os

import numpy as np
from PIL import Image

TRANS = os.path.expanduser("~/.hermes/projects/pet-companion/assets/trans")
CANVAS = 240
BOTTOM = 232

# 每条序列内部的统一目标宽度
TARGETS = {
    "idle_sleep_25": 170,
    "idle_sleep_50": 170,
    "idle_sleep_75": 170,
    "sleep_flat_25": 190,
    "sleep_flat_50": 190,
    "sleep_flat_75": 190,
}


def bbox_of(im: Image.Image):
    a = np.array(im.convert("RGB")).astype(np.float32)
    h, w = a.shape[:2]
    bg = np.median(np.stack([a[2, 2], a[2, w - 3], a[h - 3, 2], a[h - 3, w - 3]]), axis=0)
    m = np.sqrt(((a - bg) ** 2).sum(axis=2)) > 45
    rows = np.nonzero(m.sum(axis=1) > w * 0.015)[0]
    cols = np.nonzero(m.sum(axis=0) > h * 0.015)[0]
    return int(cols.min()), int(rows.min()), int(cols.max()), int(rows.max())


def main() -> None:
    for name, target_w in TARGETS.items():
        path = os.path.join(TRANS, f"{name}.png")
        if not os.path.exists(path):
            print(f"{name}: 缺失")
            continue
        im = Image.open(path).convert("RGB")
        x0, y0, x1, y1 = bbox_of(im)
        crop = im.crop((x0, y0, x1 + 1, y1 + 1))
        if crop.width == 0:
            continue
        k = target_w / crop.width
        nw = max(1, int(crop.width * k))
        nh = max(1, int(crop.height * k))
        c2 = crop.resize((nw, nh), Image.LANCZOS)
        canvas = Image.new("RGB", (CANVAS, CANVAS), (250, 250, 248))
        canvas.paste(c2, (CANVAS // 2 - nw // 2, BOTTOM - nh + 1))
        canvas.save(path)
        print(f"{name}: {crop.width}x{crop.height} -> {nw}x{nh}")


if __name__ == "__main__":
    main()
