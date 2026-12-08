from http import client

import pytest
from fastapi.testclient import TestClient

import app.core.database as database
from app import main as main_module
from app.main import app, health_check
from app.core.security import hash_password
from app.core.auth import create_access_token



def login_user(client, email, password):
    response = client.post(
        "/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200
    return response


def csrf_headers(client):
    response = client.get("/auth/csrf")
    assert response.status_code == 200

    return {
        "X-CSRF-Token": response.json()["csrf_token"]
    }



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

        login = login_user(
            client, "student@example.com", "Password123"
        )
        assert login.json()["role"] == "student"

        unauthorized_client = TestClient(app)
        unauthorized = unauthorized_client.get("/complaints")
        assert unauthorized.status_code == 401
        unauthorized_client.close()

        # Check that an invalid cookie is rejected.
        client.cookies.clear()
        client.cookies.set(
            "ccirs_access_token",
            "invalid-token",
            domain="testserver.local",
            path="/",
        )

        invalid_token = client.get("/complaints")
        assert invalid_token.status_code == 401

        # Log in again to receive a fresh valid cookie.
        client.cookies.clear()
        login_user(client, "student@example.com", "Password123")

        created = client.post(
            "/complaints",
            headers=csrf_headers(client),
            json={
                "category": "IT_Network",
                "description": "The campus Wi-Fi is unavailable.",
            },
        )
        assert created.status_code == 201

        complaints = client.get("/complaints")
        assert complaints.status_code == 200
        assert len(complaints.json()) == 1
        assert complaints.json()[0]["category"] == "IT_Network"

        complaint_id = complaints.json()[0]["id"]
        complaint = client.get(f"/complaints/{complaint_id}")
        assert complaint.status_code == 200
        assert complaint.json()["student_id"] == "TEST-001"




def test_unexpected_authentication_errors_are_not_reported_as_invalid_tokens(
    isolated_database,
    monkeypatch,
):
    with TestClient(app, raise_server_exceptions=False) as client:
        client.post("/auth/register", json={
            "name": "Error Test",
            "student_id": "ERROR-001",
            "department": "Computer Science",
            "email": "error@example.com",
            "password": "Password123",
        })

        login_user(client, "error@example.com", "Password123")

        def raise_unexpected_error(_token):
            raise RuntimeError("Unexpected token decoder failure")

        monkeypatch.setattr(
            main_module,
            "decode_access_token",
            raise_unexpected_error,
        )

        response = client.get("/complaints")

    assert response.status_code == 500




def test_admin_can_list_and_update_complaints(isolated_database):
    database.create_admin(
        "Test Admin",
        "admin@example.com",
        hash_password("AdminPassword123"),
    )

    with TestClient(app) as admin_client, TestClient(app) as student_client:
        login_user(admin_client, "admin@example.com", "AdminPassword123")

        student = student_client.post(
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

        login_user(
            student_client,
            "admin-test-student@example.com",
            "Password123",
        )

        created = student_client.post(
            "/complaints",
            headers=csrf_headers(student_client),
            json={
                "category": "Electrical",
                "description": "The hallway light is flickering.",
            },
        )
        assert created.status_code == 201

        complaints = admin_client.get("/complaints")
        assert complaints.status_code == 200
        assert len(complaints.json()) == 1

        complaint_id = complaints.json()[0]["id"]

        for next_status in ("In Progress", "Resolved"):
            updated = admin_client.patch(
                f"/complaints/{complaint_id}",
                headers=csrf_headers(admin_client),
                json={
                    "status": next_status,
                    "department": "Maintenance",
                },
            )
            assert updated.status_code == 200
            assert updated.json()["status"] == next_status

        for previous_status in ("Pending", "In Progress"):
            reversed_update = admin_client.patch(
                f"/complaints/{complaint_id}",
                headers=csrf_headers(admin_client),
                json={"status": previous_status},
            )
            assert reversed_update.status_code == 409
            assert (
                reversed_update.json()["detail"]
                == "Complaint status cannot move backwards"
            )

        direct_resolution = student_client.post(
            "/complaints",
            headers=csrf_headers(student_client),
            json={
                "category": "Electrical",
                "description": "The hallway lights are now working.",
            },
        )
        assert direct_resolution.status_code == 201

        direct_resolution_id = direct_resolution.json()["id"]

        resolved = admin_client.patch(
            f"/complaints/{direct_resolution_id}",
            headers=csrf_headers(admin_client),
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

    with TestClient(app) as admin_client, TestClient(app) as student_client:
        login_user(
            admin_client,
            "admin-partial@example.com",
            "AdminPassword123",
        )

        student = student_client.post(
            "/auth/register",
            json={
                "name": "Partial Update Student",
                "student_id": "PARTIAL-001",
                "department": "Computer Science",
                "email": "partial@example.com",
                "password": "Password123",
            },
        )
        assert student.status_code == 201

        login_user(
            student_client,
            "partial@example.com",
            "Password123",
        )

        created = student_client.post(
            "/complaints",
            headers=csrf_headers(student_client),
            json={
                "category": "Electrical",
                "description": "The light outside is broken.",
            },
        )
        assert created.status_code == 201
        complaint_id = created.json()["id"]

        department_update = admin_client.patch(
            f"/complaints/{complaint_id}",
            headers=csrf_headers(admin_client),
            json={"department": "Maintenance"},
        )
        assert department_update.status_code == 200
        assert department_update.json()["status"] == "Pending"
        assert department_update.json()["department"] == "Maintenance"

        status_update = admin_client.patch(
            f"/complaints/{complaint_id}",
            headers=csrf_headers(admin_client),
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
    with TestClient(app) as student_one, TestClient(app) as student_two:
        for client, suffix in (
            (student_one, "one"),
            (student_two, "two"),
        ):
            response = client.post(
                "/auth/register",
                json={
                    "name": f"Student {suffix}",
                    "student_id": suffix,
                    "department": "Computer Science",
                    "email": f"{suffix}@example.com",
                    "password": "Password123",
                },
            )
            assert response.status_code == 201

            login_user(
                client,
                f"{suffix}@example.com",
                "Password123",
            )

        created = student_one.post(
            "/complaints",
            headers=csrf_headers(student_one),
            json={
                "category": "Electrical",
                "description": "The classroom lights are broken.",
            },
        )
        assert created.status_code == 201
        complaint_id = created.json()["id"]

        my_complaints = student_one.get("/complaints/me")
        assert my_complaints.status_code == 200
        assert [c["id"] for c in my_complaints.json()] == [complaint_id]

        other_complaints = student_two.get("/complaints/me")
        assert other_complaints.status_code == 200
        assert other_complaints.json() == []

        assert student_two.put(
            f"/complaints/{complaint_id}",
            headers=csrf_headers(student_two),
            json={
                "category": "Electrical",
                "description": "Someone else is trying to change this complaint.",
            },
        ).status_code == 403

        assert student_two.get(
            f"/complaints/{complaint_id}"
        ).status_code == 403

        edited = student_one.put(
            f"/complaints/{complaint_id}",
            headers=csrf_headers(student_one),
            json={
                "category": "Electrical",
                "description": "The classroom lights are fixed now.",
            },
        )
        assert edited.status_code == 200
        assert edited.json()["description"] == "The classroom lights are fixed now."

        assert student_two.delete(
            f"/complaints/{complaint_id}",
            headers=csrf_headers(student_two),
        ).status_code == 403

        assert student_one.delete(
            f"/complaints/{complaint_id}",
            headers=csrf_headers(student_one),
        ).status_code == 200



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
        invalid_registration = client.post(
            "/auth/register",
            json={
                "name": "A",
                "student_id": "TEST-422",
                "email": "bad-email",
                "password": "short",
            },
        )
        assert invalid_registration.status_code == 422
        assert isinstance(invalid_registration.json()["detail"], str)

        registration = client.post(
            "/auth/register",
            json={
                "name": "Validation Student",
                "student_id": "TEST-VALID",
                "department": "Telecommunication",
                "email": "valid@example.com",
                "password": "Password123",
            },
        )
        assert registration.status_code == 201

        login_user(client, "valid@example.com", "Password123")

        invalid_complaint = client.post(
            "/complaints",
            headers=csrf_headers(client),
            json={
                "category": "Not_A_Real_Category",
                "description": "Too short",
            },
        )
        assert invalid_complaint.status_code == 422
        assert isinstance(invalid_complaint.json()["detail"], str)




def test_student_cannot_use_admin_endpoints_or_change_admin_fields(isolated_database):
    with TestClient(app) as client:
        registration = client.post(
            "/auth/register",
            json={
                "name": "RBAC Student",
                "student_id": "RBAC-001",
                "department": "Electric Engineering",
                "email": "rbac@example.com",
                "password": "Password123",
            },
        )
        assert registration.status_code == 201

        login_user(client, "rbac@example.com", "Password123")

        assert client.get("/admin/complaints").status_code == 403
        assert client.get("/admin/stats").status_code == 403

        created = client.post(
            "/complaints",
            headers=csrf_headers(client),
            json={
                "category": "Electrical",
                "description": "The hallway lights are broken.",
            },
        )
        assert created.status_code == 201
        complaint_id = created.json()["id"]

        forbidden_update = client.patch(
            f"/complaints/{complaint_id}",
            headers=csrf_headers(client),
            json={"status": "Resolved"},
        )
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
    with TestClient(app) as student_one, TestClient(app) as student_two:
        for client, number in (
            (student_one, "1"),
            (student_two, "2"),
        ):
            registration = client.post(
                "/auth/register",
                json={
                    "name": f"Student {number}",
                    "student_id": f"IDOR-00{number}",
                    "department": "Computer Science",
                    "email": f"student{number}@example.com",
                    "password": "Password123",
                },
            )
            assert registration.status_code == 201

            login_user(
                client,
                f"student{number}@example.com",
                "Password123",
            )

        complaint = student_one.post(
            "/complaints",
            headers=csrf_headers(student_one),
            json={
                "category": "IT_Network",
                "description": "My internet is not working.",
            },
        )
        assert complaint.status_code == 201

        complaint_id = complaint.json()["id"]

        response = student_two.get(
            f"/complaints/{complaint_id}"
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


def test_login_sets_secure_cookie_attributes(isolated_database):
    with TestClient(app) as client:
        registration = client.post(
            "/auth/register",
            json={
                "name": "Cookie Test",
                "student_id": "COOKIE-001",
                "department": "Computer Science",
                "email": "cookie@example.com",
                "password": "Password123",
            },
        )
        assert registration.status_code == 201

        login = login_user(
            client,
            "cookie@example.com",
            "Password123",
        )

        cookies = login.headers.get_list("set-cookie")

        access_cookie = next(
            (c for c in cookies if c.startswith("ccirs_access_token=")),
            None,
        )
        csrf_cookie = next(
            (c for c in cookies if c.startswith("ccirs_csrf_token=")),
            None,
        )

        assert access_cookie is not None
        assert csrf_cookie is not None

        assert "httponly" in access_cookie.lower()
        assert "httponly" not in csrf_cookie.lower()


def test_unsafe_requests_require_valid_csrf_token(isolated_database):
    with TestClient(app) as client:
        registration = client.post(
            "/auth/register",
            json={
                "name": "CSRF Test",
                "student_id": "CSRF-001",
                "department": "Computer Science",
                "email": "csrf@example.com",
                "password": "Password123",
            },
        )
        assert registration.status_code == 201

        login_user(client, "csrf@example.com", "Password123")

        payload = {
            "category": "IT_Network",
            "description": "The campus network is unavailable.",
        }

        missing_token = client.post(
            "/complaints",
            json=payload,
        )
        assert missing_token.status_code == 403

        invalid_token = client.post(
            "/complaints",
            headers={"X-CSRF-Token": "invalid-token"},
            json=payload,
        )
        assert invalid_token.status_code == 403

        valid_token = client.post(
            "/complaints",
            headers=csrf_headers(client),
            json=payload,
        )
        assert valid_token.status_code == 201


def test_logout_revokes_access_token(isolated_database):
    with TestClient(app) as client:
        registration = client.post(
            "/auth/register",
            json={
                "name": "Logout Test",
                "student_id": "LOGOUT-001",
                "department": "Computer Science",
                "email": "logout@example.com",
                "password": "Password123",
            },
        )
        assert registration.status_code == 201

        login_user(client, "logout@example.com", "Password123")

        old_access_token = client.cookies.get("ccirs_access_token")
        assert old_access_token

        logout = client.post(
            "/auth/logout",
            headers=csrf_headers(client),
        )
        assert logout.status_code == 200
        assert logout.json()["message"] == "Logged out successfully"

        # The session should no longer authenticate requests.
        client.cookies.set(
            "ccirs_access_token",
            old_access_token,
            domain="testserver.local",
            path="/",
        )

        response = client.get("/complaints")
        assert response.status_code == 401

