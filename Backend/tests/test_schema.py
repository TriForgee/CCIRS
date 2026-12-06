import pytest
from pydantic import ValidationError

from app.core.schemas import ComplaintCreate, ComplaintUpdate, UserRegister
from validate_complaint import validate_json_file


def test_complaint_schema_accepts_valid_json_fields():
    complaint = ComplaintCreate(
        description="Wi-Fi is not working in the science lab.",
        category="Internet & Wi-Fi",
    )

    assert complaint.category == "Internet & Wi-Fi"
    assert complaint.description == "Wi-Fi is not working in the science lab."


@pytest.mark.parametrize(
    "payload",
    [
        {"description": "          ", "category": "Internet & Wi-Fi"},
        {"description": "A valid length description", "category": "Projector"},
        {"description": "short", "category": "Electrical"},
    ],
)
def test_complaint_schema_rejects_invalid_data(payload):
    with pytest.raises(ValidationError):
        ComplaintCreate(**payload)


def test_complaint_update_rejects_categories_outside_shared_list():
    with pytest.raises(ValidationError):
        ComplaintUpdate(
            category="Projector",
            description="A valid description for testing category checks.",
        )


def test_registration_text_is_trimmed_and_email_is_normalized():
    registration = UserRegister(
        name="  Test Student  ",
        student_id="  TEST-2  ",
        department="Computer Science",
        email="  STUDENT@example.com  ",
        password="Password123",
    )

    assert registration.name == "Test Student"
    assert registration.student_id == "TEST-2"
    assert registration.department == "Computer Science"
    assert str(registration.email) == "student@example.com"


def test_registration_rejects_unknown_student_department():
    with pytest.raises(ValidationError):
        UserRegister(
            name="Test Student",
            student_id="TEST-3",
            department="Maintenance",
            email="student@example.com",
            password="Password123",
        )


def test_json_validation_script_uses_the_api_schema(tmp_path):
    payload = tmp_path / "complaint.json"
    payload.write_text(
        '{"description":"Water leak in the library hallway.","category":"Plumbing & Water"}',
        encoding="utf-8",
    )

    complaint = validate_json_file(payload)

    assert complaint.category == "Plumbing & Water"
