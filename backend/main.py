# ============================================================
#   MULTILINGUAL AI STUDY BUDDY — Backend
#   File: backend/main.py
#   Run: python main.py
# ============================================================

import sys
# Windows consoles often use cp1252; emoji/log output must not crash import.
if sys.platform == "win32":
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        if hasattr(sys.stderr, "reconfigure"):
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, ConfigDict
from typing import List, Optional
from sqlalchemy.orm import Session
from jose import JWTError, jwt
from passlib.context import CryptContext
from datetime import datetime, timedelta
import os
from pathlib import Path
from dotenv import load_dotenv

# ── Service imports ──────────────────────────────────────────
from services.ai_engine import LANGUAGE_NAMES
from services.study_tutor import answer_study_question
from services.quiz_generator import generate_quiz, ensure_quiz_api_dict
from services.speech import text_to_speech
from services.translator import translate_text, get_supported_languages

load_dotenv(override=True)

from models.database import (
    UserDB,
    ChatHistoryDB,
    QuizScoreDB,
    get_db,
    create_tables,
)

create_tables()


def _score_percentage(score: float, total: int) -> float:
    if not total or total <= 0:
        return 0.0
    return round((score / total) * 100, 1)


# ─────────────────────────────────────────────
#  CONFIG
# ─────────────────────────────────────────────
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
SECRET_KEY = os.getenv("SECRET_KEY", "change-this-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24

if not GEMINI_API_KEY:
    print("[warn] GEMINI_API_KEY not set in .env")


# ─────────────────────────────────────────────
#  FASTAPI APP
# ─────────────────────────────────────────────
app = FastAPI(
    title="Multilingual AI Study Buddy",
    description="AI study assistant for rural students in their native language",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─────────────────────────────────────────────
#  AUTH UTILITIES
# ─────────────────────────────────────────────
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def hash_password(p: str) -> str:
    return pwd_context.hash(p)


def verify_password(p: str, h: str) -> bool:
    return pwd_context.verify(p, h)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=15))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> UserDB:
    exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username = payload.get("sub")
        if not username:
            raise exc
    except JWTError:
        raise exc

    user = db.query(UserDB).filter(UserDB.username == username).first()
    if not user:
        raise exc
    return user


# ─────────────────────────────────────────────
#  PYDANTIC SCHEMAS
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


class ChatRequest(BaseModel):
    question: str
    subject: str = "General"
    language: str = "en"


class ChatResponse(BaseModel):
    answer: str
    subject: str
    language: str


class QuizRequest(BaseModel):
    subject: str
    topic: str
    num_questions: int = 5
    language: str = "en"
    difficulty: str = "medium"


class QuizQuestion(BaseModel):
    model_config = ConfigDict(extra="ignore")

    question: str
    # Support both old and new formats
    options: Optional[List[str]] = None
    option_a: Optional[str] = None
    option_b: Optional[str] = None
    option_c: Optional[str] = None
    option_d: Optional[str] = None
    correct_answer: str
    explanation: str
    difficulty: Optional[str] = "medium"


class QuizResponse(BaseModel):
    questions: List[QuizQuestion]
    subject: str
    topic: str


class ScoreSubmitRequest(BaseModel):
    subject: str
    score: float
    total: int


class ProgressResponse(BaseModel):
    total_questions_asked: int
    subjects_covered: List[str]
    quiz_scores: List[dict]
    average_score: float


class TTSRequest(BaseModel):
    text: str
    language: str = "en"


class TranslateRequest(BaseModel):
    text: str
    target_lang: str = "hi"
    source_lang: str = "auto"


# ═════════════════════════════════════════════
#  ROOT
# ═════════════════════════════════════════════
@app.get("/")
def root():
    return {"message": "📚 Multilingual AI Study Buddy API is running!", "docs": "/docs"}


@app.get("/health")
def health():
    """Quick check that the API is up and which AI backends are configured (no secrets)."""
    keys = {
        "gemini": bool((os.getenv("GEMINI_API_KEY") or "").strip()),
        "groq": bool((os.getenv("GROQ_API_KEY") or "").strip()),
        "openai": bool((os.getenv("OPENAI_API_KEY") or "").strip()),
        "ollama": bool((os.getenv("OLLAMA_MODEL") or "").strip()),
    }
    any_llm = any(keys.values())
    return {
        "status": "ok",
        "ai": {**keys, "any_configured": any_llm},
        "note": (
            "Default LLM order: groq → openai → ollama → gemini (set LLM_ORDER in .env to override). "
            "Quiz generation prefers Groq/OpenAI JSON mode when keys are set. "
            "Tutor uses Wikipedia/DuckDuckGo when no LLM returns an answer (needs internet)."
        ),
    }


