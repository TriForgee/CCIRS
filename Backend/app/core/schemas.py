from typing import Literal
from pydantic import AliasChoices, BaseModel, Field, EmailStr, field_validator, model_validator

from app.core.constants import CATEGORIES, DEPARTMENTS, STUDENT_DEPARTMENTS

Category = str

ComplaintStatus = Literal["Pending", "In Progress", "Resolved"]
DepartmentName = str
class ComplaintCreate(BaseModel):
    description: str = Field(min_length=10, max_length=500)
    category: Category

    @field_validator("category")
    @classmethod
    def validate_category(cls, value: str) -> str:
        if value not in CATEGORIES:
            raise ValueError("Choose a valid complaint category")
        return value

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 10:
            raise ValueError("Complaint description must contain at least 10 characters")
        return value

class UserRegister(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    student_id: str = Field(min_length=1, max_length=50)
    department: str
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("name", "student_id")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Value must not be blank")
        return value

    @field_validator("department")
    @classmethod
    def validate_student_department(cls, value: str) -> str:
        if value not in STUDENT_DEPARTMENTS:
            raise ValueError("Choose a valid student department")
        return value

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        return value.strip().lower() if isinstance(value, str) else value

class UserLogin(BaseModel):
    email: EmailStr
    password: str

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        return value.strip().lower() if isinstance(value, str) else value


class ComplaintStatusUpdate(BaseModel):
    status: ComplaintStatus | None = None
    department: DepartmentName | None = None

    @field_validator("department")
    @classmethod
    def validate_department(cls, value: str | None) -> str | None:
        if value is not None and value not in DEPARTMENTS:
            raise ValueError("Choose a valid department")
        return value

    @model_validator(mode="after")
    def require_an_update(self):
        fields_set = self.model_fields_set
        if not fields_set or (
            self.status is None
            and self.department is None
            and "department" not in fields_set
        ):
            raise ValueError("Provide a status or department to update")
        return self


class StudentComplaintUpdate(BaseModel):
    category: Category | None = None
    description: str | None = Field(default=None, min_length=10, max_length=500)

    @field_validator("category")
    @classmethod
    def validate_category(cls, value: str | None) -> str | None:
        if value is not None and value not in CATEGORIES:
            raise ValueError("Choose a valid complaint category")
        return value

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
        if self.category is None and self.description is None:
            raise ValueError("Provide a category or description to update")
        return self


class AdminRegister(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    department: str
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

    @field_validator("department")
    @classmethod
    def validate_department(cls, value: str) -> str:
        if value != "All" and value not in DEPARTMENTS:
            raise ValueError("Choose a valid department or All")
        return value


class ComplaintUpdate(BaseModel):
    category: Category
    description: str = Field(min_length=10, max_length=500)

    @field_validator("category")
    @classmethod
    def validate_category(cls, value: str) -> str:
        if value not in CATEGORIES:
            raise ValueError("Choose a valid complaint category")
        return value

    @field_validator("description")
    @classmethod
    def validate_update_description(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 10:
            raise ValueError("Complaint description must contain at least 10 characters")
        return value
