from pet.core.behavior import Behavior, State
from pet.core.clock import FakeClock
from pet.core.memory import Memory
from pet.core.mood import Mood
from pet.pet import Pet


def make_pet(seed=1):
    clock = FakeClock()
    return Pet(clock=clock, seed=seed), clock


def test_reaction_delay_in_window():
    pet, clock = make_pet()
    info = pet.press("1")
    assert 0.08 <= info["delay"] <= 0.30, info
    assert info["outcome"] == "touch"


def test_delay_not_instant():
    pet, clock = make_pet()
    pet.press("1")
    clock.advance(0.05)
    pet.tick(dt=0.05)
    assert pet.behavior.state == State.IDLE
    clock.advance(0.25)
    pet.tick(dt=0.25)
    assert pet.behavior.state != State.IDLE


def test_reject_when_irritated():
    pet, clock = make_pet()
    pet.mood.irritation = 0.8
    info = pet.press("1")
    assert info["outcome"] == "reject"
    clock.advance(0.3)
    pet.tick(dt=0.3)
    assert pet.behavior.state == State.ANNOYED
    assert pet.memory.rejected_count == 1


def test_five_presses_escalate():
    pet, clock = make_pet()
    for _ in range(5):
        clock.advance(0.6)
        pet.press("1")
        pet.tick(dt=0.6)
        clock.advance(0.3)
        pet.tick(dt=0.3)
    assert pet.mood.irritation >= 0.6, pet.mood.irritation
    assert pet.behavior.state == State.ANNOYED


def test_blinks_are_random_but_frequent():
    pet, clock = make_pet(seed=42)
    for i in range(300):  # 30 秒
        clock.advance(0.1)
        pet.tick(dt=0.1)
    assert len(pet.behavior.blink_events) >= 4, pet.behavior.blink_events
    intervals = pet.behavior.recent_blink_intervals()
    if len(intervals) >= 2:
        mean = sum(intervals) / len(intervals)
        var = sum((x - mean) ** 2 for x in intervals) / len(intervals)
        assert var > 0.0, "眨眼间隔不应完全固定"


def test_idle_goes_to_sleep():
    pet, clock = make_pet()
    for _ in range(600):  # 60 秒
        clock.advance(0.1)
        pet.tick(dt=0.1)
    assert pet.behavior.state == State.SLEEP
    assert pet.mood.energy <= 0.9


def test_wake_up_on_press():
    pet, clock = make_pet()
    for _ in range(600):
        clock.advance(0.1)
        pet.tick(dt=0.1)
    assert pet.behavior.state == State.SLEEP
    info = pet.press("1")
    # 醒来 + 反应延迟会额外加 0.25s
    assert info["delay"] >= 0.3
    clock.advance(0.6)
    pet.tick(dt=0.6)
    assert pet.behavior.state != State.SLEEP


def test_recognition_delay_after_long_gap():
    mem = Memory()
    mem.last_interaction_at = 0.0
    import random
    rng = random.Random(1)
    d = mem.recognition_delay(700.0, rng)
    assert 0.30 <= d <= 0.50
