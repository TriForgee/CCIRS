
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.schemas import (
    ComplaintCreate,
    ComplaintStatusUpdate,
    UserRegister,
    UserLogin,
    AdminRegister,
)
from app.database import (
    create_tables,
    create_user,
    get_user_by_email,
    add_complaint,
    get_complaint_by_id,
    list_complaints,
    update_complaint,
    update_complaint_details,
    delete_pending_complaint,
    create_admin,
)
from app.core.auth import create_access_token, decode_access_token
from app.core.config import CORS_ORIGINS
from app.core.security import hash_password, verify_password

@asynccontextmanager
async def lifespan(application: FastAPI):
    create_tables()
    yield


app = FastAPI(
    title="CCIRS API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

security = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    token = credentials.credentials

    try:
        payload = decode_access_token(token)

        user_id = int(payload["sub"])
        role = payload["role"]

        return {
            "id": user_id,
            "role": role
        }

    except Exception:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )


@app.get("/health")
def health_check():
    return {"status": "healthy"}


@app.post("/complaints")
def create_complaint(
    complaint: ComplaintCreate,
    current_user: dict = Depends(get_current_user)
):
    try:
        complaint_id = add_complaint(
            current_user["id"],
            complaint.category,
            complaint.description
        )

    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=400,
            detail="Invalid complaint data"
        )

    return {
        "message": "Complaint created successfully",
        "complaint_id": complaint_id,
        "category": complaint.category,
        "description": complaint.description,
        "status": "Pending"
    }


@app.get("/complaints")
def get_complaints(current_user: dict = Depends(get_current_user)):
    student_id = None if current_user["role"] == "admin" else current_user["id"]
    rows = list_complaints(student_id)
    return [
        {
            "id": row[0],
            "student_id": row[2],
            "category": row[3],
            "description": row[4],
            "created_at": row[5],
            "department": row[6],
            "status": row[7],
            "updated_at": row[8],
        }
        for row in rows
    ]


@app.patch("/complaints/{complaint_id}")
def edit_complaint(
    complaint_id: int,
    update: ComplaintStatusUpdate,
    current_user: dict = Depends(get_current_user),
):
    if current_user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only administrators can update complaints",
        )

    if get_complaint_by_id(complaint_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Complaint not found",
        )

    updated = update_complaint(
        complaint_id,
        status=update.status,
        department=update.department,
    )
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Complaint could not be updated",
        )

    return {
        "id": complaint_id,
        "status": update.status,
        "department": update.department,
        "message": "Complaint updated successfully",
    }


@app.put("/complaints/{complaint_id}")
def edit_student_complaint(
    complaint_id: int,
    complaint: ComplaintCreate,
    current_user: dict = Depends(get_current_user),
):
    if current_user["role"] != "student":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only students can edit their own complaints",
        )

    updated = update_complaint_details(
        complaint_id,
        current_user["id"],
        complaint.category,
        complaint.description,
    )
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Complaint not found or it is no longer pending",
        )

    return {
        "id": complaint_id,
        "category": complaint.category,
        "description": complaint.description,
        "message": "Complaint updated successfully",
    }


@app.delete("/complaints/{complaint_id}")
def delete_student_complaint(
    complaint_id: int,
    current_user: dict = Depends(get_current_user),
):
    if current_user["role"] != "student":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only students can delete their own complaints",
        )

    deleted = delete_pending_complaint(complaint_id, current_user["id"])
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Complaint not found or it is no longer pending",
        )

    return {"message": "Complaint deleted successfully"}


@app.post("/auth/register")
def register_user(user: UserRegister):
    hashed_password = hash_password(user.password)

    try:
        create_user(
            user.name,
            user.student_id,
            user.email,
            hashed_password
        )

    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="Email or student ID already exists"
        )

    return {"message": "Student registered successfully"}


@app.post("/auth/admin/register")
def register_admin(user: AdminRegister):
    import os

    configured_code = os.getenv("CCIRS_ADMIN_CODE")
    if not configured_code:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin registration is not configured",
        )
    if user.admin_code != configured_code:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid admin access code",
        )

    try:
        create_admin(
            user.name,
            user.email,
            hash_password(user.password),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists",
        )

    return {"message": "Admin account created successfully"}


@app.post("/auth/login")
def login_user(user: UserLogin):
    db_user = get_user_by_email(user.email)

    if db_user is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    if not verify_password(user.password, db_user[4]):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    access_token = create_access_token({
        "sub": str(db_user[0]),
        "role": db_user[5]
    })

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "role": db_user[5],
    }


@app.get("/complaints/{complaint_id}")
def get_complaint(
    complaint_id: int,
    current_user: dict = Depends(get_current_user)
):
    complaint = get_complaint_by_id(complaint_id)

    if complaint is None:
        raise HTTPException(
            status_code=404,
            detail="Complaint not found"
        )

    if (
        complaint[1] != current_user["id"]
        and current_user["role"] != "admin"
    ):
        raise HTTPException(
            status_code=403,
            detail="You are not allowed to access this complaint"
        )

    return {
        "id": complaint[0],
        "student_id": complaint[1],
        "category": complaint[2],
        "description": complaint[3],
        "department": complaint[4],
        "status": complaint[5]
    }


FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "Frontend"

if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
