"""RGB565 转换（小端，framebuffer 直写格式）。"""
from __future__ import annotations

from PIL import Image


def to_rgb565_bytes(im: Image.Image) -> bytes:
    """RGB565 little-endian bytes。240x240 -> 115200 字节。"""
    try:
        import numpy as np

        a = np.asarray(im.convert("RGB"), dtype=np.uint16)
        v = ((a[..., 0] >> 3) << 11) | ((a[..., 1] >> 2) << 5) | (a[..., 2] >> 3)
        return v.astype("<u2").tobytes()
    except ImportError:
        rgb = im.convert("RGB").tobytes()
        out = bytearray(len(rgb) // 3 * 2)
        j = 0
        for i in range(0, len(rgb), 3):
            r, g, b = rgb[i], rgb[i + 1], rgb[i + 2]
            v = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
            out[j] = v & 0xFF
            out[j + 1] = v >> 8
            j += 2
        return bytes(out)


def to_rgb888_bytes(im: Image.Image) -> bytes:
    return im.convert("RGB").tobytes()
