import time

from pet.core.params import AnimParams
from pet.pet import Pet
from pet.core.clock import FakeClock
from pet.render.rgb565 import to_rgb565_bytes


def test_frame_size_and_format():
    pet = Pet(clock=FakeClock(), seed=1)
    img = pet.tick(dt=0.04, now=0.04)
    assert img.size == (240, 240)
    raw = to_rgb565_bytes(img)
    assert len(raw) == 240 * 240 * 2


def test_frame_has_content():
    pet = Pet(clock=FakeClock(), seed=1)
    img = pet.tick(dt=0.04, now=0.04)
    colors = img.getcolors(maxcolors=256 * 256)
    assert colors is not None and len(colors) > 10


def test_render_performance():
    pet = Pet(clock=FakeClock(), seed=1)
    n = 60
    t0 = time.perf_counter()
    for i in range(n):
        pet.tick(dt=1 / 24, now=i / 24)
    each = (time.perf_counter() - t0) / n
    assert each <= 0.025, f"{each * 1000:.1f}ms/frame"


def test_params_defaults():
    p = AnimParams()
    assert 0.0 <= p.eye_open <= 1.0
    assert p.mouth in {"smile", "open", "small", "flat", "o"}
