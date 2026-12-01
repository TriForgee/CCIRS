import pytest
from fastapi.testclient import TestClient

import app.core.database as database
from app import main as main_module
from app.main import app, health_check
from app.core.security import hash_password


def test_health_check():
    assert health_check() == {"status": "healthy"}


@pytest.fixture
def isolated_database(tmp_path, monkeypatch):
    database_path = tmp_path / "test.db"
    monkeypatch.setattr(database, "DATABASE_PATH", database_path)
    database.create_tables()
    return database_path


def test_register_login_complaint_and_authorization(isolated_database):
    with TestClient(app) as client:
        registration = client.post(
            "/auth/register",
            json={
                "name": "Test Student",
                "student_id": "TEST-001",
                "email": "student@example.com",
                "password": "Password123",
            },
        )
        assert registration.status_code == 200

        login = client.post(
            "/auth/login",
            json={
                "email": "student@example.com",
                "password": "Password123",
            },
        )
        assert login.status_code == 200
        assert login.json()["role"] == "student"
        token = login.json()["access_token"]

        unauthorized = client.get("/complaints")
        assert unauthorized.status_code == 401
        invalid_token = client.get(
            "/complaints",
            headers={"Authorization": "Bearer invalid-token"},
        )
        assert invalid_token.status_code == 401

        created = client.post(
            "/complaints",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "category": "IT_Network",
                "description": "The campus Wi-Fi is unavailable.",
            },
        )
        assert created.status_code == 200

        complaints = client.get(
            "/complaints",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert complaints.status_code == 200
        assert len(complaints.json()) == 1
        assert complaints.json()[0]["category"] == "IT_Network"
        complaint_id = complaints.json()[0]["id"]
        complaint = client.get(
            f"/complaints/{complaint_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert complaint.status_code == 200
        assert complaint.json()["student_id"] == complaints.json()[0]["student_id"]
        assert complaint.json()["student_id"] == "TEST-001"


def test_unexpected_authentication_errors_are_not_reported_as_invalid_tokens(
    isolated_database,
    monkeypatch,
):
    def raise_unexpected_error(_token):
        raise RuntimeError("Unexpected token decoder failure")

    monkeypatch.setattr(
        main_module,
        "decode_access_token",
        raise_unexpected_error,
    )

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get(
            "/complaints",
            headers={"Authorization": "Bearer token"},
        )

    assert response.status_code == 500


def test_admin_can_list_and_update_complaints(isolated_database):
    database.create_admin(
        "Test Admin",
        "admin@example.com",
        hash_password("AdminPassword123"),
    )

    with TestClient(app) as client:
        login = client.post(
            "/auth/login",
            json={
                "email": "admin@example.com",
                "password": "AdminPassword123",
            },
        )
        assert login.status_code == 200
        assert login.json()["role"] == "admin"

        student = client.post(
            "/auth/register",
            json={
                "name": "Admin Test Student",
                "student_id": "ADMIN-TEST",
                "email": "admin-test-student@example.com",
                "password": "Password123",
            },
        )
        assert student.status_code == 200

        student_login = client.post(
            "/auth/login",
            json={
                "email": "admin-test-student@example.com",
                "password": "Password123",
            },
        )
        student_token = student_login.json()["access_token"]
        created = client.post(
            "/complaints",
            headers={"Authorization": f"Bearer {student_token}"},
            json={
                "category": "Electrical",
                "description": "The hallway light is flickering.",
            },
        )
        assert created.status_code == 200

        admin_token = login.json()["access_token"]
        complaints = client.get(
            "/complaints",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert complaints.status_code == 200
        assert len(complaints.json()) == 1

        complaint_id = complaints.json()[0]["id"]
        updated = client.patch(
            f"/complaints/{complaint_id}",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "status": "Resolved",
                "department": "Maintenance",
            },
        )
        assert updated.status_code == 200
        assert updated.json()["status"] == "Resolved"
