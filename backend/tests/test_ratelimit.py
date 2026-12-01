from app.ratelimit import RateLimiter


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def test_blocks_after_the_limit_and_recovers_when_the_window_passes():
    clock = Clock()
    limiter = RateLimiter(max_calls=2, window_seconds=60, clock=clock)

    assert limiter.allow("a") and limiter.allow("a")
    assert not limiter.allow("a")

    clock.now = 61
    assert limiter.allow("a")


def test_keys_are_independent():
    limiter = RateLimiter(max_calls=1, window_seconds=60, clock=Clock())

    assert limiter.allow("north")
    assert limiter.allow("south")
    assert not limiter.allow("north")
