"""调试观察系统：录制、量化、拼图，让 agent 自己核对每帧表现。

用法：
    python3 -m pet.debug_vision all            # 跑全部过渡 + 状态，输出报告和图
    python3 -m pet.debug_vision trans sleep sleep_flat
    python3 -m pet.debug_vision state happy

输出目录：/home/agentuser/pet_out/debug/
"""
from __future__ import annotations

import json
import math
import os
import sys
from dataclasses import dataclass, asdict

from PIL import Image

from .core.behavior import State
from .core.clock import FakeClock
from .pet import Pet

OUT = "/home/agentuser/pet_out/debug"


# ---------- 度量 ----------

def bbox(im: Image.Image) -> tuple[int, int, int, int, int, int]:
    """返回 (x0, y0, x1, y1, w, h)。"""
    import numpy as np
    a = np.asarray(im.convert("RGB")).astype("float32")
    h, w = a.shape[:2]
    bg = np.median(np.stack([a[2, 2], a[2, w - 3], a[h - 3, 2], a[h - 3, w - 3]]), axis=0)
    m = (np.sqrt(((a - bg) ** 2).sum(axis=2)) > 45)
    rows = np.nonzero(m.sum(axis=1) > w * 0.015)[0]
    cols = np.nonzero(m.sum(axis=0) > h * 0.015)[0]
    if len(rows) == 0 or len(cols) == 0:
        return 0, 0, 0, 0, 0, 0
    y0, y1 = int(rows.min()), int(rows.max())
    x0, x1 = int(cols.min()), int(cols.max())
    return x0, y0, x1, y1, x1 - x0, y1 - y0


def head_width(im: Image.Image) -> int:
    import numpy as np
    a = np.asarray(im.convert("RGB")).astype("float32")
    h, w = a.shape[:2]
    bg = np.median(np.stack([a[2, 2], a[2, w - 3], a[h - 3, 2], a[h - 3, w - 3]]), axis=0)
    m = (np.sqrt(((a - bg) ** 2).sum(axis=2)) > 45)
    rows = np.nonzero(m.sum(axis=1) > w * 0.015)[0]
    if len(rows) == 0:
        return 0
    y0, y1 = int(rows.min()), int(rows.max())
    mid = y0 + int((y1 - y0) * 0.40)
    ws = [int(np.nonzero(m[y])[0].max() - np.nonzero(m[y])[0].min())
          for y in range(y0, mid) if m[y].sum() >= 12]
    return int(np.median(ws)) if ws else 0


def frame_diff(a: Image.Image, b: Image.Image) -> float:
    import numpy as np
    x = np.asarray(a.convert("RGB")).astype("int16")
    y = np.asarray(b.convert("RGB")).astype("int16")
    return float(np.abs(x - y).mean())


# ---------- 录制 ----------

@dataclass
class Frame:
    idx: int
    pose: str
    x0: int
    y0: int
    x1: int
    y1: int
    w: int
    h: int
    head: int
    diff: float          # 与上一帧的平均像素差
    img: Image.Image


def _gen(pet: Pet, fps: int, frames: int, t0: float):
    out = []
    dt = 1.0 / fps
    t = t0
    for i in range(frames):
        pet.clock.t = t
        img = pet.tick(dt=dt, now=t)
        t += dt
        yield img
    return


