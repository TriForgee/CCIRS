import os
import sqlite3
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

import jwt  # pyright: ignore[reportMissingImports]
from fastapi import FastAPI, HTTPException, Depends, Query, status  # pyright: ignore[reportMissingImports]
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials  # pyright: ignore[reportMissingImports]
from fastapi.middleware.cors import CORSMiddleware  # pyright: ignore[reportMissingImports]
from fastapi.staticfiles import StaticFiles  # pyright: ignore[reportMissingImports]
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.schemas import (
    Category,
    ComplaintCreate,
    ComplaintStatus,
    ComplaintStatusUpdate,
    DepartmentName,
    UserRegister,
    UserLogin,
    AdminRegister,
    ComplaintUpdate,
)
from app.core.constants import (
    CATEGORIES,
    CATEGORY_DEPARTMENT_MAPPING,
    DEPARTMENTS,
    STUDENT_DEPARTMENTS,
)
from app.core.database import (
    create_tables,
    create_user,
    get_user_by_email,
    add_complaint,
    get_complaint_by_id,
    get_user_by_id,
    list_complaints,
    update_complaint,
    get_complaint_stats,
    delete_student_complaint,
    update_student_complaint,
    register_admin_with_organization_code,
    overall_admin_exists,
    deactivate_user,
)
from app.core.security import hash_password, verify_password
from app.core.auth import create_access_token, decode_access_token

@asynccontextmanager
async def lifespan(application: FastAPI):
    del application
    create_tables()
    yield


app = FastAPI(
    title="CCIRS API",
    version="1.0.0",
    lifespan=lifespan,
)

cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "CCIRS_CORS_ORIGINS",
        "http://localhost:5501,http://127.0.0.1:5501,"
        "http://localhost:5500,http://127.0.0.1:5500",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

security = HTTPBearer(auto_error=False)
logger = logging.getLogger("ccirs")
logging.basicConfig(level=os.getenv("CCIRS_LOG_LEVEL", "INFO"))


@app.middleware("http")
async def request_logging(request, call_next):
    started = time.monotonic()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("%s %s failed", request.method, request.url.path)
        raise
    duration_ms = round((time.monotonic() - started) * 1000, 2)

    # Security response headers
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "img-src 'self' data: https:; "
        "font-src 'self' data: https://cdn.jsdelivr.net; "
        "connect-src 'self'; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "form-action 'self'; "
        "frame-ancestors 'none'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

    logger.info(
        "%s %s -> %s (%sms)",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    return response



@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc):
    del request
    first_error = exc.errors()[0] if exc.errors() else {}
    message = first_error.get("msg", "Invalid request")
    return JSONResponse(status_code=422, content={"detail": message})


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request, exc):
    del request
    detail = exc.detail if isinstance(exc.detail, str) else "Request failed"
    return JSONResponse(status_code=exc.status_code, content={"detail": detail})


