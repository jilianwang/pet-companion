from pet.core.mood import Mood


def test_energy_decays_over_60s():
    m = Mood()
    start = m.energy
    for _ in range(60):
        m.tick(1.0)
    assert start - m.energy >= 0.1, f"energy={m.energy}"


def test_irritation_decays_exponentially():
    m = Mood(irritation=1.0)
    m.tick(20.0)
    assert 0.3 < m.irritation < 0.45, m.irritation


def test_touch_combo_monotonic():
    m = Mood()
    incs = []
    now = 0.0
    for _ in range(5):
        incs.append(m.on_touch(now))
        now += 0.6
    assert all(b > a for a, b in zip(incs, incs[1:])), incs
    assert m.irritation >= 0.6, m.irritation


def test_closeness_grows_with_touch():
    m = Mood()
    before = m.closeness
    m.on_touch(0.0)
    assert m.closeness > before


def test_long_gap_resets_combo():
    m = Mood()
    m.on_touch(0.0)
    first = m.combo
    m.on_touch(10.0)  # 超过连击窗口
    assert m.combo == 0 and first == 0
