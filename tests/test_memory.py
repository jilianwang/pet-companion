import random

from pet.core.memory import Memory


def test_record_and_gap():
    m = Memory()
    m.record_interaction(10.0)
    m.record_interaction(15.0)
    assert m.interaction_count == 2
    assert m.gaps == [5.0]
    assert m.gap_since_last(20.0) == 5.0


def test_recognition_delay_none_for_short_gap():
    m = Memory()
    m.record_interaction(0.0)
    rng = random.Random(1)
    assert m.recognition_delay(10.0, rng) == 0.0


def test_recognition_delay_long_gap():
    m = Memory()
    m.record_interaction(0.0)
    rng = random.Random(1)
    d = m.recognition_delay(1000.0, rng)
    assert 0.30 <= d <= 0.50


def test_fuzzy_last_seen_has_error():
    m = Memory()
    m.record_interaction(0.0)
    vals = {m.fuzzy_last_seen(1800.0) for _ in range(20)}
    # 带随机误差，但量级稳定在分钟级
    assert all("分钟" in v for v in vals), vals


def test_snapshot_shape():
    m = Memory()
    m.record_interaction(0.0)
    snap = m.snapshot()
    assert "interaction_count" in snap and snap["interaction_count"] == 1
