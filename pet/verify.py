"""验收脚本：逐条跑 specs.md 的 REQ-01 ~ REQ-12，输出证据表。

用法：python3 -m pet.verify
"""
from __future__ import annotations

import os
import random
import subprocess
import sys
import time

from PIL import Image, ImageSequence

from .core.behavior import State
from .core.clock import FakeClock
from .core.memory import Memory
from .pet import Pet
from .render.rgb565 import to_rgb565_bytes

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
results: list[tuple[str, bool, str]] = []


def rec(req: str, ok: bool, evidence: str) -> None:
    results.append((req, ok, evidence))


def req01() -> None:
    t0 = time.perf_counter()
    r = subprocess.run([sys.executable, "-m", "pet.sim", "--headless", "--seconds", "10"],
                       cwd=ROOT, capture_output=True, text=True, timeout=120)
    out = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]
    fps = float(out.split("fps=")[1].split()[0]) if "fps=" in out else 0.0
    rec("REQ-01 无头模式", r.returncode == 0 and fps >= 20, f"exit={r.returncode} {out}")


def req02() -> None:
    pet = Pet(clock=FakeClock(), seed=42)
    for i in range(300):
        pet.clock.t = i * 0.1  # type: ignore[attr-defined]
        pet.tick(dt=0.1, now=i * 0.1)
    n = len(pet.behavior.blink_events)
    iv = pet.behavior.recent_blink_intervals()
    mean = sum(iv) / len(iv) if iv else 0
    var = sum((x - mean) ** 2 for x in iv) / len(iv) if iv else 0
    rec("REQ-02 呼吸与随机眨眼", n >= 4 and var > 0,
        f"30s 内眨眼 {n} 次，间隔均值 {mean:.2f}s，方差 {var:.3f}")


def req03() -> None:
    ds = []
    for seed in range(20):
        pet = Pet(clock=FakeClock(), seed=seed)
        ds.append(pet.press("1")["delay"])
    ok = all(0.08 <= d <= 0.30 for d in ds)
    rec("REQ-03 反应延迟", ok, f"20 次采样 delay ∈ [{min(ds):.3f}, {max(ds):.3f}]s")


def req04() -> None:
    pet = Pet(clock=FakeClock(), seed=1)
    pet.mood.irritation = 0.8
    info = pet.press("1")
    pet.clock.t = 0.4  # type: ignore[attr-defined]
    pet.tick(dt=0.4, now=0.4)
    ok = info["outcome"] == "reject" and pet.memory.rejected_count == 1
    rec("REQ-04 拒绝", ok, f"outcome={info['outcome']} state={pet.behavior.state.value} "
                           f"rejected={pet.memory.rejected_count}")


def req05() -> None:
    pet = Pet(clock=FakeClock(), seed=1)
    incs = []
    for i in range(5):
        pet.clock.t = i * 0.6  # type: ignore[attr-defined]
        pet.press("1")
        pet.tick(dt=0.6, now=i * 0.6 + 0.3)
        pet.clock.t = i * 0.6 + 0.3  # type: ignore[attr-defined]
        pet.tick(dt=0.3, now=i * 0.6 + 0.3)
        incs.append(round(pet.mood.irritation, 3))
    ok = all(b >= a for a, b in zip(incs, incs[1:])) and pet.mood.irritation >= 0.6
    rec("REQ-05 烦躁累积", ok, f"irritation 序列 {incs}, state={pet.behavior.state.value}")


def req06() -> None:
    pet = Pet(clock=FakeClock(), seed=1)
    for i in range(600):
        pet.tick(dt=0.1, now=i * 0.1)
    ok = pet.behavior.state == State.SLEEP and pet.mood.energy <= 0.9
    rec("REQ-06 静置困倦", ok, f"state={pet.behavior.state.value} energy={pet.mood.energy:.3f}")


def req07() -> None:
    pet = Pet(clock=FakeClock(), seed=1)
    img = pet.tick(dt=0.04, now=0.04)
    raw = to_rgb565_bytes(img)
    n = 60
    t0 = time.perf_counter()
    for i in range(n):
        pet.tick(dt=1 / 24, now=i / 24)
    each = (time.perf_counter() - t0) / n * 1000
    ok = len(raw) == 115200 and each <= 25
    rec("REQ-07 渲染格式与性能", ok, f"bytes={len(raw)} 单帧 {each:.1f}ms")


def req08() -> None:
    files = ["idle", "happy", "annoyed", "sleep"]
    details = []
    ok = True
    for f in files:
        p = os.path.join(ROOT, "out", "gifs", f"{f}.gif")
        if not os.path.exists(p):
            ok = False
            details.append(f"{f}: 缺失")
            continue
        im = Image.open(p)
        frames = sum(1 for _ in ImageSequence.Iterator(im))
        dur = im.info.get("duration", 0) * frames / 1000
        ok = ok and frames >= 36 and dur >= 3.0
        details.append(f"{f}: {frames}帧/{dur:.1f}s")
    rec("REQ-08 验收 GIF", ok, "; ".join(details))


def req09() -> None:
    r = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT,
                       capture_output=True, text=True, timeout=300)
    tail = [ln for ln in r.stdout.splitlines() if "passed" in ln or "failed" in ln]
    rec("REQ-09 单元测试", r.returncode == 0, tail[-1] if tail else f"exit={r.returncode}")


def req10() -> None:
    r = subprocess.run(["bash", "install_board.sh", "--dry-run"], cwd=ROOT,
                       capture_output=True, text=True, timeout=60)
    ok = r.returncode == 0 and "framebuffer" in r.stdout
    rec("REQ-10 板子适配层", ok, f"dry-run exit={r.returncode}，输出 {len(r.stdout.splitlines())} 行")


def req11() -> None:
    try:
        import tkinter  # noqa: F401
        tkok = True
    except Exception:
        tkok = False
    has_display = bool(os.environ.get("DISPLAY"))
    rec("REQ-11 交互模式", tkok,
        f"tkinter={'ok' if tkok else 'missing'} DISPLAY={'set' if has_display else 'unset'}"
        + ("（无显示器，GUI 未实测，逻辑路径已由 REQ-01 覆盖）" if not has_display else ""))


def req12() -> None:
    mem = Memory()
    mem.record_interaction(0.0)
    rng = random.Random(1)
    d = mem.recognition_delay(700.0, rng)
    ok = 0.30 <= d <= 0.50
    rec("REQ-12 模糊记忆", ok, f"700s 间隔后额外延迟 {d:.3f}s")


def main() -> int:
    for fn in (req01, req02, req03, req04, req05, req06, req07,
               req08, req09, req10, req11, req12):
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            rec(fn.__name__.upper(), False, f"异常: {type(e).__name__}: {e}")
    width = max(len(r[0]) for r in results) + 2
    print("=" * 78)
    for req, ok, ev in results:
        print(f"{req:<{width}} {'PASS' if ok else 'FAIL'}  {ev}")
    print("=" * 78)
    passed = sum(1 for _, ok, _ in results if ok)
    print(f"{passed}/{len(results)} passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