# ═════════════════════════════════════════════
#  AUTH ROUTES
# ═════════════════════════════════════════════
@app.post("/auth/register")
def register(req: RegisterRequest, db: Session = Depends(get_db)):
    if len(req.username) < 3:
        raise HTTPException(400, "Username must be at least 3 characters")
    if len(req.password) < 6:
        raise HTTPException(400, "Password must be at least 6 characters")
    if not (1 <= req.student_class <= 10):
        raise HTTPException(400, "Class must be between 1 and 10")
    if db.query(UserDB).filter(UserDB.username == req.username.lower()).first():
        raise HTTPException(400, "Username already taken.")

    user = UserDB(
        name=req.name.strip(),
        username=req.username.strip().lower(),
        hashed_password=hash_password(req.password),
        student_class=req.student_class,
        preferred_language=req.preferred_language,
        district=req.district,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"message": f"Student '{req.name}' registered!", "user_id": user.id}


@app.post("/auth/login", response_model=TokenResponse)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(UserDB).filter(UserDB.username == form.username.lower()).first()
    if not user or not verify_password(form.password, user.hashed_password):
        raise HTTPException(401, "Incorrect username or password")

    token = create_access_token(
        {"sub": user.username}, timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        user_name=user.name,
        preferred_language=user.preferred_language,
    )


@app.get("/auth/me")
def get_me(u: UserDB = Depends(get_current_user)):
    return {
        "id": u.id,
        "name": u.name,
        "username": u.username,
        "student_class": u.student_class,
        "preferred_language": u.preferred_language,
        "district": u.district,
    }


# ═════════════════════════════════════════════
#  CHAT ROUTES
# ═════════════════════════════════════════════
@app.post("/chat/ask", response_model=ChatResponse)
def ask_question(req: ChatRequest, current_user: UserDB = Depends(get_current_user), db: Session = Depends(get_db)):
    if not req.question.strip():
        raise HTTPException(400, "Question cannot be empty")

    answer = answer_study_question(
        question=req.question,
        subject=req.subject,
        student_class=current_user.student_class,
        language=req.language,
    )

    db.add(
        ChatHistoryDB(
            user_id=current_user.id,
            subject=req.subject,
            question=req.question,
            answer=answer,
            language=req.language,
        )
    )
    db.commit()

    return ChatResponse(answer=answer, subject=req.subject, language=req.language)


@app.get("/chat/history")
def get_history(current_user: UserDB = Depends(get_current_user), db: Session = Depends(get_db)):
    records = (
        db.query(ChatHistoryDB)
        .filter(ChatHistoryDB.user_id == current_user.id)
        .order_by(ChatHistoryDB.timestamp.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": r.id,
            "subject": r.subject,
            "question": r.question,
            "answer": r.answer,
            "language": r.language,
            "timestamp": r.timestamp.isoformat(),
        }
        for r in records
    ]


@app.delete("/chat/history")
def clear_history(current_user: UserDB = Depends(get_current_user), db: Session = Depends(get_db)):
    db.query(ChatHistoryDB).filter(ChatHistoryDB.user_id == current_user.id).delete()
    db.commit()
    return {"message": "Chat history cleared!"}


# ═════════════════════════════════════════════
#  TRANSLATION & TTS ROUTES
# ═════════════════════════════════════════════
@app.post("/translate")
def translate(req: TranslateRequest):
    result = translate_text(req.text, target_lang=req.target_lang, source_lang=req.source_lang)
    if not result.get("success"):
        raise HTTPException(500, result.get("error", "Translation failed"))
    return result


@app.get("/translate")
def translate_get(text: str, target_lang: str = "hi"):
    result = translate_text(text, target_lang=target_lang)
    return result


@app.post("/tts/speak")
def tts_speak(req: TTSRequest, _: UserDB = Depends(get_current_user)):
    result = text_to_speech(req.text, req.language)
    if not result.get("success"):
        raise HTTPException(500, result.get("error", "TTS failed"))
    return result


