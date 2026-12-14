"""Unit tests of the sign-in rate limit (fixed window). No database needed.

Run: python tests/test_ratelimit.py
"""
from hms import ratelimit


def test_fixed_window():
    key = "unit.test@hospital.uz"
    ratelimit.reset(key)
    t0 = 1000.0

    for i in range(ratelimit.LIMIT - 1):
        ratelimit.record_failure(key, now=t0 + i)
        assert ratelimit.seconds_left(key, now=t0 + i) == 0, "below the limit nobody is blocked"

    ratelimit.record_failure(key, now=t0 + 4)
    assert ratelimit.seconds_left(key, now=t0 + 5) == ratelimit.WINDOW - 5 + 1, "blocked until the window ends"
    assert ratelimit.seconds_left("someone.else@hospital.uz", now=t0 + 5) == 0, "other keys are not affected"

    assert ratelimit.seconds_left(key, now=t0 + ratelimit.WINDOW) == 0, "the window is over, try again"
    ratelimit.record_failure(key, now=t0 + ratelimit.WINDOW + 1)
    assert ratelimit.seconds_left(key, now=t0 + ratelimit.WINDOW + 2) == 0, "a new window starts with one failure"

    ratelimit.reset(key)
    print("Rate limit: fixed window tests passed")


def test_reset_and_purge():
    key = "reset.test@hospital.uz"
    for _ in range(ratelimit.LIMIT):
        ratelimit.record_failure(key, now=5000.0)
    assert ratelimit.seconds_left(key, now=5001.0) > 0
    ratelimit.reset(key)
    assert ratelimit.seconds_left(key, now=5001.0) == 0, "a successful sign-in clears the counter"

    for i in range(ratelimit.PURGE_AT + 5):
        ratelimit.record_failure(f"old{i}@mail.uz", now=10.0)
    ratelimit.record_failure("fresh@mail.uz", now=10.0 + ratelimit.WINDOW * 2)
    assert len(ratelimit._windows) < ratelimit.PURGE_AT, "expired windows are purged"
    print("Rate limit: reset and purge tests passed")


if __name__ == "__main__":
    test_fixed_window()
    test_reset_and_purge()
