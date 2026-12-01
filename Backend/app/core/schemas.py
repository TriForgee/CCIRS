from typing import Literal
from pydantic import BaseModel, Field, EmailStr, model_validator

Category = Literal[
    "IT_Network",
    "Electrical",
    "Plumbing_Water",
    "Classroom_Equipment",
    "Facilities_Infrastructure",
    "Cleanliness_Sanitation",
    "Safety_Security",
    "Transport",
]

ComplaintStatus = Literal["Pending", "In Progress", "Resolved"]
DepartmentName = Literal[
    "Maintenance",
    "Administration",
    "Transport",
    "IT Services",
    "Student Affairs",
]

class ComplaintCreate(BaseModel):
    description: str = Field(min_length=10, max_length=500)
    category: Category

class UserRegister(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    student_id: str = Field(min_length=1, max_length=50)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

class UserLogin(BaseModel):
    email: EmailStr
    password: str


class ComplaintStatusUpdate(BaseModel):
    status: ComplaintStatus | None = None
    department: DepartmentName | None = None

    @model_validator(mode="after")
    def require_an_update(self):
        if self.status is None and self.department is None:
            raise ValueError("Provide a status or department to update")
        return self
