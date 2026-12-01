from pydantic import ValidationError
from app.core.schemas import ComplaintCreate, UserRegister


def test_complaint_description_rejects_blank_padding():
    try:
        ComplaintCreate(description="          ", category="IT_Network")
    except ValidationError:
        pass
    else:
        raise AssertionError("Blank-padded descriptions must be rejected")


def test_registration_text_is_trimmed_and_email_is_normalized():
    registration = UserRegister(
        name="  Test Student  ",
        student_id="  TEST-2  ",
        email="  STUDENT@example.com  ",
        password="Password123",
    )
    assert registration.name == "Test Student"
    assert registration.student_id == "TEST-2"
    assert str(registration.email) == "student@example.com"

test_cases = [
     {
        "description": "Wi-Fi is not working in the lab",
        "category": "IT_Network"
    },
    {
        "description": "Wi-Fi",
        "category": "IT_Network"
    },
    {
        "description": "The classroom projector is broken",
        "category": "Projector"
    }
]

for case in test_cases:
    try:
        complaint = ComplaintCreate(
            description = case["description"],
            category = case["category"]    
        )

        print("complaint accepted")
        print(complaint)
        
    except ValidationError as error:
        print("complaint rejected")
        print(error)