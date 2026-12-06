import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

import jwt  # pyright: ignore[reportMissingImports]
from fastapi import FastAPI, HTTPException, Depends, Query, Request, status  # pyright: ignore[reportMissingImports]
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials  # pyright: ignore[reportMissingImports]
from fastapi.middleware.cors import CORSMiddleware  # pyright: ignore[reportMissingImports]
from fastapi.staticfiles import StaticFiles  # pyright: ignore[reportMissingImports]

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
    CategoryPredictionRequest,
    CategoryPredictionResponse,
    ChatRequest,
    ChatResponse,
)
from app.core.database import (
    DATABASE_INTEGRITY_ERRORS,
    close_connection_pool,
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
    initialize_connection_pool,
)
from app.core.security import hash_password, verify_password
from app.core.auth import create_access_token, decode_access_token
from app.core.config import validate_runtime_configuration
from app.core.predictor import load_classifier, predict_category as run_category_prediction
from app.core.rate_limit import require_auth_rate_limit
from app.core.chatbot import (
    ChatbotNotConfigured,
    ChatbotTimeout,
    ChatbotUpstreamError,
    generate_chat_reply,
)

@asynccontextmanager
async def lifespan(application: FastAPI):
    validate_runtime_configuration()
    try:
        initialize_connection_pool()
        create_tables()
        application.state.category_classifier = load_classifier()
        yield
    finally:
        if hasattr(application.state, "category_classifier"):
            del application.state.category_classifier
        close_connection_pool()


app = FastAPI(
    title="CCIRS API",
    version="1.0.0",
    lifespan=lifespan,
)

cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "CCIRS_CORS_ORIGINS",
        "http://localhost:8000,http://127.0.0.1:8000",
    ).split(",")
    if origin.strip()
]

@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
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
        if db_user is None or db_user[5] != role:
            raise ValueError("Token does not match an active user")

        return {
            "id": user_id,
            "role": role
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


@app.post("/predict-category", response_model=CategoryPredictionResponse)
def predict_complaint_category(
    prediction: CategoryPredictionRequest,
    request: Request,
    current_user: dict = Depends(get_current_user),
):
    # Authentication is required, but prediction does not use or mutate user data.
    del current_user
    category, confidence = run_category_prediction(
        request.app.state.category_classifier,
        prediction.description,
    )
    return {
        "suggested_category": category,
        "confidence": confidence,
        "advisory_only": True,
    }


@app.post("/chat", response_model=ChatResponse)
def chat_with_assistant(
    chat_request: ChatRequest,
    current_user: dict = Depends(get_current_user),
    _rate_limit: None = Depends(require_auth_rate_limit("chat")),
):
    try:
        reply = generate_chat_reply(
            current_user,
            chat_request.message,
            chat_request.history,
        )
    except ChatbotNotConfigured as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The AI assistant is not configured",
        ) from error
    except ChatbotTimeout as error:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="The AI assistant timed out",
        ) from error
    except ChatbotUpstreamError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The AI assistant provider is unavailable",
        ) from error

    return {"reply": reply, "advisory_only": True}


@app.post("/complaints")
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

    except DATABASE_INTEGRITY_ERRORS:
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
            "updated_at": row[8],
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


@app.patch("/admin/complaints/{complaint_id}")
@app.patch("/complaints/{complaint_id}")
@app.put("/complaints/{complaint_id}")
def edit_complaint(
    complaint_id: int,
    update: ComplaintUpdate,
    current_user: dict = Depends(get_current_user),
):
    complaint = get_complaint_by_id(complaint_id)
    if complaint is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Complaint not found",
        )

    if current_user["role"] == "student":
        if update.status is not None or update.department is not None:
            raise HTTPException(status_code=403, detail="Students can only edit category and description")
        if complaint[1] != current_user["id"]:
            raise HTTPException(status_code=403, detail="You can only edit your own complaints")
        updated = update_student_complaint(
            complaint_id, current_user["id"], update.category, update.description
        )
    else:
        if update.category is not None or update.description is not None:
            raise HTTPException(status_code=403, detail="Admins can only update status and department here")
        updated = update_complaint(complaint_id, status=update.status, department=update.department)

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


@app.post("/auth/register")
def register_user(
    user: UserRegister,
    _rate_limit: None = Depends(require_auth_rate_limit("register")),
):
    hashed_password = hash_password(user.password)

    try:
        create_user(
            user.name,
            user.student_id,
            user.email,
            hashed_password,
            department=user.department,
        )

    except DATABASE_INTEGRITY_ERRORS:
        raise HTTPException(
            status_code=409,
            detail="Email or student ID already exists"
        )

    return {"message": "Student registered successfully"}


@app.post("/auth/admin/register")
def register_admin(
    admin: AdminRegister,
    _rate_limit: None = Depends(require_auth_rate_limit("admin_register")),
):
    try:
        registered = register_admin_with_organization_code(
            admin.name,
            admin.email,
            hash_password(admin.password),
            admin.organization_code,
            admin.department,
        )
    except DATABASE_INTEGRITY_ERRORS:
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    if not registered:
        raise HTTPException(status_code=403, detail="Invalid or already-used organization code")
    return {"message": "Admin registered successfully"}


@app.post("/auth/login")
def login_user(
    user: UserLogin,
    _rate_limit: None = Depends(require_auth_rate_limit("login")),
):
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

    if user.expected_role is not None and db_user[5] != user.expected_role:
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
        "student_id": complaint[8],
        "category": complaint[2],
        "description": complaint[3],
        "department": complaint[4],
        "status": complaint[5]
    }


FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "Frontend"

if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
