from enum import Enum
from typing import Literal

from pydantic import (
    AliasChoices,
    BaseModel,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from app.core.constants import CATEGORIES, DEPARTMENTS, STUDENT_DEPARTMENTS


def _string_enum(name: str, values: tuple[str, ...]) -> type[Enum]:
    return Enum(name, {f"VALUE_{index}": value for index, value in enumerate(values)}, type=str)


Category = _string_enum("Category", CATEGORIES)
DepartmentName = _string_enum("DepartmentName", DEPARTMENTS)
StudentDepartmentName = _string_enum("StudentDepartmentName", STUDENT_DEPARTMENTS)
AdminDepartment = DepartmentName | Literal["All"]

ComplaintStatus = Literal["Pending", "In Progress", "Resolved"]


class ComplaintCreate(BaseModel):
    description: str = Field(min_length=10, max_length=500)
    category: Category

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 10:
            raise ValueError("Complaint description must contain at least 10 characters")
        return value


class CategoryPredictionRequest(BaseModel):
    description: str = Field(min_length=10, max_length=500)

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 10:
            raise ValueError("Complaint description must contain at least 10 characters")
        return value


class CategoryPredictionResponse(BaseModel):
    suggested_category: Category
    confidence: float = Field(ge=0, le=1)
    advisory_only: Literal[True] = True


class UserRegister(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    student_id: str = Field(min_length=1, max_length=50)
    department: StudentDepartmentName | None = None
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("name", "student_id")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Value must not be blank")
        return value

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        return value.strip().lower() if isinstance(value, str) else value


class UserLogin(BaseModel):
    email: EmailStr
    password: str
    expected_role: Literal["student", "admin"] | None = None

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        return value.strip().lower() if isinstance(value, str) else value


class ComplaintStatusUpdate(BaseModel):
    status: ComplaintStatus | None = None
    department: DepartmentName | None = None

    @model_validator(mode="after")
    def require_an_update(self):
        if not self.model_fields_set.intersection({"status", "department"}):
            raise ValueError("Provide a status or department to update")
        return self


class StudentComplaintUpdate(BaseModel):
    category: Category | None = None
    description: str | None = Field(default=None, min_length=10, max_length=500)

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if len(value) < 10:
            raise ValueError("Complaint description must contain at least 10 characters")
        return value

    @model_validator(mode="after")
    def require_an_update(self):
        if not self.model_fields_set.intersection({"category", "description"}):
            raise ValueError("Provide a category or description to update")
        return self


class AdminRegister(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    department: AdminDepartment
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    organization_code: str = Field(
        min_length=1,
        max_length=128,
        validation_alias=AliasChoices("admin_code", "organization_code"),
    )

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Name must not be blank")
        return value

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        return value.strip().lower() if isinstance(value, str) else value


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=1000)

    @field_validator("content")
    @classmethod
    def strip_content(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Chat history messages must not be blank")
        return value


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    history: list[ChatMessage] = Field(default_factory=list, max_length=10)

    @field_validator("message")
    @classmethod
    def strip_message(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Message must not be blank")
        return value


class ChatResponse(BaseModel):
    reply: str
    advisory_only: Literal[True] = True


class ComplaintUpdate(BaseModel):
    status: ComplaintStatus | None = None
    department: DepartmentName | None = None
    category: Category | None = None
    description: str | None = Field(default=None, min_length=10, max_length=500)

    @field_validator("description")
    @classmethod
    def validate_update_description(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if len(value) < 10:
            raise ValueError("Complaint description must contain at least 10 characters")
        return value

    @model_validator(mode="after")
    def require_an_update(self):
        if not self.model_fields_set.intersection(
            {"status", "department", "category", "description"}
        ):
            raise ValueError("Provide at least one complaint field to update")
        return self
