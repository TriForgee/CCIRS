import pytest
from fastapi.testclient import TestClient

import app.core.database as database
from app import main as main_module
from app.main import app, health_check
from app.core.security import hash_password
from app.core.auth import create_access_token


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
                "department": "Computer Science",
                "email": "student@example.com",
                "password": "Password123",
            },
        )
        assert registration.status_code == 201
        connection = database.get_connection()
        stored_department = connection.execute(
            "SELECT department FROM User WHERE email = ?",
            ("student@example.com",),
        ).fetchone()[0]
        connection.close()
        assert stored_department == "Computer Science"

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
        assert created.status_code == 201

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
                "department": "Computer Software Engineering",
                "email": "admin-test-student@example.com",
                "password": "Password123",
            },
        )
        assert student.status_code == 201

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
        assert created.status_code == 201

        admin_token = login.json()["access_token"]
        complaints = client.get(
            "/complaints",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert complaints.status_code == 200
        assert len(complaints.json()) == 1

        complaint_id = complaints.json()[0]["id"]
        for next_status in ("In Progress", "Resolved"):
            updated = client.patch(
                f"/complaints/{complaint_id}",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={
                    "status": next_status,
                    "department": "Maintenance",
                },
            )
            assert updated.status_code == 200
            assert updated.json()["status"] == next_status

        for previous_status in ("Pending", "In Progress"):
            reversed_update = client.patch(
                f"/complaints/{complaint_id}",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={"status": previous_status},
            )
            assert reversed_update.status_code == 409
            assert (
                reversed_update.json()["detail"]
                == "Complaint status cannot move backwards"
            )

        direct_resolution = client.post(
            "/complaints",
            headers={"Authorization": f"Bearer {student_token}"},
            json={
                "category": "Electrical",
                "description": "The hallway lights are now working.",
            },
        )
        direct_resolution_id = direct_resolution.json()["id"]
        resolved = client.patch(
            f"/complaints/{direct_resolution_id}",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"status": "Resolved"},
        )
        assert resolved.status_code == 200
        assert resolved.json()["status"] == "Resolved"


def test_admin_partial_updates_preserve_existing_values(isolated_database):
    database.create_admin(
        "Test Admin",
        "admin-partial@example.com",
        hash_password("AdminPassword123"),
    )

    with TestClient(app) as client:
        admin_login = client.post(
            "/auth/login",
            json={
                "email": "admin-partial@example.com",
                "password": "AdminPassword123",
            },
        )
        admin_token = admin_login.json()["access_token"]

        client.post(
            "/auth/register",
            json={
                "name": "Partial Update Student",
                "student_id": "PARTIAL-001",
                "department": "Computer Science",
                "email": "partial@example.com",
                "password": "Password123",
            },
        )
        student_login = client.post(
            "/auth/login",
            json={
                "email": "PARTIAL@EXAMPLE.COM",
                "password": "Password123",
            },
        )
        student_token = student_login.json()["access_token"]
        created = client.post(
            "/complaints",
            headers={"Authorization": f"Bearer {student_token}"},
            json={
                "category": "Electrical",
                "description": "The light outside is broken.",
            },
        )
        complaint_id = created.json()["id"]

        department_update = client.patch(
            f"/complaints/{complaint_id}",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"department": "Maintenance"},
        )
        assert department_update.status_code == 200
        assert department_update.json()["status"] == "Pending"
        assert department_update.json()["department"] == "Maintenance"

        status_update = client.patch(
            f"/complaints/{complaint_id}",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"status": "Resolved"},
        )
        assert status_update.status_code == 200
        assert status_update.json()["status"] == "Resolved"
        assert status_update.json()["department"] == "Maintenance"


def test_token_for_nonexistent_or_wrong_role_user_is_rejected(isolated_database):
    with TestClient(app) as client:
        nonexistent = create_access_token({"sub": "999999", "role": "student"})
        response = client.get(
            "/complaints",
            headers={"Authorization": f"Bearer {nonexistent}"},
        )
        assert response.status_code == 401
        database.create_admin(
            "Role Check Admin",
            "role-check@example.com",
            hash_password("AdminPassword123"),
        )
        admin_row = database.get_user_by_email("role-check@example.com")
        wrong_role = create_access_token({"sub": str(admin_row[0]), "role": "student"})
        response = client.get(
            "/complaints",
            headers={"Authorization": f"Bearer {wrong_role}"},
        )
        assert response.status_code == 401


def test_students_can_only_edit_and_delete_their_own_complaints(isolated_database):
    with TestClient(app) as client:
        tokens = []
        for suffix in ("one", "two"):
            email = f"{suffix}@example.com"
            assert client.post("/auth/register", json={
                "name": f"Student {suffix}", "student_id": suffix,
                "department": "Computer Science",
                "email": email, "password": "Password123",
            }).status_code == 201
            login = client.post("/auth/login", json={"email": email, "password": "Password123"})
            tokens.append(login.json()["access_token"])

        headers_one = {"Authorization": f"Bearer {tokens[0]}"}
        headers_two = {"Authorization": f"Bearer {tokens[1]}"}
        created = client.post("/complaints", headers=headers_one, json={
            "category": "Electrical", "description": "The classroom lights are broken.",
        })
        complaint_id = created.json()["id"]

        my_complaints = client.get("/complaints/me", headers=headers_one)
        assert my_complaints.status_code == 200
        assert [complaint["id"] for complaint in my_complaints.json()] == [complaint_id]
        assert client.get("/complaints/me", headers=headers_two).json() == []

        assert client.put(f"/complaints/{complaint_id}", headers=headers_two, json={
            "category": "Electrical",
            "description": "Someone else is trying to change this complaint.",
        }).status_code == 403
        assert client.get(f"/complaints/{complaint_id}", headers=headers_two).status_code == 403
        edited = client.put(f"/complaints/{complaint_id}", headers=headers_one, json={
            "category": "Electrical",
            "description": "The classroom lights are fixed now.",
        })
        assert edited.status_code == 200
        assert edited.json()["category"] == "Electrical"
        assert edited.json()["description"] == "The classroom lights are fixed now."
        assert client.delete(f"/complaints/{complaint_id}", headers=headers_two).status_code == 403
        assert client.delete(f"/complaints/{complaint_id}", headers=headers_one).status_code == 200


