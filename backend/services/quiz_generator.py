# ============================================================
#   FILE: backend/services/quiz_generator.py
#   HYBRID QUIZ GENERATOR (Manual from DB + AI from Gemini)
# ============================================================

import json
import re
import random
from typing import List, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import func

from models.database import QuestionDB
from services.ai_engine import build_quiz_prompt
from services.study_tutor import complete_llm_prompt


# ─────────────────────────────────────────────
#  FETCH MANUAL QUESTIONS FROM DATABASE
# ─────────────────────────────────────────────
def _fetch_manual(
    db: Session, 
    subject: str, 
    topic: str, 
    student_class: int, 
    language: str, 
    limit: int
) -> List[Dict]:
    """Fetch manual questions from Supabase with fallback logic."""
    
    def query_questions(cls: int, lang: str):
        return (
            db.query(QuestionDB)
            .filter(
                QuestionDB.student_class == cls,
                func.lower(QuestionDB.subject) == subject.lower(),
                func.lower(QuestionDB.topic) == topic.lower(),
                func.lower(QuestionDB.language) == lang.lower(),
                QuestionDB.is_active == True,
            )
            .order_by(func.random())
            .limit(limit)
            .all()
        )

    # Primary query
    rows = query_questions(student_class, language)

    # Fallback 1: Same class, English
    if not rows and language != "en":
        rows = query_questions(student_class, "en")

    # Fallback 2: Nearby classes
    if not rows:
        for delta in [1, -1, 2, -2, 3, -3, 4, -4, 5, -5]:
            alt_class = student_class + delta
            if 1 <= alt_class <= 10:
                rows = query_questions(alt_class, language) or query_questions(alt_class, "en")
                if rows:
                    break

    # Fallback 3: Same subject/topic/language for any class (shared bank)
    def query_any_class(lang: str):
        return (
            db.query(QuestionDB)
            .filter(
                func.lower(QuestionDB.subject) == subject.lower(),
                func.lower(QuestionDB.topic) == topic.lower(),
                func.lower(QuestionDB.language) == lang.lower(),
                QuestionDB.is_active == True,
            )
            .order_by(func.random())
            .limit(limit)
            .all()
        )

    if not rows:
        rows = query_any_class(language)
    if not rows and language != "en":
        rows = query_any_class("en")

    return [row.to_quiz_format() for row in rows]


# ─────────────────────────────────────────────
#  GENERATE AI QUESTIONS (Improved Parsing)
# ─────────────────────────────────────────────
def _generate_ai(
    subject: str,
    topic: str,
    count: int,
    difficulty: str,
    student_class: int,
    language: str,
) -> List[Dict]:
    """Generate questions using Gemini AI with robust parsing."""
    if count <= 0:
        return []

    prompt = build_quiz_prompt(subject, topic, count, difficulty, student_class, language)
    raw = complete_llm_prompt(prompt)

    if not raw or not isinstance(raw, str):
        print(f"[quiz_generator] AI returned empty response")
        return []

    print(f"[quiz_generator] AI raw length: {len(raw)} | First 200: {repr(raw[:200])}")

    # Clean response
    cleaned = re.sub(r"```(?:json|python|javascript)?\s*", "", raw).strip().strip("`").strip()

    # Extract JSON array
    start = cleaned.find("[")
    end = cleaned.rfind("]")
    if start == -1 or end <= start:
        print("[quiz_generator] No JSON array found in AI response")
        return []

    json_str = cleaned[start : end + 1]

    def _parse_array(payload: str):
        data = json.loads(payload)
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            for key in ("questions", "items", "data", "quiz"):
                if key in data and isinstance(data[key], list):
                    return data[key]
        return None

    try:
        data = _parse_array(json_str)
        if data is None:
            # Whole body might be a single object with nested list
            try:
                obj = json.loads(cleaned)
                if isinstance(obj, dict):
                    for key in ("questions", "items", "data", "quiz"):
                        if key in obj and isinstance(obj[key], list):
                            data = obj[key]
                            break
            except json.JSONDecodeError:
                data = None
        if not data:
            print("[quiz_generator] No JSON array found after parsing")
            return []

        valid_questions = []
        for q in data:
            normalized = _normalize_ai_question(q)
            if normalized:
                valid_questions.append(normalized)

        print(f"[quiz_generator] AI generated {len(valid_questions)} valid questions")
        return valid_questions

    except json.JSONDecodeError as e:
        print(f"[quiz_generator] JSON parse error: {e}")
        return []
    except Exception as e:
        print(f"[quiz_generator] Unexpected AI processing error: {e}")
        return []