def record_transition(a: str, b: str, fps: int = 24, pre: float = 0.4, post: float = 0.9) -> list[Frame]:
    pet = Pet(clock=FakeClock(), seed=7)
    pose_a = a
    pet.compositor.current = pose_a
    pet.compositor.target = pose_a
    pet.compositor.t = 1.0
    pet.compositor._last_img = None
    pet.compositor._frozen_img = None
    pet._pose = pose_a
    pet.behavior.tick = lambda *a, **k: None   # 冻结状态机，只观察过渡本身
    # 状态要和姿态匹配，否则 tick 里的"睡眠醒来"逻辑会把姿态强行改掉
    _state_map = {"sleep": State.SLEEP, "sleep_flat": State.SLEEP,
                  "happy": State.HAPPY, "curious": State.CURIOUS,
                  "annoyed": State.ANNOYED, "cuddle": State.CUDDLE}
    pet.behavior.state = _state_map.get(pose_a, State.IDLE)
    pet._last_state = pet.behavior.state
    frames: list[Frame] = []
    t = 0.0
    prev = None
    # 前置：稳定在 a
    for img in _gen(pet, fps, int(pre * fps), 0.0):
        frames.append(Frame(len(frames), pose_a, *bbox(img), head_width(img),
                            0.0 if prev is None else frame_diff(prev, img), img))
        prev = img
    # 切换
    pet._pose = b
    pet.compositor._advance(b, 1.0 / fps)
    t = pre
    for img in _gen(pet, fps, int(post * fps), t):
        frames.append(Frame(len(frames), b, *bbox(img), head_width(img),
                            frame_diff(prev, img), img))
        prev = img
    return frames


def record_state(pose: str, seconds: float = 6.0, fps: int = 24) -> list[Frame]:
    pet = Pet(clock=FakeClock(), seed=7)
    pet._pose = pose
    pet._next_arbitrate = 1e9      # 锁定姿态，不让仲裁改
    pet._next_act_at = 1e9         # 禁用小动作，隔离观察
    pet._next_micro_at = 1e9
    pet._last_state = pet.behavior.state
    pet.behavior.tick = lambda *a, **k: None   # 冻结行为状态机，只观察姿态本身
    pet.compositor.current = pose
    pet.compositor.target = pose
    pet.compositor.t = 1.0
    pet.compositor._last_img = None
    pet.compositor._frozen_img = None
    frames: list[Frame] = []
    prev = None
    for i, img in enumerate(_gen(pet, fps, int(seconds * fps), 0.0)):
        frames.append(Frame(i, pose, *bbox(img), head_width(img),
                            0.0 if prev is None else frame_diff(prev, img), img))
        prev = img
    return frames


def record_micro(pose: str, micro_name: str, fps: int = 24) -> list[Frame]:
    """强制触发一个微表情/微动作，观察它的混合曲线是否平滑。"""
    pet = Pet(clock=FakeClock(), seed=7)
    pet._pose = pose
    pet.behavior.tick = lambda *a, **k: None
    pet._last_state = pet.behavior.state
    pet._next_arbitrate = 1e9
    pet._next_act_at = 1e9
    pet._next_micro_at = 0.0
    pet._micro_name = micro_name
    pet._micro_start = 0.0
    pet._micro_until = 0.8
    pet.compositor.current = pose
    pet.compositor.target = pose
    pet.compositor.t = 1.0
    pet.compositor._last_img = None
    pet.compositor._frozen_img = None
    frames: list[Frame] = []
    prev = None
    for i, img in enumerate(_gen(pet, fps, int(1.2 * fps), 0.0)):
        frames.append(Frame(i, pose, *bbox(img), head_width(img),
                            0.0 if prev is None else frame_diff(prev, img), img))
        prev = img
    return frames


# ---------- 分析 ----------

