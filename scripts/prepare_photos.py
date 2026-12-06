"""把 AI 生成的表情图统一预处理成 240x240 的渲染素材。"""
from __future__ import annotations

import os

from PIL import Image

SRC = "/home/agentuser/.hermes/generated_images/pet_v2"
BASE = "/home/agentuser/.hermes/generated_images/pet/a_cream.png"
OUT = os.path.expanduser("~/.hermes/projects/pet-companion/assets/photos")

# 名称 -> 源文件
SOURCES = {
    "idle": BASE,
    "closed": os.path.join(SRC, "base_closed.png"),
    "happy": os.path.join(SRC, "happy.png"),
    "annoyed": os.path.join(SRC, "annoyed.png"),
    "curious": os.path.join(SRC, "curious.png"),
}


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    for name, path in SOURCES.items():
        im = Image.open(path).convert("RGB")
        # 统一裁剪为正方形（取中间最大正方形）
        w, h = im.size
        side = min(w, h)
        left = (w - side) // 2
        top = (h - side) // 2
        im = im.crop((left, top, left + side, top + side))
        im = im.resize((240, 240), Image.LANCZOS)
        out = os.path.join(OUT, f"{name}.png")
        im.save(out)
        print(name, "->", out, os.path.getsize(out) // 1024, "KB")


if __name__ == "__main__":
    main()
