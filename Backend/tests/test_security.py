from app.core.rate_limit import SlidingWindowRateLimiter
from app.core.security import hash_password, verify_password


def test_password_hash_verifies_without_exposing_plaintext():
    password = "MySecurePassword123"

    hashed = hash_password(password)

    assert hashed != password
    assert verify_password(password, hashed)
    assert not verify_password("WrongPassword123", hashed)


def test_sliding_window_rate_limiter_enforces_limit_and_window_expiry():
    limiter = SlidingWindowRateLimiter()

    assert limiter.check_and_record("login:1.2.3.4", max_attempts=2, window_seconds=60, now=100.0) == (True, 0)
    assert limiter.check_and_record("login:1.2.3.4", max_attempts=2, window_seconds=60, now=110.0) == (True, 0)

    allowed, retry_after = limiter.check_and_record("login:1.2.3.4", max_attempts=2, window_seconds=60, now=120.0)
    assert allowed is False
    assert retry_after == 40

    # Other scopes/IPs stay unaffected and expired entries clear after the window.
    assert limiter.check_and_record("login:5.6.7.8", max_attempts=2, window_seconds=60, now=120.0) == (True, 0)
    assert limiter.check_and_record("login:1.2.3.4", max_attempts=2, window_seconds=60, now=161.0) == (True, 0)