@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    del request
    logger.exception("Unhandled exception", exc_info=exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = credentials.credentials

    try:
        payload = decode_access_token(token)

        user_id = int(payload["sub"])
        role = payload["role"]
        if role not in ("student", "admin"):
            raise ValueError("Invalid role in access token")

        db_user = get_user_by_id(user_id)
        if db_user is None or db_user[5] != role or not db_user[9]:
            raise ValueError("Token does not match an active user")

        admin_type = db_user[8] if role == "admin" else None
        department = db_user[6] if role == "admin" else None
        if role == "admin" and (
            (admin_type == "overall" and department is not None)
            or (
                admin_type == "department"
                and department not in DEPARTMENTS
            )
            or admin_type not in ("overall", "department")
        ):
            raise ValueError("Administrator account is not configured correctly")

        return {
            "id": user_id,
            "role": role,
            "name": db_user[1],
            "admin_type": admin_type,
            "department": department,
        }

    except (
        jwt.PyJWTError,
        KeyError,
        TypeError,
        ValueError,
        OverflowError,
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"}
        )


@app.get("/health")
def health_check():
    return {"status": "healthy"}


@app.get("/meta")
def get_metadata():
    return {
        "categories": list(CATEGORIES),
        "departments": list(DEPARTMENTS),
        "student_departments": list(STUDENT_DEPARTMENTS),
        "category_department_mapping": CATEGORY_DEPARTMENT_MAPPING,
        "overall_admin_exists": overall_admin_exists(),
    }


@app.get("/auth/me")
def get_current_user_profile(current_user: dict = Depends(get_current_user)):
    return {
        "id": current_user["id"],
        "name": current_user["name"],
        "role": current_user["role"],
        "admin_type": current_user["admin_type"],
        "department": current_user["department"],
    }


@app.post("/auth/signout")
def sign_out_account(current_user: dict = Depends(get_current_user)):
    if not deactivate_user(current_user["id"]):
        raise HTTPException(
            status_code=409,
            detail="This account is already signed out",
        )
    return {"message": "Account signed out successfully"}


@app.post("/complaints", status_code=status.HTTP_201_CREATED)
def create_complaint(
    complaint: ComplaintCreate,
    current_user: dict = Depends(get_current_user)
):
    if current_user["role"] != "student":
        raise HTTPException(
            status_code=403,
            detail="Only students can create complaints"
        )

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

    return {"id": complaint_id, "status": "Pending"}


@app.get("/complaints")
def get_complaints(
    category: Category | None = None,
    status_filter: ComplaintStatus | None = Query(default=None, alias="status"),
    department: DepartmentName | None = None,
    search: str | None = Query(default=None, max_length=100),
    sort: Literal["newest", "oldest"] = "newest",
    current_user: dict = Depends(get_current_user),
):
    student_id = None
    if current_user["role"] == "student":
        student_id = current_user["id"]
    elif current_user["admin_type"] == "department":
        if department is not None and department != current_user["department"]:
            raise HTTPException(
                status_code=403,
                detail="Department administrators can only view their own department",
            )
        department = current_user["department"]
    elif current_user["admin_type"] != "overall":
        raise HTTPException(status_code=403, detail="Administrator access required")

    rows = list_complaints(
        student_id,
        category=category,
        status=status_filter,
        department=department,
        search=search,
        sort=sort,
    )
    return [
        {
            "id": row[0],
            "student_id": row[2],
            "category": row[3],
            "description": row[4],
            "created_at": row[5],
            "department": row[6],
            "status": row[7],
        }
        for row in rows
    ]


@app.get("/complaints/me")
def get_my_complaints(current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "student":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This endpoint is for students",
        )

    rows = list_complaints(current_user["id"])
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


@app.get("/admin/complaints")
def admin_list_complaints(
    category: Category | None = None,
    status_filter: ComplaintStatus | None = Query(default=None, alias="status"),
    department: DepartmentName | None = None,
    search: str | None = Query(default=None, max_length=100),
    sort: Literal["newest", "oldest"] = "newest",
    current_user: dict = Depends(get_current_user),
):
    if current_user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only administrators can view all complaints",
        )
    if current_user["admin_type"] == "department":
        if department is not None and department != current_user["department"]:
            raise HTTPException(
                status_code=403,
                detail="Department administrators can only view their own department",
            )
        department = current_user["department"]
    elif current_user["admin_type"] != "overall":
        raise HTTPException(status_code=403, detail="Administrator access required")

    rows = list_complaints(
        category=category,
        status=status_filter,
        department=department,
        search=search,
        sort=sort,
    )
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


@app.get("/admin/stats")
def admin_complaint_stats(current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only administrators can view complaint statistics",
        )

    if current_user["admin_type"] == "overall":
        return get_complaint_stats()
    if current_user["admin_type"] == "department":
        return get_complaint_stats(current_user["department"])
    raise HTTPException(status_code=403, detail="Administrator access required")


@app.put("/complaints/{complaint_id}")
def edit_complaint(
    complaint_id: int,
    update: ComplaintUpdate,
    current_user: dict = Depends(get_current_user),
):
    if current_user["role"] != "student":
        raise HTTPException(status_code=403, detail="Only students can edit complaint details")
    complaint = get_complaint_by_id(complaint_id)
    if complaint is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Complaint not found",
        )
    if complaint[1] != current_user["id"]:
        raise HTTPException(status_code=403, detail="You can only edit your own complaints")
    updated = update_student_complaint(
        complaint_id, current_user["id"], update.category, update.description
    )

    if not updated:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Complaint could not be updated",
        )

    complaint = get_complaint_by_id(complaint_id)
    if complaint is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Complaint not found",
        )
    return {
        "id": complaint_id,
        "category": complaint[2],
        "description": complaint[3],
        "status": complaint[5],
        "department": complaint[4],
        "updated_at": complaint[7],
        "message": "Complaint updated successfully",
    }


