"""板子适配层：framebuffer 输出 / LRADC 按键 / ALSA 播放。

设计原则：服务器上 import 不崩，所有硬件访问延迟到真正使用时。
真机参数（分辨率/位深/按键码）由 probe() 探测，不写死。
"""
from __future__ import annotations

import glob
import os
import struct
import subprocess
import sys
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
        self._key_fd: int | None = None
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
        """打开按键设备并保持 fd（每帧开关会丢事件）。"""
        if path:
            self.kbd_path = path
        elif self.kbd_path is None:
            events = sorted(glob.glob("/dev/input/event*"))
            # 优先选名字含 lradc / 7030800 的设备
            for p in events:
                try:
                    name = open(f"/sys/class/input/{os.path.basename(p)}/device/name").read()
                except OSError:
                    name = ""
                if "lradc" in name.lower() or "7030800" in name:
                    self.kbd_path = p
                    break
            # 已知板子的按键固定是 event1，作为兜底
            if self.kbd_path is None and "/dev/input/event1" in events:
                self.kbd_path = "/dev/input/event1"
            if self.kbd_path is None:
                self.kbd_path = events[0] if events else None
        if self.kbd_path and self._key_fd is None:
            try:
                self._key_fd = os.open(self.kbd_path, os.O_RDONLY | os.O_NONBLOCK)
                print(f"keys: {self.kbd_path} opened", flush=True)
            except OSError as e:
                print(f"keys: open failed {e}", file=sys.stderr, flush=True)

    def poll_keys(self) -> list[str]:
        """非阻塞读取按键事件。未知键码返回 '?<code>'，便于真机校准。"""
        if self._key_fd is None:
            self.open_keys()
        if self._key_fd is None:
            return []
        keys: list[str] = []
        while True:
            try:
                data = os.read(self._key_fd, 24 * 32)
            except BlockingIOError:
                break
            except OSError:
                return keys
            if not data:
                break
            for i in range(0, len(data) - 23, 24):
                _s, _u, etype, code, value = struct.unpack("<qqHHi", data[i:i + 24])
                if etype == 1 and value == 1:
                    k = self.KEYMAP.get(code)
                    keys.append(k if k else f"?{code}")
        return keys

    def close(self) -> None:
        if self._key_fd is not None:
            try:
                os.close(self._key_fd)
            except OSError:
                pass
            self._key_fd = None

    # ---------- 声音 ----------

    def play(self, wav_path: str) -> None:
        try:
            subprocess.Popen(["aplay", "-q", wav_path],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass
