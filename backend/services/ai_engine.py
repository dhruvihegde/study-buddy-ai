# ============================================================
#   FILE: backend/services/ai_engine.py
#   Handles all Gemini AI calls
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

from google import genai
import os
import re
from dotenv import load_dotenv

load_dotenv(override=True)

# ─────────────────────────────────────────────
#  GEMINI CLIENT
# ─────────────────────────────────────────────
GEMINI_API_KEY = (os.getenv("GEMINI_API_KEY", "") or "").strip()
gemini_client = None
if GEMINI_API_KEY:
    try:
        gemini_client = genai.Client(api_key=GEMINI_API_KEY)
    except Exception as _e:
        print(f"[warn] Gemini client could not start: {_e}")
else:
    print("[warn] GEMINI_API_KEY not set — AI Tutor will use other providers or Wikipedia.")

# Primary model + fallbacks (comma-separated in .env).
# v1beta expects versioned IDs, e.g. gemini-2.0-flash-001 (not bare gemini-1.5-flash).
# See: https://ai.google.dev/gemini-api/docs/models
_DEFAULT_PRIMARY = "gemini-2.0-flash-001"
_DEFAULT_FALLBACKS = "gemini-1.5-flash-002,gemini-1.5-flash-8b-001,gemini-2.0-flash"

# Map old / short names from docs or .env to API resource IDs
_MODEL_ALIASES = {
    "gemini-2.0-flash": "gemini-2.0-flash-001",
    "gemini-1.5-flash": "gemini-1.5-flash-002",
    "gemini-1.5-flash-latest": "gemini-1.5-flash-002",
    "gemini-1.5-flash-8b": "gemini-1.5-flash-8b-001",
    "gemini-1.5-pro": "gemini-1.5-pro-002",
}


def _resolve_model_id(name: str) -> str:
    n = (name or "").strip()
    if not n:
        return _DEFAULT_PRIMARY
    key = n.lower()
    return _MODEL_ALIASES.get(key, n)


def _gemini_model_chain():
    primary = _resolve_model_id(os.getenv("GEMINI_MODEL", _DEFAULT_PRIMARY))
    raw = os.getenv("GEMINI_FALLBACK_MODELS", _DEFAULT_FALLBACKS)
    fallbacks = [_resolve_model_id(m) for m in raw.split(",") if m.strip()]
    seen, chain = set(), []
    for m in [primary] + fallbacks:
        if m not in seen:
            seen.add(m)
            chain.append(m)
    return chain


def _is_rate_limit_error(err: Exception) -> bool:
    s = str(err).upper()
    return "429" in s or "RESOURCE_EXHAUSTED" in s or "QUOTA" in s and "EXCEED" in s


def _is_model_not_found(err: Exception) -> bool:
    s = str(err).upper()
    return "404" in s or "NOT_FOUND" in s or "NOT FOUND" in s or "IS NOT FOUND" in s


def _retry_delay_seconds(err: Exception) -> float:
    """Capped low so quiz/tutor batches do not block for minutes on 429."""
    m = re.search(r"retry in ([0-9]+(?:\.[0-9]+)?)\s*s", str(err), re.I)
    if m:
        return min(float(m.group(1)), 3.0)
    m2 = re.search(r"retryDelay['\"]?\s*:\s*['\"]?(\d+)s", str(err), re.I)
    if m2:
        return min(float(m2.group(1)), 3.0)
    return 2.0


def _quota_friendly_message() -> str:
    return (
        "The AI service is temporarily busy or your free quota is used up for today. "
        "Please wait a minute and try again, or set GEMINI_MODEL in .env to a versioned model "
        "(e.g. gemini-1.5-flash-002). Limits: "
        "https://ai.google.dev/gemini-api/docs/rate-limits"
    )

# ─────────────────────────────────────────────
#  LANGUAGE MAP
# ─────────────────────────────────────────────
LANGUAGE_NAMES = {
    "en": "English",  "hi": "Hindi",     "ta": "Tamil",
    "te": "Telugu",   "bn": "Bengali",   "mr": "Marathi",
    "gu": "Gujarati", "kn": "Kannada",   "ml": "Malayalam",
    "pa": "Punjabi",  "ur": "Urdu",      "or": "Odia",
}

# ─────────────────────────────────────────────
#  CORE: ASK GEMINI
# ─────────────────────────────────────────────
def ask_gemini(prompt: str) -> str:
    """Call Gemini; tries fallback models. On 429: no long waits (fail fast to next model)."""
    if not GEMINI_API_KEY or gemini_client is None:
        return ""
    chain = _gemini_model_chain()
    last_error: Exception | None = None

    for mi, model in enumerate(chain):
        try:
            response = gemini_client.models.generate_content(
                model=model,
                contents=prompt,
            )
            text = response.text if response is not None else None
            if not text or not str(text).strip():
                return (
                    "AI returned an empty response. Please try again or shorten your question."
                )
            if mi > 0:
                print(f"[gemini] ok using fallback model: {model}")
            return str(text).strip()
        except Exception as e:
            last_error = e
            if _is_model_not_found(e):
                print(f"[gemini] model not found / unsupported: {model} — trying next")
                continue
            if _is_rate_limit_error(e):
                print(
                    f"[gemini] rate limit on {model} (skipping wait; try Groq/OpenAI or another model): "
                    f"{str(e)[:120]}..."
                )
                continue
            print(f"[gemini] error ({model}): {e}")
            return f"AI Error: {str(e)}"

    if last_error and _is_rate_limit_error(last_error):
        return _quota_friendly_message()
    if last_error and _is_model_not_found(last_error):
        return (
            "No working Gemini model was found for your API key. "
            "Update GEMINI_MODEL in .env to a current ID from "
            "https://ai.google.dev/gemini-api/docs/models (e.g. gemini-2.0-flash-001)."
        )
    return f"AI Error: {last_error}" if last_error else _quota_friendly_message()

# ─────────────────────────────────────────────
#  STUDY QUESTION PROMPT
# ─────────────────────────────────────────────
def build_study_prompt(question: str, subject: str,
                        student_class: int, language: str) -> str:
    """Build a prompt for answering a student's study question."""
    lang_name = LANGUAGE_NAMES.get(language, "English")
    return f"""
You are a friendly and patient AI study buddy for a Class {student_class} student in rural India.
The student is studying: {subject}
Their question is: {question}

Instructions:
- Answer ONLY in {lang_name} language.
- Use very simple words suitable for Class {student_class}.
- Keep the explanation clear and under 150 words.
- For Math problems, show step-by-step solution.
- End with one short encouraging sentence.
- Do NOT use technical jargon.
"""

# ─────────────────────────────────────────────
#  QUIZ PROMPT
# ─────────────────────────────────────────────
def build_quiz_prompt(subject: str, topic: str, num_questions: int,
                       difficulty: str, student_class: int, language: str) -> str:
    """Build a prompt to generate MCQ quiz questions as JSON."""
    lang_name = LANGUAGE_NAMES.get(language, "English")
    return (
        f"Generate exactly {num_questions} multiple choice quiz questions "
        f"for a Class {student_class} student.\n"
        f"Subject: {subject}, Topic: {topic}, "
        f"Difficulty: {difficulty}, Language: {lang_name}\n\n"
        f"Rules:\n"
        f"- Produce exactly {num_questions} questions.\n"
        f"- Each item MUST include: question, option_a, option_b, option_c, option_d, "
        f'correct_answer (single letter A/B/C/D only), explanation.\n'
        f"- Write questions and explanations in {lang_name}.\n"
        f"- Output ONLY a raw JSON array (starts with [ ends with ]). "
        f"No markdown fences, no commentary before or after.\n\n"
        f'Example shape: [{{"question":"...","option_a":"...","option_b":"...",'
        f'"option_c":"...","option_d":"...","correct_answer":"B","explanation":"..."}}]'
    )

# ─────────────────────────────────────────────
#  TOPIC SUMMARY GENERATOR
# ─────────────────────────────────────────────
def generate_topic_summary(topic: str, subject: str,
                             student_class: int, language: str) -> str:
    """Generate a short summary of any topic for a student."""
    lang_name = LANGUAGE_NAMES.get(language, "English")
    prompt = f"""
Write a very simple summary of the topic "{topic}" from {subject}
for a Class {student_class} student in rural India.
- Write in {lang_name} only
- Maximum 100 words
- Use bullet points
- Very simple language
"""
    # Lazy import avoids circular dependency with study_tutor
    from services.study_tutor import complete_llm_prompt, topic_summary_fallback

    text = complete_llm_prompt(prompt)
    if text and len(text.strip()) > 20:
        return text.strip()
    return topic_summary_fallback(topic, subject, student_class, language)