# ─────────────────────────────────────────────
#  NORMALIZE AI QUESTION (Critical Fix)
# ─────────────────────────────────────────────
def _normalize_ai_question(q: Dict) -> Dict | None:
    """Convert AI output (options list or flat fields) to consistent format."""
    try:
        question_text = q.get("question") or q.get("q")
        if not question_text:
            return None

        # Handle both formats: "options": [...] or option_a, option_b, ...
        options = q.get("options")
        if isinstance(options, list) and len(options) >= 4:
            opt_a = str(options[0]).strip()
            opt_b = str(options[1]).strip()
            opt_c = str(options[2]).strip()
            opt_d = str(options[3]).strip()
        else:
            opt_a = str(q.get("option_a") or q.get("a", "")).strip()
            opt_b = str(q.get("option_b") or q.get("b", "")).strip()
            opt_c = str(q.get("option_c") or q.get("c", "")).strip()
            opt_d = str(q.get("option_d") or q.get("d", "")).strip()

        correct_raw = str(q.get("correct_answer") or q.get("correct") or "").strip().upper()
        # Extract only A/B/C/D
        correct = re.search(r'[ABCD]', correct_raw)
        correct_answer = correct.group(0) if correct else "A"

        explanation = str(q.get("explanation") or q.get("explain", "")).strip()

        if not all([opt_a, opt_b, opt_c, opt_d]):
            return None

        return {
            "question": question_text.strip(),
            "option_a": opt_a,
            "option_b": opt_b,
            "option_c": opt_c,
            "option_d": opt_d,
            "options": [opt_a, opt_b, opt_c, opt_d],
            "correct_answer": correct_answer,
            "explanation": explanation or "Explanation not provided.",
            "difficulty": q.get("difficulty", "medium"),
        }

    except Exception as e:
        print(f"[quiz_generator] Normalization failed: {e}")
        return None


# ─────────────────────────────────────────────
#  PLACEHOLDER / FALLBACK QUESTIONS
# ─────────────────────────────────────────────
def _placeholders(topic: str, count: int, start_index: int = 0) -> List[Dict]:
    """Return simple fallback questions when both manual and AI fail."""
    out: List[Dict] = []
    for i in range(max(0, count)):
        n = start_index + i + 1
        out.append(
            {
                "question": f"Quick check #{n} on {topic}: which option best fits?",
                "option_a": "First idea",
                "option_b": "Second idea",
                "option_c": "Third idea",
                "option_d": "Fourth idea",
                "options": ["First idea", "Second idea", "Third idea", "Fourth idea"],
                "correct_answer": "A",
                "explanation": f"Placeholder #{n} for {topic}; replace with real items in your question bank.",
                "difficulty": "medium",
            }
        )
    return out


# ─────────────────────────────────────────────
#  MAIN GENERATE QUIZ FUNCTION (Hybrid)
# ─────────────────────────────────────────────
MAX_QUIZ_QUESTIONS = 50
MIN_QUIZ_QUESTIONS = 3
# Smaller Gemini batches parse more reliably than one huge JSON array.
_AI_BATCH_SIZE = 7
_MAX_AI_ROUNDS = 8


