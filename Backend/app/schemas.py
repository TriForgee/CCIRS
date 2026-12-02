from typing import Literal
from pydantic import BaseModel, Field, EmailStr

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


class AdminRegister(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    admin_code: str = Field(min_length=4, max_length=100)
    department: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class ComplaintStatusUpdate(BaseModel):
    status: Literal["Pending", "In Progress", "Resolved"]
    department: Literal[
        "Maintenance",
        "Administration",
        "Transport",
        "IT Services",
        "Student Affairs",
    ] | None = None