"""Check the SRS 50-concurrent-user list API target on a deployed service."""

import asyncio
import os
import sys
import time

import httpx


async def main() -> int:
    base_url = os.getenv("CCIRS_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    email = os.getenv("CCIRS_SMOKE_STUDENT_EMAIL", "")
    password = os.getenv("CCIRS_SMOKE_STUDENT_PASSWORD", "")
    if not email or not password:
        print("Set CCIRS_SMOKE_STUDENT_EMAIL and CCIRS_SMOKE_STUDENT_PASSWORD in the environment.")
        return 2

    async with httpx.AsyncClient(base_url=base_url, timeout=10) as client:
        login = await client.post("/auth/login", json={"email": email, "password": password})
        if login.status_code != 200:
            print(f"Student login failed (HTTP {login.status_code}).")
            return 1
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        async def request_complaints():
            started = time.perf_counter()
            response = await client.get("/complaints/me", headers=headers)
            return response, time.perf_counter() - started

        results = await asyncio.gather(*(request_complaints() for _ in range(50)))
        failures = [response.status_code for response, _ in results if response.status_code != 200]
        durations = sorted(duration for _, duration in results)
        max_seconds = durations[-1]
        p95_seconds = durations[int(len(durations) * 0.95) - 1]
        print(f"GET /complaints/me with 50 concurrent requests: p95={p95_seconds:.3f}s, max={max_seconds:.3f}s")
        if failures:
            print(f"{len(failures)} requests failed; first HTTP status: {failures[0]}.")
            return 1
        if max_seconds >= 2:
            print("SRS target not met: at least one list request took 2 seconds or more.")
            return 1
        print("PASS: all list requests returned HTTP 200 under 2 seconds.")
        return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