@app.patch("/complaints/{complaint_id}")
@app.patch("/admin/complaints/{complaint_id}")
def update_complaint_status(
    complaint_id: int,
    update: ComplaintStatusUpdate,
    current_user: dict = Depends(get_current_user),
):
    if current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Only administrators can change complaint status")
    complaint = get_complaint_by_id(complaint_id)
    if complaint is None:
        raise HTTPException(status_code=404, detail="Complaint not found")
    department_is_set = "department" in update.model_fields_set
    if department_is_set and current_user["admin_type"] != "overall":
        raise HTTPException(
            status_code=403,
            detail="Only the overall administrator can assign departments",
        )
    if (
        current_user["admin_type"] == "department"
        and complaint[4] != current_user["department"]
    ):
        raise HTTPException(
            status_code=403,
            detail="Department administrators can only update their own complaints",
        )
    if current_user["admin_type"] not in ("overall", "department"):
        raise HTTPException(status_code=403, detail="Administrator access required")

    if (
        department_is_set
        and complaint[5] == "Resolved"
        and update.department != complaint[4]
    ):
        raise HTTPException(
            status_code=409,
            detail="Resolved complaints cannot be reassigned",
        )

    status_order = {"Pending": 0, "In Progress": 1, "Resolved": 2}
    if (
        update.status is not None
        and status_order[update.status] < status_order[complaint[5]]
    ):
        raise HTTPException(
            status_code=409,
            detail="Complaint status cannot move backwards",
        )
    updated = update_complaint(
        complaint_id,
        status=update.status,
        department=update.department,
        department_is_set=department_is_set,
    )
    if not updated:
        raise HTTPException(status_code=400, detail="Complaint could not be updated")
    refreshed = get_complaint_by_id(complaint_id)
    return {
        "id": complaint_id,
        "status": refreshed[5],
        "department": refreshed[4],
        "message": "Complaint status updated successfully",
    }


@app.delete("/complaints/{complaint_id}")
def delete_complaint(
    complaint_id: int,
    current_user: dict = Depends(get_current_user),
):
    if current_user["role"] != "student":
        raise HTTPException(status_code=403, detail="Only students can delete complaints")
    complaint = get_complaint_by_id(complaint_id)
    if complaint is None:
        raise HTTPException(status_code=404, detail="Complaint not found")
    if complaint[1] != current_user["id"]:
        raise HTTPException(status_code=403, detail="You can only delete your own complaints")
    if not delete_student_complaint(complaint_id, current_user["id"]):
        raise HTTPException(status_code=404, detail="Complaint not found")
    return {"message": "Complaint deleted successfully", "complaint_id": complaint_id}


@app.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register_user(user: UserRegister):
    hashed_password = hash_password(user.password)

    try:
        create_user(
            user.name,
            user.student_id,
            user.email,
            hashed_password,
            user.department,
        )

    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="Email or student ID already exists"
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    return {"message": "Student registered successfully"}


@app.post("/auth/admin/register", status_code=status.HTTP_201_CREATED)
def register_admin(admin: AdminRegister):
    try:
        registered = register_admin_with_organization_code(
            admin.name,
            admin.email,
            hash_password(admin.password),
            admin.organization_code,
            admin.department,
        )
    except sqlite3.IntegrityError as exc:
        if "User.admin_type" in str(exc):
            raise HTTPException(
                status_code=409,
                detail="An overall administrator already exists",
            )
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    if registered == "overall_exists":
        raise HTTPException(
            status_code=409,
            detail="An overall administrator already exists",
        )
    if registered == "account_conflict":
        raise HTTPException(
            status_code=409,
            detail="Re-register with the same account type and department",
        )
    if registered == "account_exists":
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists",
        )
    if not registered:
        raise HTTPException(status_code=403, detail="Invalid or already-used organization code")
    return {"message": "Admin registered successfully"}


@app.post("/auth/login")
def login_user(user: UserLogin):
    db_user = get_user_by_email(user.email)

    if db_user is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    if not db_user[9] or not verify_password(user.password, db_user[4]):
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
        "role": db_user[5],
        "name": db_user[1],
        "admin_type": db_user[8] if db_user[5] == "admin" else None,
        "department": db_user[6] if db_user[5] == "admin" else None,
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

    if current_user["role"] == "student" and complaint[1] != current_user["id"]:
        raise HTTPException(
            status_code=403,
            detail="You are not allowed to access this complaint",
        )
    if (
        current_user["role"] == "admin"
        and current_user["admin_type"] == "department"
        and complaint[4] != current_user["department"]
    ):
        raise HTTPException(
            status_code=403,
            detail="Department administrators can only view their own complaints",
        )
    if current_user["role"] == "admin" and current_user["admin_type"] not in (
        "overall",
        "department",
    ):
        raise HTTPException(
            status_code=403,
            detail="You are not allowed to access this complaint"
        )

    return {
        "id": complaint[0],
        "student_id": complaint[8],
        "category": complaint[2],
        "description": complaint[3],
        "department": complaint[4],
        "status": complaint[5]
    }


FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "Frontend"

if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=False), name="frontend")
