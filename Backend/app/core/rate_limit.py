"""Simple sliding-window rate limiter for authentication endpoints."""

from collections import defaultdict, deque
import math
import os
from threading import Lock
import time

from fastapi import HTTPException, Request, status  # pyright: ignore[reportMissingImports]


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window limiter keyed by scope and client IP."""

    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check_and_record(
        self,
        key: str,
        max_attempts: int,
        window_seconds: int,
        now: float | None = None,
    ) -> tuple[bool, int]:
        if max_attempts <= 0 or window_seconds <= 0:
            return True, 0

        current_time = time.monotonic() if now is None else now
        cutoff = current_time - window_seconds

        with self._lock:
            bucket = self._events[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= max_attempts:
                retry_after = max(1, math.ceil(window_seconds - (current_time - bucket[0])))
                return False, retry_after

            bucket.append(current_time)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._events.clear()


auth_rate_limiter = SlidingWindowRateLimiter()


def get_client_identifier(request: Request) -> str:
    """Extract the caller IP address for per-client rate limiting."""
    vercel_forwarded = request.headers.get("x-vercel-forwarded-for", "")
    if vercel_forwarded:
        first_hop = vercel_forwarded.split(",")[0].strip()
        if first_hop:
            return first_hop

    real_ip = request.headers.get("x-real-ip", "").strip()
    if real_ip:
        return real_ip

    if request.client and request.client.host:
        return request.client.host

    return "unknown"


def _read_positive_int_env(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return value if value > 0 else default


def require_auth_rate_limit(scope: str):
    """Return a FastAPI dependency that enforces per-IP limits on auth routes."""

    def dependency(request: Request) -> None:
        max_attempts = _read_positive_int_env("CCIRS_AUTH_RATE_LIMIT_MAX", 10)
        window_seconds = _read_positive_int_env("CCIRS_AUTH_RATE_LIMIT_WINDOW_SECONDS", 60)
        client_id = get_client_identifier(request)
        allowed, retry_after = auth_rate_limiter.check_and_record(
            f"{scope}:{client_id}",
            max_attempts=max_attempts,
            window_seconds=window_seconds,
        )
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many authentication attempts. Please try again later.",
                headers={"Retry-After": str(retry_after)},
            )

    return dependency
