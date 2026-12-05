"""板子适配层：framebuffer 输出 / LRADC 按键 / ALSA 播放。

设计原则：服务器上 import 不崩，所有硬件访问延迟到真正使用时。
真机参数（分辨率/位深/按键码）由 probe() 探测，不写死。
"""
from __future__ import annotations

import glob
import os
import struct
import subprocess
from dataclasses import dataclass

from PIL import Image


@dataclass
class FbInfo:
    path: str
    width: int
    height: int
    bpp: int
    line_length: int


class Board:
    def __init__(self, fb_path: str = "/dev/fb0") -> None:
        self.fb_path = fb_path
        self.fb: FbInfo | None = None
        self.kbd_path: str | None = None
        self._keymap: dict[int, str] = {}

    # ---------- 探测 ----------

    def probe(self) -> dict:
        info = {"fb": None, "input": [], "alsa": []}
        self.fb = self._probe_fb()
        if self.fb:
            info["fb"] = {
                "path": self.fb.path, "size": (self.fb.width, self.fb.height),
                "bpp": self.fb.bpp, "line_length": self.fb.line_length,
            }
        info["input"] = self._list_inputs()
        info["alsa"] = self._list_alsa()
        return info

    def _probe_fb(self) -> FbInfo | None:
        if not os.path.exists(self.fb_path):
            return None
        base = f"/sys/class/graphics/{os.path.basename(self.fb_path)}"
        try:
            vs = open(os.path.join(base, "virtual_size")).read().strip()
            w, h = [int(x) for x in vs.split(",")]
            bpp = int(open(os.path.join(base, "bits_per_pixel")).read().strip())
            stride = int(open(os.path.join(base, "stride")).read().strip())
        except (OSError, ValueError):
            return None
        return FbInfo(self.fb_path, w, h, bpp, stride)

    def _list_inputs(self) -> list[str]:
        out = []
        for p in sorted(glob.glob("/dev/input/event*")):
            name_path = f"/sys/class/input/{os.path.basename(p)}/device/name"
            try:
                name = open(name_path).read().strip()
            except OSError:
                name = "?"
            out.append(f"{p} :: {name}")
        return out

    def _list_alsa(self) -> list[str]:
        try:
            r = subprocess.run(["aplay", "-l"], capture_output=True, text=True, timeout=5)
            return [ln.strip() for ln in r.stdout.splitlines() if "card" in ln]
        except (OSError, subprocess.SubprocessError):
            return []

    # ---------- 显示 ----------

    def _to_fb_bytes(self, img: Image.Image) -> bytes:
        assert self.fb is not None
        rgb = img.convert("RGB")
        if self.fb.bpp == 16:
            from ..render.rgb565 import to_rgb565_bytes

            return to_rgb565_bytes(rgb)
        if self.fb.bpp == 32:
            # XRGB8888 / ARGB8888：多数全志板子是小端 BGRA
            return rgb.convert("RGBA").tobytes("raw", "BGRA")
        raise ValueError(f"unsupported bpp: {self.fb.bpp}")

    def show(self, img: Image.Image) -> None:
        if self.fb is None:
            self.fb = self._probe_fb()
        if self.fb is None:
            raise RuntimeError("no framebuffer found")
        if img.size != (self.fb.width, self.fb.height):
            img = img.resize((self.fb.width, self.fb.height), Image.BILINEAR)
        data = self._to_fb_bytes(img)
        with open(self.fb.path, "r+b", buffering=0) as f:
            f.seek(0)
            f.write(data)

    # ---------- 按键 ----------

    KEYMAP = {
        2: "1", 3: "2", 4: "3", 5: "4",      # KEY_1..KEY_4
        155: "1", 310: "2", 463: "3", 599: "4",  # 已知 LRADC 扫描码（真机确认）
        28: "1", 57: "2", 42: "3", 44: "4",   # 某些镜像映射到 enter/space/f/g
    }

    def open_keys(self, path: str | None = None) -> None:
        if path:
            self.kbd_path = path
        elif self.kbd_path is None:
            events = sorted(glob.glob("/dev/input/event*"))
            self.kbd_path = events[0] if events else None
        # 不做持久 fd，poll_keys 每次自行 open/close，避免泄漏

    def poll_keys(self) -> list[str]:
        """非阻塞读取按键事件，返回按下的键（'1'..'4'）。"""
        if not self.kbd_path or not os.path.exists(self.kbd_path):
            return []
        keys = []
        try:
            fd = os.open(self.kbd_path, os.O_RDONLY | os.O_NONBLOCK)
        except OSError:
            return []
        try:
            while True:
                data = os.read(fd, 24)
                if len(data) < 24:
                    break
                _sec, _usec, etype, code, value = struct.unpack("<qqHHi", data)
                if etype == 1 and value == 1:
                    k = self.KEYMAP.get(code)
                    if k:
                        keys.append(k)
        except BlockingIOError:
            pass
        finally:
            os.close(fd)
        return keys

    # ---------- 声音 ----------

    def play(self, wav_path: str) -> None:
        try:
            subprocess.Popen(["aplay", "-q", wav_path],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass
