import os
import sqlite3
import hashlib
import hmac
import secrets
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

import jwt  # pyright: ignore[reportMissingImports]
from fastapi import FastAPI, HTTPException, Depends, Query, status, Request, Response  # pyright: ignore[reportMissingImports]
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
    ComplaintStatusUpdate,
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
    revoke_token,
    is_token_revoked,
    cleanup_expired_revoked_tokens
)
from app.core.security import hash_password, verify_password
from app.core.auth import create_access_token, decode_access_token, SECRET_KEY

@asynccontextmanager
async def lifespan(application: FastAPI):
    del application
    create_tables()
    cleanup_expired_revoked_tokens()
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
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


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
        "img-src 'self' data:; "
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


def create_csrf_token(jti: str) -> str:
    nonce = secrets.token_urlsafe(32)

    message = f"{jti}:{nonce}".encode("utf-8")
    signature = hmac.new(
        SECRET_KEY.encode("utf-8"),
        message,
        hashlib.sha256
    ).hexdigest()

    return f"{nonce}.{signature}"


def verify_csrf_token(request: Request, jti: str):
    cookie_token = request.cookies.get("ccirs_csrf_token")
    header_token = request.headers.get("X-CSRF-Token")

    if not cookie_token or not header_token:
        raise HTTPException(
            status_code=403,
            detail="CSRF protection failed"
        )

    if not hmac.compare_digest(cookie_token, header_token):
        raise HTTPException(
            status_code=403,
            detail="CSRF token mismatch"
        )

    try:
        nonce, supplied_signature = cookie_token.rsplit(".", 1)
    except ValueError:
        raise HTTPException(
            status_code=403,
            detail="Invalid CSRF token"
        )

    message = f"{jti}:{nonce}".encode("utf-8")
    expected_signature = hmac.new(
        SECRET_KEY.encode("utf-8"),
        message,
        hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(supplied_signature, expected_signature):
        raise HTTPException(
            status_code=403,
            detail="Invalid CSRF signature"
        )


def get_current_user(request: Request):
    token = request.cookies.get("ccirs_access_token")

    if not token:
        raise HTTPException(
            status_code=401,
            detail="Authentication required"
        )

    try:
        payload = decode_access_token(token)

        user_id = int(payload["sub"])
        role = payload["role"]
        jti = payload["jti"]

        if role not in ("student", "admin"):
            raise ValueError("Invalid role")

        if not isinstance(jti, str) or not jti:
            raise ValueError("Missing token ID")

        if is_token_revoked(jti):
            raise ValueError("Token has been revoked")

        db_user = get_user_by_id(user_id)

        if db_user is None or db_user[5] != role:
            raise ValueError("Invalid user")

        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            verify_csrf_token(request, jti)

        return {
            "id": user_id,
            "role": role,
            "jti": jti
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
            detail="Invalid or expired token"
        )


@app.get("/health")
def health_check():
    return {"status": "healthy"}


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
    student_id = None if current_user["role"] == "admin" else current_user["id"]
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

    return get_complaint_stats()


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
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    if not registered:
        raise HTTPException(status_code=403, detail="Invalid or already-used organization code")
    return {"message": "Admin registered successfully"}

@app.post("/auth/login")
def login_user(
    user: UserLogin,
    request: Request,
    response: Response
):
    origin = request.headers.get("origin")

    if origin and origin not in cors_origins:
        raise HTTPException(
            status_code=403,
            detail="Untrusted request origin"
        )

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

    payload = decode_access_token(access_token)
    csrf_token = create_csrf_token(payload["jti"])

    secure_cookie = (
        os.getenv("CCIRS_COOKIE_SECURE", "false").lower() == "true"
    )

    max_age = int(payload["exp"] - time.time())

    response.set_cookie(
        key="ccirs_access_token",
        value=access_token,
        httponly=True,
        secure=secure_cookie,
        samesite="lax",
        max_age=max_age,
        path="/"
    )

    response.set_cookie(
        key="ccirs_csrf_token",
        value=csrf_token,
        httponly=False,
        secure=secure_cookie,
        samesite="lax",
        max_age=max_age,
        path="/"
    )

    return {
        "message": "Login successful",
        "role": db_user[5]
    }

@app.get("/auth/csrf")
def get_csrf_token(
    request: Request,
    response: Response,
    current_user: dict = Depends(get_current_user)
):
    token = request.cookies.get("ccirs_access_token")
    payload = decode_access_token(token)

    csrf_token = create_csrf_token(current_user["jti"])

    secure_cookie = (
        os.getenv("CCIRS_COOKIE_SECURE", "false").lower() == "true"
    )

    max_age = int(payload["exp"] - time.time())

    response.set_cookie(
        key="ccirs_csrf_token",
        value=csrf_token,
        httponly=False,
        secure=secure_cookie,
        samesite="lax",
        max_age=max_age,
        path="/"
    )

    return {"csrf_token": csrf_token}


@app.post("/auth/logout")
def logout_user(
    request: Request,
    response: Response,
    current_user: dict = Depends(get_current_user)
):
    token = request.cookies.get("ccirs_access_token")
    payload = decode_access_token(token)

    revoke_token(
        current_user["jti"],
        int(payload["exp"])
    )

    response.delete_cookie(
        key="ccirs_access_token",
        path="/",
        samesite="lax"
    )

    response.delete_cookie(
        key="ccirs_csrf_token",
        path="/",
        samesite="lax"
    )

    return {"message": "Logged out successfully"}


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
        "student_id": complaint[8],
        "category": complaint[2],
        "description": complaint[3],
        "department": complaint[4],
        "status": complaint[5]
    }


FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "Frontend"

if FRONTEND_DIR.is_dir():
    app.mount(
        "/",
        StaticFiles(directory=str(FRONTEND_DIR), html=False),
        name="frontend"
    )
