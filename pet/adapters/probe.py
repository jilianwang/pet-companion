"""真机自检：打印 framebuffer / input / alsa 信息，并尝试画一帧。"""
from __future__ import annotations

import json
import sys

from PIL import Image

from ..render import palette as P
from .board import Board


def main() -> int:
    b = Board()
    info = b.probe()
    print(json.dumps(info, ensure_ascii=False, indent=2))
    if not info["fb"]:
        print("未找到 framebuffer，可能是权限或路径问题", file=sys.stderr)
        return 1
    # 画一帧纯色 + 提示条，验证写入通路
    w, h = b.fb.width, b.fb.height
    img = Image.new("RGB", (w, h), P.BG[:3])
    from PIL import ImageDraw

    d = ImageDraw.Draw(img)
    d.rectangle([0, h // 2 - 2, w, h // 2 + 2], fill=(240, 162, 156))
    d.text((8, 8), "pet probe ok", fill=(74, 60, 54))
    try:
        b.show(img)
    except (PermissionError, OSError) as e:
        print(f"无法写入 framebuffer: {e}", file=sys.stderr)
        print("提示：真机上需要用 root 运行；在服务器上无权限属正常。", file=sys.stderr)
        return 3
    print(f"已向 {b.fb.path} 写入一帧 {w}x{h}@{b.fb.bpp}bpp")
    return 0


if __name__ == "__main__":
    sys.exit(main())
