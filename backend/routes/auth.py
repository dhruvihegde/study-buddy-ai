# ============================================================
#   FILE: backend/routes/auth.py
#   Authentication routes — Register, Login, Get Profile
# ============================================================

from fastapi import APIRouter, HTTPException, Depends, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from pydantic import BaseModel
from datetime import timedelta

from models.database import UserDB, get_db
from main import (
    hash_password, verify_password,
    create_access_token, get_current_user,
    ACCESS_TOKEN_EXPIRE_MINUTES
)

router = APIRouter(prefix="/auth", tags=["Authentication"])

# ─────────────────────────────────────────────
#  SCHEMAS
# ─────────────────────────────────────────────
class RegisterRequest(BaseModel):
    name: str
    username: str
    password: str
    student_class: int = 5
    preferred_language: str = "en"
    district: str = ""

class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    user_name: str
    preferred_language: str

# ─────────────────────────────────────────────
#  REGISTER
# ─────────────────────────────────────────────
@router.post("/register", summary="Register a new student")
def register(req: RegisterRequest, db: Session = Depends(get_db)):
    if len(req.username) < 3:
        raise HTTPException(status_code=400, detail="Username must be at least 3 characters")
    if len(req.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")
    if not (1 <= req.student_class <= 10):
        raise HTTPException(status_code=400, detail="Class must be between 1 and 10")
    uname = req.username.strip().lower()
    if db.query(UserDB).filter(UserDB.username == uname).first():
        raise HTTPException(status_code=400, detail="Username already taken. Try a different one.")

    user = UserDB(
        name               = req.name.strip(),
        username           = uname,
        hashed_password    = hash_password(req.password),
        student_class      = req.student_class,
        preferred_language = req.preferred_language,
        district           = req.district,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {
        "message": f"Student '{req.name.strip()}' registered successfully.",
        "user_id": user.id
    }

# ─────────────────────────────────────────────
#  LOGIN
# ─────────────────────────────────────────────
@router.post("/login", response_model=TokenResponse, summary="Login and get JWT token")
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(UserDB).filter(UserDB.username == form.username.strip().lower()).first()
    if not user or not verify_password(form.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Incorrect username or password")

    token = create_access_token(
        data={"sub": user.username},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        user_name=user.name,
        preferred_language=user.preferred_language
    )

# ─────────────────────────────────────────────
#  GET MY PROFILE
# ─────────────────────────────────────────────
@router.get("/me", summary="Get current logged-in student info")
def get_me(current_user: UserDB = Depends(get_current_user)):
    return {
        "id":                 current_user.id,
        "name":               current_user.name,
        "username":           current_user.username,
        "student_class":      current_user.student_class,
        "preferred_language": current_user.preferred_language,
        "district":           current_user.district,
        "joined":             current_user.created_at.strftime("%Y-%m-%d"),
    }