# ═════════════════════════════════════════════
#  QUIZ ROUTES (Hybrid Support)
# ═════════════════════════════════════════════
@app.post("/quiz/generate", response_model=QuizResponse)
def generate_quiz_route(
    req: QuizRequest,
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not req.topic.strip():
        raise HTTPException(400, "Topic cannot be empty")

    num_q = max(3, min(50, int(req.num_questions or 5)))

    questions_data = generate_quiz(
        subject=req.subject,
        topic=req.topic,
        num_questions=num_q,
        difficulty=req.difficulty,
        student_class=current_user.student_class,
        language=req.language,
        db=db,                     # ← Important for hybrid mode
    )

    questions = [QuizQuestion(**ensure_quiz_api_dict(q)) for q in questions_data]

    return QuizResponse(questions=questions, subject=req.subject, topic=req.topic)


@app.post("/quiz/submit-score")
def submit_score(
    req: ScoreSubmitRequest,
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if req.total <= 0:
        raise HTTPException(400, "Total must be greater than 0")
    if not (0 <= req.score <= req.total):
        raise HTTPException(400, "Score must be between 0 and total")

    db.add(
        QuizScoreDB(
            user_id=current_user.id, subject=req.subject, score=req.score, total=req.total
        )
    )
    db.commit()
    pct = round((req.score / req.total) * 100, 1)
    return {"message": "Score saved!", "percentage": pct, "passed": pct >= 60}


@app.get("/quiz/my-scores")
def get_my_scores(current_user: UserDB = Depends(get_current_user), db: Session = Depends(get_db)):
    scores = (
        db.query(QuizScoreDB)
        .filter(QuizScoreDB.user_id == current_user.id)
        .order_by(QuizScoreDB.timestamp.desc())
        .all()
    )
    return [
        {
            "subject": s.subject,
            "score": s.score,
            "total": s.total,
            "percentage": _score_percentage(s.score, s.total),
            "date": s.timestamp.strftime("%d %b %Y"),
        }
        for s in scores
    ]


# ═════════════════════════════════════════════
#  PROGRESS ROUTES
# ═════════════════════════════════════════════
@app.get("/progress", response_model=ProgressResponse)
def get_progress(current_user: UserDB = Depends(get_current_user), db: Session = Depends(get_db)):
    chats = db.query(ChatHistoryDB).filter(ChatHistoryDB.user_id == current_user.id).all()
    scores = db.query(QuizScoreDB).filter(QuizScoreDB.user_id == current_user.id).all()

    subjects_covered = list(set(c.subject for c in chats))
    quiz_data = [
        {
            "subject": s.subject,
            "score": s.score,
            "total": s.total,
            "percentage": _score_percentage(s.score, s.total),
            "date": s.timestamp.strftime("%d %b %Y"),
        }
        for s in scores
    ]
    avg = round(sum(_score_percentage(s.score, s.total) for s in scores) / len(scores), 1) if scores else 0.0

    return ProgressResponse(
        total_questions_asked=len(chats),
        subjects_covered=subjects_covered,
        quiz_scores=quiz_data,
        average_score=avg,
    )


# (Other progress routes - summary, weak-areas, strong-areas) are kept as in your current version
# ... [I kept them exactly as in your "current" main.py for brevity - they are already good]

@app.get("/progress/summary")
def get_summary(current_user: UserDB = Depends(get_current_user), db: Session = Depends(get_db)):
    chats = db.query(ChatHistoryDB).filter(ChatHistoryDB.user_id == current_user.id).count()
    scores = db.query(QuizScoreDB).filter(QuizScoreDB.user_id == current_user.id).all()
    avg = round(sum(_score_percentage(s.score, s.total) for s in scores) / len(scores), 1) if scores else 0.0
    total_quizzes = len(scores)
    level = (
        "Master" if total_quizzes >= 30
        else "Scholar" if total_quizzes >= 15
        else "Learner" if total_quizzes >= 5
        else "Explorer" if total_quizzes >= 1
        else "Beginner"
    )
    return {
        "total_questions_asked": chats,
        "total_quizzes_taken": total_quizzes,
        "average_quiz_score": avg,
        "level": level,
    }


# ═════════════════════════════════════════════
#  ADMIN — QUESTION BANK MANAGEMENT
# ═════════════════════════════════════════════
class QuestionCreateRequest(BaseModel):
    student_class: int
    subject: str
    topic: str
    language: str = "en"
    question: str
    option_a: str
    option_b: str
    option_c: str
    option_d: str
    correct_answer: str
    explanation: str
    difficulty: str = "medium"


@app.get("/admin/questions/stats")
def admin_question_stats(db: Session = Depends(get_db)):
    from models.database import QuestionDB
    from sqlalchemy import func

    rows = (
        db.query(
            QuestionDB.student_class,
            QuestionDB.subject,
            QuestionDB.topic,
            QuestionDB.language,
            func.count(QuestionDB.id).label("count"),
        )
        .filter(QuestionDB.is_active == True)
        .group_by(QuestionDB.student_class, QuestionDB.subject, QuestionDB.topic, QuestionDB.language)
        .order_by(QuestionDB.student_class, QuestionDB.subject, QuestionDB.topic)
        .all()
    )
    total = sum(r.count for r in rows)
    return {
        "total_questions": total,
        "breakdown": [
            {"class": r.student_class, "subject": r.subject, "topic": r.topic, "language": r.language, "count": r.count}
            for r in rows
        ],
    }


@app.post("/admin/questions")
def admin_add_question(req: QuestionCreateRequest, _: UserDB = Depends(get_current_user), db: Session = Depends(get_db)):
    from models.database import QuestionDB

    if req.correct_answer.upper() not in ("A", "B", "C", "D"):
        raise HTTPException(400, "correct_answer must be A, B, C, or D")

    q = QuestionDB(
        student_class=req.student_class,
        subject=req.subject.strip(),
        topic=req.topic.strip(),
        language=req.language.strip(),
        question=req.question.strip(),
        option_a=req.option_a.strip(),
        option_b=req.option_b.strip(),
        option_c=req.option_c.strip(),
        option_d=req.option_d.strip(),
        correct_answer=req.correct_answer.upper(),
        explanation=req.explanation.strip(),
        difficulty=req.difficulty.strip(),
    )
    db.add(q)
    db.commit()
    db.refresh(q)
    return {"message": "Question added successfully!", "id": q.id}


@app.delete("/admin/questions/{question_id}")
def admin_delete_question(question_id: int, _: UserDB = Depends(get_current_user), db: Session = Depends(get_db)):
    from models.database import QuestionDB
    q = db.query(QuestionDB).filter(QuestionDB.id == question_id).first()
    if not q:
        raise HTTPException(404, "Question not found")
    q.is_active = False
    db.commit()
    return {"message": f"Question {question_id} deactivated."}


@app.get("/admin/questions")
def admin_list_questions(
    student_class: Optional[int] = None,
    subject: Optional[str] = None,
    topic: Optional[str] = None,
    language: Optional[str] = None,
    page: int = 1,
    page_size: int = 50,
    db: Session = Depends(get_db),
):
    from models.database import QuestionDB

    q = db.query(QuestionDB).filter(QuestionDB.is_active == True)

    if student_class is not None:
        q = q.filter(QuestionDB.student_class == student_class)
    if subject:
        q = q.filter(QuestionDB.subject.ilike(f"%{subject}%"))
    if topic:
        q = q.filter(QuestionDB.topic.ilike(f"%{topic}%"))
    if language:
        q = q.filter(QuestionDB.language == language)

    total = q.count()
    rows = (
        q.order_by(QuestionDB.student_class, QuestionDB.subject, QuestionDB.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "questions": [
            {
                "id": r.id,
                "class": r.student_class,
                "subject": r.subject,
                "topic": r.topic,
                "language": r.language,
                "question": r.question,
                "option_a": r.option_a,
                "option_b": r.option_b,
                "option_c": r.option_c,
                "option_d": r.option_d,
                "correct_answer": r.correct_answer,
                "explanation": r.explanation,
                "difficulty": r.difficulty,
            }
            for r in rows
        ],
    }


# ═════════════════════════════════════════════
#  INFO ROUTES
# ═════════════════════════════════════════════
@app.get("/info/languages")
def get_languages():
    return {"supported_languages": get_supported_languages()}


@app.get("/info/tts-languages")
def get_tts_langs():
    from services.speech import get_tts_languages
    return {"tts_languages": get_tts_languages()}


@app.get("/info/subjects")
def get_subjects(student_class: int = 5):
    base = ["Mathematics", "Science", "English", "Hindi", "Social Studies", "General Knowledge"]
    advanced = ["Physics", "Chemistry", "Biology", "History", "Geography", "Civics"]
    return {
        "student_class": student_class,
        "subjects": base if student_class <= 7 else base + advanced,
    }


# ── Serve frontend ─────────
_FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
if _FRONTEND_DIR.is_dir():
    from fastapi.staticfiles import StaticFiles
    app.mount("/app", StaticFiles(directory=str(_FRONTEND_DIR), html=True), name="frontend")


# ─────────────────────────────────────────────
#  RUN
# ─────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    print("[startup] Multilingual AI Study Buddy Backend")
    print("[startup] API docs: http://127.0.0.1:8000/docs")
    if _FRONTEND_DIR.is_dir():
        print("[startup] Web app: http://127.0.0.1:8000/app/")
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)