def analyze(frames: list[Frame], name: str) -> dict:
    """找出过渡/状态里的异常：跳帧、突变、单调性破坏。"""
    issues = []
    hs = [f.h for f in frames]
    ws = [f.w for f in frames]
    hd = [f.head for f in frames]
    df = [f.diff for f in frames]

    # 1) 相邻帧高度突变（> 12px 且相对 >8%）
    for i in range(1, len(frames)):
        dh = abs(hs[i] - hs[i - 1])
        # bbox 有阈值效应（趴姿更宽/头被遮挡时会整体跳一格），
        # 必须配合像素差一起看，否则是测量伪影
        if dh > 12 and dh / max(1, hs[i - 1]) > 0.08 and df[i] > 5.5:
            issues.append({
                "type": "height_jump", "frame": i,
                "detail": f"高度 {hs[i-1]} → {hs[i]}（Δ{dh}）",
            })
        dw = abs(ws[i] - ws[i - 1])
        if dw > 14 and dw / max(1, ws[i - 1]) > 0.08 and df[i] > 5.5:
            issues.append({
                "type": "width_jump", "frame": i,
                "detail": f"宽度 {ws[i-1]} → {ws[i]}（Δ{dw}）",
            })
        if abs(hd[i] - hd[i - 1]) > 8 and df[i] > 5.5:
            issues.append({
                "type": "head_jump", "frame": i,
                "detail": f"头宽 {hd[i-1]} → {hd[i]}",
            })

    # 2) 像素差尖峰（比中位数大 3 倍以上，且绝对值 > 6）
    if len(df) > 3:
        med = sorted(df[1:])[len(df[1:]) // 2]
        for i in range(1, len(df)):
            if df[i] > max(6.0, med * 3) :
                issues.append({
                    "type": "diff_spike", "frame": i,
                    "detail": f"帧差 {df[i]:.1f}（中位 {med:.1f}）",
                })

    # 3) 回弹检测：只有"目标比起点矮"时，中途升高才算异常
    #    （cuddle→idle 这类目标本来就更高，中途变高是正常的）
    if len(hs) > 6 and hs[-1] < hs[0] - 3:
        peak = max(range(len(hs)), key=lambda i: hs[i])
        if peak not in (0, len(hs) - 1) and hs[peak] > hs[0] + 6:
            issues.append({
                "type": "height_bump", "frame": peak,
                "detail": f"目标是变矮的（{hs[0]}→{hs[-1]}），但中途升到 {hs[peak]}",
            })

    # 4) 单调性：过渡期间高度应单向推进，允许 3px 噪声
    body = hs[2:-2] if len(hs) > 8 else hs
    if len(body) > 4:
        direction = 1 if hs[-1] > hs[0] else -1
        if abs(hs[-1] - hs[0]) > 6:
            reversals = []
            for i in range(1, len(body)):
                step = body[i] - body[i-1]
                if step * direction < -3:
                    reversals.append(i + (2 if len(hs) > 8 else 0))
            if len(reversals) >= 2:
                issues.append({
                    "type": "non_monotonic", "frame": reversals[0],
                    "detail": f"高度应{'升' if direction>0 else '降'}（{hs[0]}→{hs[-1]}），"
                              f"但有 {len(reversals)} 处反向",
                })
            # 回弹：最后 15% 反向
            tail = len(hs) - max(2, int(len(hs) * 0.15))
            if hs[-1] != hs[tail]:
                tail_dir = (hs[-1] - hs[tail])
                if tail_dir * direction < -4:
                    issues.append({
                        "type": "tail_rebound", "frame": tail,
                        "detail": f"结尾反向：{hs[tail]} → {hs[-1]}",
                    })

    return {
        "name": name,
        "frames": len(frames),
        "height": {"min": min(hs), "max": max(hs), "first": hs[0], "last": hs[-1]},
        "width": {"min": min(ws), "max": max(ws)},
        "head": {"min": min(hd), "max": max(hd)},
        "max_diff": round(max(df), 1) if df else 0,
        "issues": issues,
    }


# ---------- 可视化 ----------

def strip(frames: list[Frame], picks: list[int], path: str) -> None:
    n = len(picks)
    sheet = Image.new("RGB", (240 * n + 10 * (n - 1), 250), (255, 255, 255))
    for i, idx in enumerate(picks):
        idx = min(idx, len(frames) - 1)
        sheet.paste(frames[idx].img, (i * 250, 0))
    sheet = sheet.resize((sheet.width * 2, sheet.height * 2), Image.LANCZOS)
    sheet.save(path)


def gif(frames: list[Frame], path: str, fps: int = 24) -> None:
    imgs = [f.img for f in frames]
    imgs[0].save(path, save_all=True, append_images=imgs[1:],
                 duration=int(1000 / fps), loop=0, optimize=True)


def line_chart(frames: list[Frame], path: str) -> None:
    """高度/头宽随帧变化的折线图（纯 PIL 画，不依赖 matplotlib）。"""
    from PIL import ImageDraw
    W, H = 900, 300
    img = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(img)
    hs = [f.h for f in frames]
    hd = [f.head for f in frames]
    lo = min(min(hs), min(hd)) - 5
    hi = max(max(hs), max(hd)) + 5
    n = max(1, len(frames) - 1)
    for series, color in ((hs, (30, 90, 200)), (hd, (200, 60, 60))):
        pts = [(int(i / n * (W - 40)) + 20,
                int(H - 30 - (v - lo) / max(1, hi - lo) * (H - 60))) for i, v in enumerate(series)]
        d.line(pts, fill=color, width=2)
    d.text((20, 8), f"height(blue) head(red)  frames={len(frames)}", fill=(0, 0, 0))
    img.save(path)


# ---------- 入口 ----------

def run_one(kind: str, a: str, b: str | None = None) -> dict:
    if kind == "trans":
        fr = record_transition(a, b)
        name = f"trans_{a}_{b}"
    else:
        fr = record_state(a)
        name = f"state_{a}"
    rep = analyze(fr, name)
    os.makedirs(OUT, exist_ok=True)
    n = len(fr)
    picks = [int(i * (n - 1) / 7) for i in range(8)]
    strip(fr, picks, os.path.join(OUT, f"{name}_strip.png"))
    line_chart(fr, os.path.join(OUT, f"{name}_chart.png"))
    if kind == "trans":
        gif(fr, os.path.join(OUT, f"{name}.gif"))
    rep["strip"] = os.path.join(OUT, f"{name}_strip.png")
    rep["chart"] = os.path.join(OUT, f"{name}_chart.png")
    return rep


ALL_TRANSITIONS = [
    ("idle", "curious"), ("idle", "happy"), ("idle", "annoyed"),
    ("idle", "sleep"), ("idle", "cuddle"), ("idle", "startled"),
    ("sleep", "sleep_flat"), ("sleep_flat", "sleep"), ("sleep", "idle"),
    ("happy", "idle"), ("happy", "curious"), ("happy", "annoyed"),
    ("happy", "cuddle"), ("curious", "idle"), ("curious", "cuddle"),
    ("annoyed", "idle"), ("cuddle", "idle"), ("startled", "idle"),
    ("idle", "scratch_ear"), ("idle", "lick_paw"),
    ("scratch_ear", "idle"), ("lick_paw", "idle"),
]


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd = argv[1]
    reports = []
    if cmd == "all":
        for a, b in ALL_TRANSITIONS:
            r = run_one("trans", a, b)
            reports.append(r)
            flag = "❌" if r["issues"] else "✅"
            print(f"{flag} {r['name']:<28} h={r['height']['min']}-{r['height']['max']} "
                  f"issues={len(r['issues'])}")
        for st in ("idle", "curious", "happy", "annoyed", "cuddle"):
            r = run_one("state", st)
            reports.append(r)
            flag = "❌" if r["issues"] else "✅"
            print(f"{flag} {r['name']:<28} issues={len(r['issues'])}")
    elif cmd == "trans":
        r = run_one("trans", argv[2], argv[3])
        reports.append(r)
        print(json.dumps(r, ensure_ascii=False, indent=2))
    elif cmd == "state":
        r = run_one("state", argv[2])
        reports.append(r)
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print(__doc__)
        return 2

    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "report.json"), "w") as f:
        json.dump(reports, f, ensure_ascii=False, indent=2)
    bad = [r for r in reports if r["issues"]]
    print(f"\n== {len(reports)} 项检查，{len(bad)} 项有问题 ==")
    for r in bad:
        print(f"\n{r['name']}:")
        for it in r["issues"][:6]:
            print(f"  - [{it['type']}] 帧{it['frame']}: {it['detail']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
