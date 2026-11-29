import sqlite3
from fastapi import FastAPI, HTTPException
from app.schemas import ComplaintCreate, UserRegister, UserLogin
from app.database import create_user
from app.security import hash_password, verify_password
from app.auth import create_access_token
from app.database import get_user_by_email

app = FastAPI()

@app.get("/health")
def health_check():
    return {"status": "healthy"}

@app.post("/complaints")
def create_complaint(complaint: ComplaintCreate):
    # Here you would typically save the complaint to a database
    return {"message": "Complaint created successfully",
            "complaint": complaint
            }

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
        "token_type": "bearer"
    }