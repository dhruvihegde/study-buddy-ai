# ============================================================
#   FILE: backend/models/database.py
#   Supabase + SQLite compatible with Question Bank support
# ============================================================

import sys
if sys.platform == "win32":
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        if hasattr(sys.stderr, "reconfigure"):
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from sqlalchemy import (
    create_engine, Column, Integer, String, Float,
    DateTime, Text, Boolean, text
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import datetime
import os
from dotenv import load_dotenv

load_dotenv(override=True)


def _normalize_database_url(url: str) -> str:
    u = (url or "").strip()
    if not u or u.startswith("sqlite"):
        return u
    if u.startswith("postgres://"):
        u = "postgresql+psycopg2://" + u[len("postgres://"):]
    if "supabase.co" in u and "sslmode" not in u:
        u += "&" if "?" in u else "?"
        u += "sslmode=require"
    return u


_SQLITE_LOCAL = "sqlite:///./study_buddy.db"

CONFIGURED_DATABASE_URL = _normalize_database_url(
    os.getenv("DATABASE_URL", _SQLITE_LOCAL)
)
DATABASE_URL = CONFIGURED_DATABASE_URL


def _build_engine():
    """Use PostgreSQL/Supabase when possible, otherwise fallback to local SQLite."""
    global DATABASE_URL
    url = CONFIGURED_DATABASE_URL

    if url.startswith("sqlite"):
        eng = create_engine(url, connect_args={"check_same_thread": False})
        print("[db] Using SQLite (local file)")
        return eng

    try:
        eng = create_engine(url, pool_pre_ping=True)
        with eng.connect() as conn:
            conn.execute(text("SELECT 1"))
        print("[db] PostgreSQL / Supabase connected ✅")
        return eng
    except Exception as e:
        err = str(e).strip().split("\n")[0][:220]
        print(
            f"[db] PostgreSQL connection failed ({err}). "
            f"Falling back to local SQLite: {_SQLITE_LOCAL}"
        )
        DATABASE_URL = _SQLITE_LOCAL
        return create_engine(
            _SQLITE_LOCAL,
            connect_args={"check_same_thread": False},
        )


engine = _build_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


# ─────────────────────────────────────────────
#  TABLE 1: USERS
# ─────────────────────────────────────────────
class UserDB(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    username = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    student_class = Column(Integer, default=5)
    preferred_language = Column(String, default="en")
    district = Column(String, default="")
    created_at = Column(DateTime, default=datetime.utcnow)


# ─────────────────────────────────────────────
#  TABLE 2: CHAT HISTORY
# ─────────────────────────────────────────────
class ChatHistoryDB(Base):
    __tablename__ = "chat_history"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False)
    subject = Column(String, default="General")
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=False)
    language = Column(String, default="en")
    timestamp = Column(DateTime, default=datetime.utcnow)


# ─────────────────────────────────────────────
#  TABLE 3: QUIZ SCORES
# ─────────────────────────────────────────────
class QuizScoreDB(Base):
    __tablename__ = "quiz_scores"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False)
    subject = Column(String, nullable=False)
    score = Column(Float, nullable=False)
    total = Column(Integer, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow)


# ─────────────────────────────────────────────
#  TABLE 4: QUESTION BANK (Manual Questions)
# ─────────────────────────────────────────────
class QuestionDB(Base):
    __tablename__ = "questions"

    id = Column(Integer, primary_key=True, index=True)
    student_class = Column(Integer, nullable=False, index=True)
    subject = Column(String, nullable=False, index=True)
    topic = Column(String, nullable=False, index=True)
    language = Column(String, nullable=False, default="en", index=True)
    question = Column(Text, nullable=False)
    option_a = Column(Text, nullable=False)
    option_b = Column(Text, nullable=False)
    option_c = Column(Text, nullable=False)
    option_d = Column(Text, nullable=False)
    correct_answer = Column(String(1), nullable=False)   # Stores "A", "B", "C", or "D"
    explanation = Column(Text, nullable=False)
    difficulty = Column(String, default="medium")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    def to_quiz_format(self) -> dict:
        """
        Convert database row to quiz format.
        Returns BOTH old-style (options list) and new-style (option_a/b/c/d) for compatibility.
        """
        return {
            # New recommended format (used by latest quiz_generator)
            "question": self.question,
            "option_a": self.option_a,
            "option_b": self.option_b,
            "option_c": self.option_c,
            "option_d": self.option_d,
            "correct_answer": self.correct_answer,        # "A", "B", "C", or "D"
            "explanation": self.explanation,
            "difficulty": self.difficulty,

            # Old format (for backward compatibility if needed)
            "options": [
                f"A) {self.option_a}",
                f"B) {self.option_b}",
                f"C) {self.option_c}",
                f"D) {self.option_d}"
            ],
        }


# ─────────────────────────────────────────────
#  CREATE TABLES (Only for local SQLite development)
#  For Supabase: Run your supabase_questions.sql manually in SQL Editor
# ─────────────────────────────────────────────
def create_tables():
    if DATABASE_URL.startswith("sqlite"):
        Base.metadata.create_all(bind=engine)
        print("[db] SQLite tables created/verified successfully.")
    else:
        print("[db] Supabase mode: Tables should be created via SQL migration.")


# ─────────────────────────────────────────────
#  DB SESSION DEPENDENCY (for FastAPI)
# ─────────────────────────────────────────────
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()