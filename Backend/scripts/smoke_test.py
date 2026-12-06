"""Run safe live checks against an already-deployed CCIRS API."""

import os
import sys
import time

import httpx


def main() -> int:
    base_url = os.getenv("CCIRS_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    email = os.getenv("CCIRS_SMOKE_STUDENT_EMAIL", "")
    password = os.getenv("CCIRS_SMOKE_STUDENT_PASSWORD", "")
    if not email or not password:
        print("Set CCIRS_SMOKE_STUDENT_EMAIL and CCIRS_SMOKE_STUDENT_PASSWORD in the environment.")
        return 2

    with httpx.Client(base_url=base_url, timeout=10) as client:
        health = client.get("/health")
        if health.status_code != 200 or health.json().get("status") != "healthy":
            print("Health check failed.")
            return 1
        print("PASS /health")

        login = client.post(
            "/auth/login",
            json={"email": email, "password": password},
        )
        if login.status_code != 200 or not login.json().get("access_token"):
            print(f"Student login failed (HTTP {login.status_code}).")
            return 1
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        print("PASS student authentication")

        before = client.get("/complaints/me", headers=headers)
        if before.status_code != 200 or not isinstance(before.json(), list):
            print(f"Student complaint-list check failed (HTTP {before.status_code}).")
            return 1

        started = time.perf_counter()
        prediction = client.post(
            "/predict-category",
            headers=headers,
            json={"description": "The classroom projector is not turning on."},
        )
        elapsed = time.perf_counter() - started
        if prediction.status_code != 200:
            print(f"Prediction check failed (HTTP {prediction.status_code}).")
            return 1

        body = prediction.json()
        if (
            body.get("advisory_only") is not True
            or not isinstance(body.get("suggested_category"), str)
            or not 0 <= body.get("confidence", -1) <= 1
        ):
            print("Prediction response contract check failed.")
            return 1
        if elapsed >= 3:
            print(f"Prediction exceeded the 3-second target ({elapsed:.3f}s).")
            return 1
        print(f"PASS advisory prediction ({elapsed:.3f}s)")

        after = client.get("/complaints/me", headers=headers)
        if after.status_code != 200 or after.json() != before.json():
            print("Prediction changed the smoke student's complaints.")
            return 1
        print("PASS prediction left complaint records unchanged")

    return 0


if __name__ == "__main__":
    sys.exit(main())
