# ============================================================
#   FILE: backend/routes/quiz.py
#   Quiz routes — Generate Quiz, Submit Score
# ============================================================

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List

from models.database import QuizScoreDB, UserDB, get_db
from services.quiz_generator import generate_quiz, calculate_score
from main import get_current_user

router = APIRouter(prefix="/quiz", tags=["Quiz"])


def _score_percentage(score: float, total: int) -> float:
    if not total or total <= 0:
        return 0.0
    return round((score / total) * 100, 1)


# ─────────────────────────────────────────────
#  SCHEMAS
# ─────────────────────────────────────────────
class QuizRequest(BaseModel):
    subject: str
    topic: str
    num_questions: int = 5
    language: str = "en"
    difficulty: str = "medium"   # easy / medium / hard

class QuizQuestion(BaseModel):
    question: str
    options: List[str]
    correct_answer: str
    explanation: str

class QuizResponse(BaseModel):
    questions: List[QuizQuestion]
    subject: str
    topic: str

class ScoreSubmitRequest(BaseModel):
    subject: str
    score: float
    total: int

# ─────────────────────────────────────────────
#  GENERATE QUIZ
# ─────────────────────────────────────────────
@router.post("/generate", response_model=QuizResponse, summary="Generate a quiz on any topic")
def create_quiz(
    req: QuizRequest,
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not req.topic.strip():
        raise HTTPException(status_code=400, detail="Topic cannot be empty")
    num_q = max(3, min(50, int(req.num_questions or 5)))
    questions_data = generate_quiz(
        subject       = req.subject,
        topic         = req.topic,
        num_questions = num_q,
        difficulty    = req.difficulty,
        student_class = current_user.student_class,
        language      = req.language,
        db            = db,
    )
    questions = [QuizQuestion(**q) for q in questions_data]
    return QuizResponse(questions=questions, subject=req.subject, topic=req.topic)

# ─────────────────────────────────────────────
#  SUBMIT SCORE
# ─────────────────────────────────────────────
@router.post("/submit-score", summary="Submit quiz score to track progress")
def submit_score(
    req: ScoreSubmitRequest,
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if req.total <= 0:
        raise HTTPException(status_code=400, detail="Total must be greater than 0")
    if not (0 <= req.score <= req.total):
        raise HTTPException(status_code=400, detail="Score must be between 0 and total")
    record = QuizScoreDB(
        user_id = current_user.id,
        subject = req.subject,
        score   = req.score,
        total   = req.total,
    )
    db.add(record)
    db.commit()
    percentage = round((req.score / req.total) * 100, 1) if req.total > 0 else 0
    return {
        "message":    "Score saved!",
        "percentage": percentage,
        "passed":     percentage >= 60
    }

# ─────────────────────────────────────────────
#  GET ALL QUIZ SCORES
# ─────────────────────────────────────────────
@router.get("/my-scores", summary="Get all quiz scores for this student")
def get_scores(
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    scores = (
        db.query(QuizScoreDB)
        .filter(QuizScoreDB.user_id == current_user.id)
        .order_by(QuizScoreDB.timestamp.desc())
        .all()
    )
    return [
        {
            "subject":    s.subject,
            "score":      s.score,
            "total":      s.total,
            "percentage": _score_percentage(s.score, s.total),
            "date":       s.timestamp.strftime("%Y-%m-%d"),
        }
        for s in scores
    ]