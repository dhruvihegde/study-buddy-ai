# ============================================================
#   FILE: backend/routes/chat.py
#   Chat routes — AI Doubt Solver, Chat History
# ============================================================

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel

from models.database import ChatHistoryDB, get_db
from services.study_tutor import answer_study_question
from main import get_current_user
from models.database import UserDB

router = APIRouter(prefix="/chat", tags=["Chat - AI Doubt Solver"])

# ─────────────────────────────────────────────
#  SCHEMAS
# ─────────────────────────────────────────────
class ChatRequest(BaseModel):
    question: str
    subject: str = "General"
    language: str = "en"

class ChatResponse(BaseModel):
    answer: str
    subject: str
    language: str

# ─────────────────────────────────────────────
#  ASK A QUESTION
# ─────────────────────────────────────────────
@router.post("/ask", response_model=ChatResponse, summary="Ask the AI a study question")
def ask_question(
    req: ChatRequest,
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty")
    answer = answer_study_question(
        question      = req.question,
        subject       = req.subject,
        student_class = current_user.student_class,
        language      = req.language,
    )

    # Save to chat history
    history = ChatHistoryDB(
        user_id  = current_user.id,
        subject  = req.subject,
        question = req.question,
        answer   = answer,
        language = req.language,
    )
    db.add(history)
    db.commit()

    return ChatResponse(answer=answer, subject=req.subject, language=req.language)

# ─────────────────────────────────────────────
#  GET CHAT HISTORY
# ─────────────────────────────────────────────
@router.get("/history", summary="Get student's past questions and answers")
def get_history(
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    records = (
        db.query(ChatHistoryDB)
        .filter(ChatHistoryDB.user_id == current_user.id)
        .order_by(ChatHistoryDB.timestamp.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id":        r.id,
            "subject":   r.subject,
            "question":  r.question,
            "answer":    r.answer,
            "language":  r.language,
            "timestamp": r.timestamp.isoformat(),
        }
        for r in records
    ]

# ─────────────────────────────────────────────
#  DELETE CHAT HISTORY
# ─────────────────────────────────────────────
@router.delete("/history", summary="Clear all chat history for this student")
def clear_history(
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    db.query(ChatHistoryDB).filter(ChatHistoryDB.user_id == current_user.id).delete()
    db.commit()
    return {"message": "Chat history cleared successfully!"}