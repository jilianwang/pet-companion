"""把姿态库统一预处理成 240x240 渲染素材。

关键：按**头宽**归一化，而不是按包围盒缩放。
不同姿态身体摊开的宽度差别很大（坐着比站着宽），
如果按包围盒等比缩放，切换时就会像镜头拉近拉远。
"""
from __future__ import annotations

import os

import numpy as np
from PIL import Image

POSES = "/home/agentuser/.hermes/generated_images/pet_poses"
BASE = "/home/agentuser/.hermes/generated_images/pet/a_cream.png"
OUT = os.path.expanduser("~/.hermes/projects/pet-companion/assets/poses")

SOURCES = {
    "idle": BASE,
    "curious": os.path.join(POSES, "curious.png"),
    "happy": os.path.join(POSES, "happy.png"),
    "annoyed": os.path.join(POSES, "annoyed.png"),
    "sleep": os.path.join(POSES, "sleep.png"),
    "cuddle": os.path.join(POSES, "cuddle.png"),
    "startled": os.path.join(POSES, "startled.png"),
    "blink": "/home/agentuser/.hermes/generated_images/pet_v2/base_closed.png",
    "sleep_flat": os.path.join(POSES, "sleep_flat.png"),
}

CANVAS = 240
TARGET_HEAD_W = 104      # 240 画布上希望的头宽
MAX_SUBJECT_H = 222      # 主体高度上限
BOTTOM_MARGIN = 8

# 手动校准：自动测头宽在这些 AI 图上不稳（背景边缘渐变会干扰），
# 这里的值是按成品 240 图实测头宽反推的缩放系数。
SCALE_OVERRIDE = {
    "idle": 1.000,
    "curious": 1.003,
    "happy": 1.002,
    "annoyed": 0.617,
    "sleep": 0.840,
    "cuddle": 0.869,
    "startled": 1.023,
    "blink": 1.000,
    "sleep_flat": 0.814,   # 趴姿头被爪子遮住，测量偏小，保持原值
}


def _mask(im: Image.Image) -> np.ndarray:
    a = np.array(im.convert("RGB")).astype(np.float32)
    h, w = a.shape[:2]
    corners = np.stack([a[2, 2], a[2, w - 3], a[h - 3, 2], a[h - 3, w - 3]])
    bg = np.median(corners, axis=0)
    dist = np.sqrt(((a - bg) ** 2).sum(axis=2))
    return dist > 45


def analyze(im: Image.Image):
    """返回 (bbox, 头宽估计)。头宽取上半身最大水平跨度。"""
    m = _mask(im)
    h, w = m.shape
    rows = np.nonzero(m.sum(axis=1) > w * 0.015)[0]
    cols = np.nonzero(m.sum(axis=0) > h * 0.015)[0]
    if len(rows) == 0 or len(cols) == 0:
        return (0, 0, w, h), w
    x0, y0, x1, y1 = int(cols.min()), int(rows.min()), int(cols.max()), int(rows.max())
    mid = y0 + int((y1 - y0) * 0.52)
    sub = m[y0:mid, :]
    sc = np.nonzero(sub.sum(axis=0) > 0)[0]
    head_w = int(sc.max() - sc.min()) if len(sc) else x1 - x0
    return (x0, y0, x1, y1), head_w


def main() -> None:
    os.makedirs(OUT, exist_ok=True)

    base_im = Image.open(SOURCES["idle"]).convert("RGB")
    (_, base_head_w) = analyze(base_im)
    print(f"基准头宽 {base_head_w}px（原图）-> 目标 {TARGET_HEAD_W}px（240 画布）")

    for name, path in SOURCES.items():
        im = Image.open(path).convert("RGB")
        (x0, y0, x1, y1), head_w = analyze(im)
        if head_w <= 0:
            head_w = x1 - x0

        # 1) 按校准系数缩放（优先手动值，避免自动检测被背景噪点带偏）
        scale = SCALE_OVERRIDE.get(name, base_head_w / head_w)
        im2 = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))),
                        Image.LANCZOS)

        # 2) 主体尺寸超限则再缩（高度或宽度）
        (bx0, by0, bx1, by1), _ = analyze(im2)
        subj_h = by1 - by0
        subj_w0 = bx1 - bx0
        k = 1.0
        if subj_h > MAX_SUBJECT_H:
            k = MAX_SUBJECT_H / subj_h
        if subj_w0 * k > 224:
            k = min(k, 224 / subj_w0)
        if k < 1.0:
            im2 = im2.resize((max(1, int(im2.width * k)), max(1, int(im2.height * k))),
                             Image.LANCZOS)
            (bx0, by0, bx1, by1), _ = analyze(im2)

        # 3) 放到 240 画布：水平按主体中心对齐，底部留 8px
        canvas = Image.new("RGB", (CANVAS, CANVAS), (250, 250, 248))
        subj_w = bx1 - bx0
        ox = CANVAS // 2 - subj_w // 2 - bx0
        oy = CANVAS - BOTTOM_MARGIN - by1
        canvas.paste(im2, (ox, oy))

        out = os.path.join(OUT, f"{name}.png")
        canvas.save(out)
        print(f"{name:10s} head={head_w:4d} scale={scale:.3f} 主体={subj_w}x{subj_h} -> {out}")


if __name__ == "__main__":
    main()