def generate_quiz(
    subject: str,
    topic: str,
    num_questions: int,
    difficulty: str,
    student_class: int,
    language: str,
    db: Session
) -> List[Dict]:
    """
    Hybrid Quiz Generator:
    - Fills from manual bank first (up to requested count)
    - Uses batched AI calls until the list reaches num_questions
    - Placeholders only for any remaining slots
    Always returns exactly num_questions items (clamped to MIN/MAX).
    """
    num_questions = max(MIN_QUIZ_QUESTIONS, min(MAX_QUIZ_QUESTIONS, int(num_questions or MIN_QUIZ_QUESTIONS)))

    print(
        f"[quiz_generator] Generating {num_questions} questions | "
        f"Class {student_class} | {subject}/{topic}/{language}"
    )

    # Step 1: Manual bank first (as many as we need)
    manual_questions = _fetch_manual(
        db, subject, topic, student_class, language, num_questions
    )
    combined: List[Dict] = list(manual_questions)
    seen_texts = {q["question"].strip().lower() for q in combined}

    # Step 2: AI in small batches until full or rounds exhausted
    needed = num_questions - len(combined)
    round_num = 0
    total_ai_added = 0
    while needed > 0 and round_num < _MAX_AI_ROUNDS:
        round_num += 1
        batch = min(needed, _AI_BATCH_SIZE)
        batch = max(batch, 1)
        before_len = len(combined)
        ai_batch = _generate_ai(
            subject, topic, batch, difficulty, student_class, language
        )
        for q in ai_batch:
            key = q["question"].strip().lower()
            if key not in seen_texts:
                seen_texts.add(key)
                combined.append(q)
                total_ai_added += 1
                if len(combined) >= num_questions:
                    break
        needed = num_questions - len(combined)
        # Stop early if AI keeps returning nothing new
        if len(combined) == before_len and not ai_batch:
            break

    # Step 3: Placeholders for any gap (guarantees exact length)
    still_needed = num_questions - len(combined)
    if still_needed > 0:
        combined.extend(_placeholders(topic, still_needed, start_index=len(combined)))

    random.shuffle(combined)
    final_quiz = combined[:num_questions]

    print(
        f"[quiz_generator] ✅ Final: {len(final_quiz)} questions "
        f"({len(manual_questions)} manual + ~{total_ai_added} AI unique)"
    )

    return [ensure_quiz_api_dict(q) for q in final_quiz]


# ─────────────────────────────────────────────
#  API-SAFE QUESTION DICTS (Pydantic / frontend)
# ─────────────────────────────────────────────
def ensure_quiz_api_dict(q: Dict[str, Any]) -> Dict[str, Any]:
    """Strip extras and guarantee `options` has 4 strings for JSON responses."""
    out = {k: v for k, v in q.items() if k != "correct_answer_full"}
    opts = out.get("options")
    if not isinstance(opts, list) or len(opts) < 4:
        out["options"] = [
            str(out.get("option_a") or ""),
            str(out.get("option_b") or ""),
            str(out.get("option_c") or ""),
            str(out.get("option_d") or ""),
        ]
    else:
        out["options"] = [str(x or "") for x in opts[:4]]
    for key in ("question", "correct_answer", "explanation"):
        if key not in out or out[key] is None:
            out[key] = ""
        else:
            out[key] = str(out[key])
    if not out.get("difficulty"):
        out["difficulty"] = "medium"
    return out


# ─────────────────────────────────────────────
#  SCORE CALCULATION
# ─────────────────────────────────────────────
def calculate_score(answers: List[str], correct_answers: List[str]) -> Dict:
    """Calculate student score."""
    if not correct_answers:
        return {"score": 0, "total": 0, "percentage": 0.0, "passed": False}

    score = sum(
        1 for a, c in zip(answers, correct_answers)
        if str(a).strip().upper() == str(c).strip().upper()
    )

    total = len(correct_answers)
    percentage = round((score / total) * 100, 1) if total > 0 else 0.0

    return {
        "score": score,
        "total": total,
        "percentage": percentage,
        "passed": percentage >= 60,
    }