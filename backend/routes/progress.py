# ============================================================
#   FILE: backend/routes/progress.py
#   Progress routes — Dashboard, Weak Areas, Stats
# ============================================================

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List

from models.database import ChatHistoryDB, QuizScoreDB, UserDB, get_db
from main import get_current_user

router = APIRouter(prefix="/progress", tags=["Progress Tracker"])


def _score_percentage(score: float, total: int) -> float:
    if not total or total <= 0:
        return 0.0
    return round((score / total) * 100, 1)


# ─────────────────────────────────────────────
#  SCHEMAS
# ─────────────────────────────────────────────
class ProgressResponse(BaseModel):
    total_questions_asked: int
    subjects_covered: List[str]
    quiz_scores: List[dict]
    average_score: float

# ─────────────────────────────────────────────
#  OVERALL PROGRESS
# ─────────────────────────────────────────────
@router.get("", response_model=ProgressResponse, summary="Get student's overall progress")
def get_progress(
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    chats  = db.query(ChatHistoryDB).filter(ChatHistoryDB.user_id == current_user.id).all()
    scores = db.query(QuizScoreDB).filter(QuizScoreDB.user_id == current_user.id).all()

    subjects_covered = list(set(c.subject for c in chats))
    quiz_data = [
        {
            "subject":    s.subject,
            "score":      s.score,
            "total":      s.total,
            "percentage": _score_percentage(s.score, s.total),
            "date":       s.timestamp.strftime("%Y-%m-%d"),
        }
        for s in scores
    ]
    avg_score = (
        round(sum(_score_percentage(s.score, s.total) for s in scores) / len(scores), 1)
        if scores else 0.0
    )
    return ProgressResponse(
        total_questions_asked = len(chats),
        subjects_covered      = subjects_covered,
        quiz_scores           = quiz_data,
        average_score         = avg_score,
    )

# ─────────────────────────────────────────────
#  WEAK AREAS
# ─────────────────────────────────────────────
@router.get("/weak-areas", summary="Identify subjects where student needs improvement")
def get_weak_areas(
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    scores = db.query(QuizScoreDB).filter(QuizScoreDB.user_id == current_user.id).all()
    if not scores:
        return {"weak_areas": [], "message": "Take some quizzes first to identify weak areas!"}

    subject_scores: dict = {}
    for s in scores:
        if s.subject not in subject_scores:
            subject_scores[s.subject] = []
        subject_scores[s.subject].append(_score_percentage(s.score, s.total))

    weak = [
        {"subject": subj, "average": round(sum(vals) / len(vals), 1)}
        for subj, vals in subject_scores.items()
        if (sum(vals) / len(vals)) < 60
    ]
    weak.sort(key=lambda x: x["average"])
    return {"weak_areas": weak}

# ─────────────────────────────────────────────
#  STRONG AREAS
# ─────────────────────────────────────────────
@router.get("/strong-areas", summary="Identify subjects where student is doing well")
def get_strong_areas(
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    scores = db.query(QuizScoreDB).filter(QuizScoreDB.user_id == current_user.id).all()
    if not scores:
        return {"strong_areas": [], "message": "Take some quizzes first!"}

    subject_scores: dict = {}
    for s in scores:
        if s.subject not in subject_scores:
            subject_scores[s.subject] = []
        subject_scores[s.subject].append(_score_percentage(s.score, s.total))

    strong = [
        {"subject": subj, "average": round(sum(vals) / len(vals), 1)}
        for subj, vals in subject_scores.items()
        if (sum(vals) / len(vals)) >= 60
    ]
    strong.sort(key=lambda x: x["average"], reverse=True)
    return {"strong_areas": strong}

# ─────────────────────────────────────────────
#  SUMMARY STATS
# ─────────────────────────────────────────────
@router.get("/summary", summary="Get a quick summary of student activity")
def get_summary(
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    total_chats  = db.query(ChatHistoryDB).filter(ChatHistoryDB.user_id == current_user.id).count()
    total_quizzes = db.query(QuizScoreDB).filter(QuizScoreDB.user_id == current_user.id).count()
    scores = db.query(QuizScoreDB).filter(QuizScoreDB.user_id == current_user.id).all()
    avg = round(sum(_score_percentage(s.score, s.total) for s in scores) / len(scores), 1) if scores else 0.0

    return {
        "student_name":          current_user.name,
        "student_class":         current_user.student_class,
        "total_questions_asked": total_chats,
        "total_quizzes_taken":   total_quizzes,
        "average_quiz_score":    avg,
        "level": (
            "🌟 Excellent" if avg >= 80 else
            "👍 Good"      if avg >= 60 else
            "📖 Keep Studying" if avg > 0 else
            "🆕 Just Started"
        ),
    }