def test_admin_registration_requires_single_use_organization_code(isolated_database):
    database.create_organization_code("test-org-code")
    with TestClient(app) as client:
        payload = {
            "name": "Registered Admin", "email": "new-admin@example.com",
            "password": "AdminPassword123", "admin_code": "wrong-code",
            "department": "Administration",
        }
        assert client.post("/auth/admin/register", json=payload).status_code == 403
        payload["admin_code"] = "test-org-code"
        assert client.post("/auth/admin/register", json=payload).status_code == 201
        payload["email"] = "second-admin@example.com"
        assert client.post("/auth/admin/register", json=payload).status_code == 403
        login = client.post("/auth/login", json={
            "email": "new-admin@example.com", "password": payload["password"],
        })
        assert login.status_code == 200
        assert login.json()["role"] == "admin"


def test_failed_admin_registration_does_not_consume_organization_code(isolated_database):
    database.create_organization_code("retryable-code")
    database.create_user(
        "Existing User",
        "EXISTING-001",
        "existing@example.com",
        hash_password("Password123"),
    )

    with TestClient(app) as client:
        duplicate = client.post("/auth/admin/register", json={
            "name": "Duplicate Admin",
            "email": "existing@example.com",
            "password": "AdminPassword123",
            "organization_code": "retryable-code",
            "department": "Administration",
        })
        assert duplicate.status_code == 409

        registered = client.post("/auth/admin/register", json={
            "name": "Retry Admin",
            "email": "retry@example.com",
            "password": "AdminPassword123",
            "organization_code": "retryable-code",
            "department": "Administration",
        })
        assert registered.status_code == 201


def test_invalid_registration_and_complaint_payloads_return_422(isolated_database):
    with TestClient(app) as client:
        invalid_registration = client.post("/auth/register", json={
            "name": "A", "student_id": "TEST-422", "email": "bad-email",
            "password": "short",
        })
        assert invalid_registration.status_code == 422
        assert isinstance(invalid_registration.json()["detail"], str)

        client.post("/auth/register", json={
            "name": "Validation Student", "student_id": "TEST-VALID",
            "department": "Telecommunication",
            "email": "valid@example.com", "password": "Password123",
        })
        login = client.post("/auth/login", json={
            "email": "valid@example.com", "password": "Password123",
        })
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        invalid_complaint = client.post("/complaints", headers=headers, json={
            "category": "Not_A_Real_Category", "description": "Too short",
        })
        assert invalid_complaint.status_code == 422
        assert isinstance(invalid_complaint.json()["detail"], str)


def test_student_cannot_use_admin_endpoints_or_change_admin_fields(isolated_database):
    with TestClient(app) as client:
        client.post("/auth/register", json={
            "name": "RBAC Student", "student_id": "RBAC-001",
            "department": "Electric Engineering",
            "email": "rbac@example.com", "password": "Password123",
        })
        login = client.post("/auth/login", json={
            "email": "rbac@example.com", "password": "Password123",
        })
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        assert client.get("/admin/complaints", headers=headers).status_code == 403
        assert client.get("/admin/stats", headers=headers).status_code == 403

        created = client.post("/complaints", headers=headers, json={
            "category": "Electrical", "description": "The hallway lights are broken.",
        })
        complaint_id = created.json()["id"]
        forbidden_update = client.patch(f"/complaints/{complaint_id}", headers=headers, json={
            "status": "Resolved",
        })
        assert forbidden_update.status_code == 403


def test_local_frontend_dev_server_is_allowed_by_cors():
    with TestClient(app) as client:
        response = client.options(
            "/auth/register",
            headers={
                "Origin": "http://localhost:5500",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5500"


def test_student_cannot_view_another_students_complaint(isolated_database):
    with TestClient(app) as client:
        client.post("/auth/register", json={
            "name": "Student One",
            "student_id": "IDOR-001",
            "department": "Civic Engineering",
            "email": "student1@example.com",
            "password": "Password123",
        })
        client.post("/auth/register", json={
            "name": "Student Two",
            "student_id": "IDOR-002",
            "department": "NSH",
            "email": "student2@example.com",
            "password": "Password123",
        })

        login1 = client.post("/auth/login", json={
            "email": "student1@example.com",
            "password": "Password123",
        })
        login2 = client.post("/auth/login", json={
            "email": "student2@example.com",
            "password": "Password123",
        })

        token1 = login1.json()["access_token"]
        token2 = login2.json()["access_token"]

        complaint = client.post(
            "/complaints",
            headers={"Authorization": f"Bearer {token1}"},
            json={
                "category": "IT_Network",
                "description": "My internet is not working.",
            },
        )
        assert complaint.status_code == 201

        complaint_id = complaint.json()["id"]

        response = client.get(
            f"/complaints/{complaint_id}",
            headers={"Authorization": f"Bearer {token2}"},
        )
        assert response.status_code == 403



def test_security_headers_are_present():
    response = client.get("/health")

    assert response.status_code == 200
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"

def test_security_headers_are_present():
    with TestClient(app) as client:
        response = client.get("/health")

        assert response.status_code == 200
        assert "default-src 'self'" in response.headers["Content-Security-Policy"]
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
