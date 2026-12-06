import sqlite3

import pytest
from fastapi.testclient import TestClient

import app.core.database as database
from app import main as main_module
from app.main import app, health_check
from app.core.security import hash_password
from app.core.auth import create_access_token
from app.core.constants import CATEGORIES, DEPARTMENTS


def test_health_check():
    assert health_check() == {"status": "healthy"}


def test_existing_users_migrate_as_active(isolated_database):
    connection = database.get_connection()
    connection.execute("DROP TABLE User")
    connection.execute(
        """
        CREATE TABLE User (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            student_id TEXT UNIQUE,
            email TEXT UNIQUE NOT NULL,
            hashed_password TEXT NOT NULL,
            role TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        INSERT INTO User (name, student_id, email, hashed_password, role)
        VALUES (?, ?, ?, ?, ?)
        """,
        ("Existing Student", "EXIST-001", "existing-student@example.com", "hash", "student"),
    )
    connection.commit()
    connection.close()

    database.create_tables()

    existing_user = database.get_user_by_email("existing-student@example.com")
    assert existing_user[9] == 1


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
        assert login.json()["name"] == "Test Student"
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
                "category": "Internet & Wi-Fi",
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
        assert complaints.json()[0]["category"] == "Internet & Wi-Fi"
        complaint_id = complaints.json()[0]["id"]
        complaint = client.get(
            f"/complaints/{complaint_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert complaint.status_code == 200
        assert complaint.json()["student_id"] == complaints.json()[0]["student_id"]
        assert complaint.json()["student_id"] == "TEST-001"


def test_student_signout_preserves_complaints_and_reregistration_restores_account(
    isolated_database,
):
    with TestClient(app) as client:
        registration = client.post("/auth/register", json={
            "name": "Returning Student",
            "student_id": "RETURN-001",
            "department": "Computer Science",
            "email": "returning@example.com",
            "password": "Password123",
        })
        assert registration.status_code == 201
        login = client.post("/auth/login", json={
            "email": "returning@example.com",
            "password": "Password123",
        })
        student_token = login.json()["access_token"]
        student_headers = {"Authorization": f"Bearer {student_token}"}
        created = client.post("/complaints", headers=student_headers, json={
            "category": "Internet & Wi-Fi",
            "description": "Wi-Fi is unavailable in the library.",
        })
        assert created.status_code == 201
        complaint_id = created.json()["id"]

        signed_out = client.post("/auth/signout", headers=student_headers)
        assert signed_out.status_code == 200
        assert client.get("/complaints/me", headers=student_headers).status_code == 401
        assert client.post("/auth/login", json={
            "email": "returning@example.com",
            "password": "Password123",
        }).status_code == 401

        database.create_admin(
            "Overall Admin",
            "overall@example.com",
            hash_password("AdminPassword123"),
            admin_type="overall",
        )
        admin_login = client.post("/auth/login", json={
            "email": "overall@example.com",
            "password": "AdminPassword123",
        })
        admin_headers = {
            "Authorization": f"Bearer {admin_login.json()['access_token']}"
        }
        admin_complaints = client.get("/complaints", headers=admin_headers)
        assert admin_complaints.status_code == 200
        assert [item["id"] for item in admin_complaints.json()] == [complaint_id]

        mismatched_restore = client.post("/auth/register", json={
            "name": "Returning Student",
            "student_id": "DIFFERENT-001",
            "department": "Computer Science",
            "email": "returning@example.com",
            "password": "NewPassword123",
        })
        assert mismatched_restore.status_code == 409

        restored = client.post("/auth/register", json={
            "name": "Returning Student",
            "student_id": "RETURN-001",
            "department": "Computer Science",
            "email": "returning@example.com",
            "password": "NewPassword123",
        })
        assert restored.status_code == 201
        restored_login = client.post("/auth/login", json={
            "email": "returning@example.com",
            "password": "NewPassword123",
        })
        assert restored_login.status_code == 200
        restored_headers = {
            "Authorization": f"Bearer {restored_login.json()['access_token']}"
        }
        restored_complaints = client.get(
            "/complaints/me", headers=restored_headers
        )
        assert restored_complaints.status_code == 200
        assert [item["id"] for item in restored_complaints.json()] == [complaint_id]


def test_department_admin_signout_and_reregistration_restore_role_and_scope(
    isolated_database,
):
    database.create_organization_code("admin-first-code")
    with TestClient(app) as client:
        registration = client.post("/auth/admin/register", json={
            "name": "Transport Admin",
            "email": "transport-admin@example.com",
            "password": "AdminPassword123",
            "organization_code": "admin-first-code",
            "department": "Transport",
        })
        assert registration.status_code == 201
        original_user_id = database.get_user_by_email(
            "transport-admin@example.com"
        )[0]
        login = client.post("/auth/login", json={
            "email": "transport-admin@example.com",
            "password": "AdminPassword123",
        })
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        assert client.post("/auth/signout", headers=headers).status_code == 200
        assert client.get("/admin/stats", headers=headers).status_code == 401
        assert client.post("/auth/login", json={
            "email": "transport-admin@example.com",
            "password": "AdminPassword123",
        }).status_code == 401

        database.create_organization_code("admin-restore-code")
        wrong_scope = client.post("/auth/admin/register", json={
            "name": "Transport Admin",
            "email": "transport-admin@example.com",
            "password": "AdminPassword123",
            "organization_code": "admin-restore-code",
            "department": "Maintenance",
        })
        assert wrong_scope.status_code == 409

        restored = client.post("/auth/admin/register", json={
            "name": "Transport Admin",
            "email": "transport-admin@example.com",
            "password": "NewAdminPassword123",
            "organization_code": "admin-restore-code",
            "department": "Transport",
        })
        assert restored.status_code == 201
        restored_login = client.post("/auth/login", json={
            "email": "transport-admin@example.com",
            "password": "NewAdminPassword123",
        })
        assert restored_login.status_code == 200
        assert database.get_user_by_email("transport-admin@example.com")[0] == original_user_id
        assert restored_login.json()["admin_type"] == "department"
        assert restored_login.json()["department"] == "Transport"


def test_signed_out_overall_admin_can_reactivate_but_cannot_be_replaced(
    isolated_database,
):
    database.create_organization_code("overall-first-code")
    with TestClient(app) as client:
        registration = client.post("/auth/admin/register", json={
            "name": "Overall Admin",
            "email": "overall@example.com",
            "password": "AdminPassword123",
            "organization_code": "overall-first-code",
            "department": "All",
        })
        assert registration.status_code == 201
        login = client.post("/auth/login", json={
            "email": "overall@example.com",
            "password": "AdminPassword123",
        })
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        assert client.post("/auth/signout", headers=headers).status_code == 200
        assert client.get("/meta").json()["overall_admin_exists"] is False

        database.create_organization_code("replacement-overall-code")
        duplicate = client.post("/auth/admin/register", json={
            "name": "Replacement Overall",
            "email": "replacement@example.com",
            "password": "AdminPassword123",
            "organization_code": "replacement-overall-code",
            "department": "All",
        })
        assert duplicate.status_code == 409

        database.create_organization_code("overall-restore-code")
        restored = client.post("/auth/admin/register", json={
            "name": "Overall Admin",
            "email": "overall@example.com",
            "password": "NewAdminPassword123",
            "organization_code": "overall-restore-code",
            "department": "All",
        })
        assert restored.status_code == 201
        assert client.get("/meta").json()["overall_admin_exists"] is True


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
        admin_type="overall",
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
        assert login.json()["name"] == "Test Admin"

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
        admin_type="overall",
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


def test_admin_roles_are_unique_scoped_and_can_route_complaints(isolated_database):
    database.create_organization_code("overall-code")
    database.create_organization_code("transport-code")
    database.create_organization_code("maintenance-code")

    with TestClient(app) as client:
        metadata = client.get("/meta")
        assert metadata.status_code == 200
        assert metadata.json()["overall_admin_exists"] is False
        assert metadata.json()["categories"] == [
            "Electrical",
            "Plumbing & Water",
            "Furniture & Fixtures",
            "Building & Infrastructure",
            "Internet & Wi-Fi",
            "Computer & Lab Equipment",
            "Classroom & Projector",
            "Hostel & Mess",
            "Cleanliness & Washrooms",
            "Transport & Parking",
            "Safety & Security",
            "Academic & Timetable",
            "Other",
        ]
        assert metadata.json()["departments"] == [
            "Maintenance",
            "IT Services",
            "Transport",
            "Hostel (Warden)",
            "Security",
            "Housekeeping",
            "Academics (HOD)",
            "Administration",
        ]
        assert metadata.json()["category_department_mapping"]["Other"] == "Administration"

        def register_admin(name, email, code, department):
            registration = client.post("/auth/admin/register", json={
                "name": name,
                "email": email,
                "password": "AdminPassword123",
                "admin_code": code,
                "department": department,
            })
            assert registration.status_code == 201
            login = client.post("/auth/login", json={
                "email": email,
                "password": "AdminPassword123",
            })
            assert login.status_code == 200
            return {"Authorization": f"Bearer {login.json()['access_token']}"}

        overall_headers = register_admin(
            "Overall Admin", "overall@example.com", "overall-code", "All"
        )
        transport_headers = register_admin(
            "Transport Admin", "transport@example.com", "transport-code", "Transport"
        )
        maintenance_headers = register_admin(
            "Maintenance Admin",
            "maintenance@example.com",
            "maintenance-code",
            "Maintenance",
        )

        metadata = client.get("/meta").json()
        assert metadata["overall_admin_exists"] is True
        duplicate_overall = client.post("/auth/admin/register", json={
            "name": "Second Overall Admin",
            "email": "second-overall@example.com",
            "password": "AdminPassword123",
            "admin_code": "maintenance-code",
            "department": "All",
        })
        assert duplicate_overall.status_code == 409
        assert "overall administrator" in duplicate_overall.json()["detail"].lower()

        with pytest.raises(sqlite3.IntegrityError):
            connection = database.get_connection()
            try:
                connection.execute(
                    """
                    INSERT INTO User
                        (name, email, hashed_password, role, admin_type)
                    VALUES (?, ?, ?, 'admin', 'overall')
                    """,
                    ("Another Overall", "db-duplicate@example.com", "unused"),
                )
                connection.commit()
            finally:
                connection.close()

        assert client.post("/auth/register", json={
            "name": "Routing Student",
            "student_id": "ROUTE-001",
            "department": "Computer Science",
            "email": "routing-student@example.com",
            "password": "Password123",
        }).status_code == 201
        student_login = client.post("/auth/login", json={
            "email": "routing-student@example.com",
            "password": "Password123",
        })
        student_headers = {
            "Authorization": f"Bearer {student_login.json()['access_token']}"
        }
        created = client.post("/complaints", headers=student_headers, json={
            "category": "Transport & Parking",
            "description": "The campus shuttle is consistently delayed.",
        })
        assert created.status_code == 201
        complaint_id = created.json()["id"]
        other_created = client.post("/complaints", headers=student_headers, json={
            "category": "Electrical",
            "description": "The lights in the north hallway are broken.",
        })
        assert other_created.status_code == 201
        other_complaint_id = other_created.json()["id"]

        overall_complaints = client.get("/complaints", headers=overall_headers)
        assert overall_complaints.status_code == 200
        assert len(overall_complaints.json()) == 2
        assert all(item["department"] is None for item in overall_complaints.json())
        assert all(item["status"] == "Pending" for item in overall_complaints.json())
        assert client.get("/complaints", headers=transport_headers).json() == []
        assert client.get("/complaints", headers=maintenance_headers).json() == []
        assert client.get("/admin/stats", headers=overall_headers).json()[
            "total_complaints"
        ] == 2
        assert client.get("/admin/stats", headers=transport_headers).json()[
            "total_complaints"
        ] == 0

        assigned = client.patch(
            f"/complaints/{complaint_id}",
            headers=overall_headers,
            json={"department": "Transport"},
        )
        assert assigned.status_code == 200
        other_assigned = client.patch(
            f"/complaints/{other_complaint_id}",
            headers=overall_headers,
            json={"department": "Maintenance"},
        )
        assert other_assigned.status_code == 200
        transport_complaints = client.get(
            "/complaints", headers=transport_headers
        ).json()
        maintenance_complaints = client.get(
            "/complaints", headers=maintenance_headers
        ).json()
        assert [item["id"] for item in transport_complaints] == [complaint_id]
        assert transport_complaints[0]["department"] == "Transport"
        assert [item["id"] for item in maintenance_complaints] == [
            other_complaint_id
        ]

        transport_stats = client.get(
            "/admin/stats", headers=transport_headers
        ).json()
        assert transport_stats["total_complaints"] == 1
        assert transport_stats["by_status"] == [{"status": "Pending", "count": 1}]
        assert client.get(
            "/admin/stats", headers=maintenance_headers
        ).json()["total_complaints"] == 1
        assert client.get(
            "/complaints", headers=transport_headers, params={"department": "Maintenance"}
        ).status_code == 403
        assert client.get(
            "/admin/complaints",
            headers=transport_headers,
            params={"department": "Maintenance"},
        ).status_code == 403
        assert client.get(
            f"/complaints/{complaint_id}", headers=maintenance_headers
        ).status_code == 403
        assert client.patch(
            f"/complaints/{complaint_id}",
            headers=transport_headers,
            json={"department": "Maintenance"},
        ).status_code == 403
        assert client.patch(
            f"/complaints/{complaint_id}",
            headers=maintenance_headers,
            json={"status": "In Progress"},
        ).status_code == 403
        assert client.patch(
            f"/complaints/{other_complaint_id}",
            headers=transport_headers,
            json={"status": "In Progress"},
        ).status_code == 403

        moved = client.patch(
            f"/complaints/{complaint_id}",
            headers=transport_headers,
            json={"status": "In Progress"},
        )
        assert moved.status_code == 200
        updated_overall_complaint = next(
            item
            for item in client.get(
                "/complaints", headers=overall_headers
            ).json()
            if item["id"] == complaint_id
        )
        assert updated_overall_complaint["status"] == "In Progress"
        transport_stats = client.get(
            "/admin/stats", headers=transport_headers
        ).json()
        assert transport_stats["by_status"] == [
            {"status": "In Progress", "count": 1}
        ]

        reassigned = client.patch(
            f"/complaints/{complaint_id}",
            headers=overall_headers,
            json={"department": "Maintenance"},
        )
        assert reassigned.status_code == 200
        assert client.get("/complaints", headers=transport_headers).json() == []
        assert {
            item["id"]
            for item in client.get(
                "/complaints", headers=maintenance_headers
            ).json()
        } == {complaint_id, other_complaint_id}

        reassigned_back = client.patch(
            f"/complaints/{complaint_id}",
            headers=overall_headers,
            json={"department": "Transport"},
        )
        assert reassigned_back.status_code == 200
        assert [
            item["id"]
            for item in client.get(
                "/complaints", headers=transport_headers
            ).json()
        ] == [complaint_id]

        resolved = client.patch(
            f"/complaints/{complaint_id}",
            headers=transport_headers,
            json={"status": "Resolved"},
        )
        assert resolved.status_code == 200
        locked_reassignment = client.patch(
            f"/complaints/{complaint_id}",
            headers=overall_headers,
            json={"department": "Maintenance"},
        )
        assert locked_reassignment.status_code == 409
        assert locked_reassignment.json()["detail"] == (
            "Resolved complaints cannot be reassigned"
        )


def test_legacy_departments_and_categories_migrate_without_losing_complaints(
    isolated_database,
):
    database.create_user(
        "Legacy Student",
        "LEGACY-001",
        "legacy-student@example.com",
        hash_password("Password123"),
        "Computer Science",
    )
    connection = database.get_connection()
    connection.execute(
        "INSERT INTO Department (name) VALUES (?)", ("Student Affairs",)
    )
    legacy_department_id = connection.execute(
        "SELECT id FROM Department WHERE name = ?", ("Student Affairs",)
    ).fetchone()[0]
    connection.execute("INSERT INTO Category (name) VALUES (?)", ("IT_Network",))
    legacy_student_id = database.get_user_by_email("legacy-student@example.com")[0]
    cursor = connection.execute(
        """
        INSERT INTO Complaint
            (student_id, category, description, department, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, 'Pending', '2026-01-01', '2026-01-01')
        """,
        (
            legacy_student_id,
            "IT_Network",
            "The campus network is unavailable.",
            legacy_department_id,
        ),
    )
    complaint_id = cursor.lastrowid
    connection.commit()
    connection.close()
    database.create_admin(
        "Legacy Admin",
        "legacy-admin@example.com",
        hash_password("AdminPassword123"),
        department="Student Affairs",
    )

    database.create_tables()
    database.create_tables()

    migrated_complaint = database.get_complaint_by_id(complaint_id)
    assert migrated_complaint[2] == "Internet & Wi-Fi"
    assert migrated_complaint[4] == "Administration"
    migrated_admin = database.get_user_by_email("legacy-admin@example.com")
    assert migrated_admin[6] == "Administration"
    assert migrated_admin[8] == "department"
    connection = database.get_connection()
    assert connection.execute(
        "SELECT name FROM Department ORDER BY name"
    ).fetchall() == sorted((name,) for name in DEPARTMENTS)
    assert connection.execute(
        "SELECT name FROM Category ORDER BY name"
    ).fetchall() == sorted((name,) for name in CATEGORIES)
    connection.close()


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


def test_local_frontend_dev_server_is_allowed_by_cors(isolated_database):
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
                "category": "Internet & Wi-Fi",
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
