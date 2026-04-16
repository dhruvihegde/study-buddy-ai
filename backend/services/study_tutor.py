# ============================================================
#   AI Study Tutor — multi-provider answers (always tries hard)
#   Order: Gemini → Groq → OpenAI-compatible → Ollama → Wikipedia + DuckDuckGo
# ============================================================

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

from services.ai_engine import ask_gemini, build_study_prompt, LANGUAGE_NAMES

_HTTP_TIMEOUT = 75
_HTTP_HEADERS = {
    "User-Agent": "StudyBuddy/1.0 (educational; https://github.com/)",
    "Accept": "application/json",
}

# Wikipedia language codes we support (subdomain)
_WIKI_LANGS = frozenset(
    {"en", "hi", "ta", "te", "bn", "mr", "gu", "kn", "ml", "ur", "pa", "or"}
)


def _wiki_lang(code: str) -> str:
    c = (code or "en").lower().split("-")[0]
    return c if c in _WIKI_LANGS else "en"


def _is_bad_llm_response(text: Optional[str]) -> bool:
    if text is None:
        return True
    s = str(text).strip()
    if len(s) < 4:
        return True
    if s.startswith("AI Error:"):
        return True
    if "No working Gemini model" in s:
        return True
    if "AI returned an empty response" in s:
        return True
    # Let the next provider try when Gemini hits quota / overload
    low = s.lower()
    if "free quota is used up" in low or "resource_exhausted" in low:
        return True
    if "temporarily busy" in low and "quota" in low:
        return True
    return False


def _http_json(
    url: str,
    data: Optional[bytes] = None,
    headers: Optional[dict] = None,
    method: str = "GET",
) -> Optional[dict]:
    h = {**_HTTP_HEADERS, **(headers or {})}
    try:
        req = urllib.request.Request(url, data=data, method=method, headers=h)
        with urllib.request.urlopen(req, timeout=_HTTP_TIMEOUT) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw)
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as e:
        print(f"[study_tutor] HTTP {method} {url[:80]}… → {e}")
        return None


def _groq_chat(prompt: str) -> Optional[str]:
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        return None
    # Default: widely available on Groq free tier (override with GROQ_MODEL in .env)
    model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip()
    url = "https://api.groq.com/openai/v1/chat/completions"
    body = json.dumps(
        {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.65,
            "max_tokens": 2048,
        }
    ).encode("utf-8")
    data = _http_json(
        url,
        data=body,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    if not data:
        return None
    try:
        return str(data["choices"][0]["message"]["content"]).strip()
    except (KeyError, IndexError, TypeError):
        return None


def _openai_compatible_chat(prompt: str) -> Optional[str]:
    key = os.getenv("OPENAI_API_KEY", "").strip()
    if not key:
        return None
    base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()
    url = f"{base}/chat/completions"
    body = json.dumps(
        {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.65,
            "max_tokens": 2048,
        }
    ).encode("utf-8")
    data = _http_json(
        url,
        data=body,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    if not data:
        return None
    try:
        return str(data["choices"][0]["message"]["content"]).strip()
    except (KeyError, IndexError, TypeError):
        return None


def _ollama_chat(prompt: str) -> Optional[str]:
    model = os.getenv("OLLAMA_MODEL", "").strip()
    if not model:
        return None
    host = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
    url = f"{host}/api/chat"
    body = json.dumps(
        {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
        }
    ).encode("utf-8")
    data = _http_json(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    if not data:
        return None
    try:
        msg = data.get("message") or {}
        return str(msg.get("content", "")).strip()
    except (TypeError, AttributeError):
        return None


def _wikipedia_search_title(query: str, lang: str) -> Optional[str]:
    q = urllib.parse.quote(query[:200])
    api = (
        f"https://{lang}.wikipedia.org/w/api.php?"
        f"action=query&list=search&srsearch={q}&format=json&srlimit=1&srnamespace=0"
    )
    data = _http_json(api)
    if not data:
        return None
    try:
        hits = data["query"]["search"]
        if not hits:
            return None
        return hits[0]["title"]
    except (KeyError, IndexError, TypeError):
        return None


def _wikipedia_summary(title: str, lang: str) -> Optional[str]:
    safe = title.replace(" ", "_")
    safe = urllib.parse.quote(safe, safe="")
    url = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{safe}"
    data = _http_json(url)
    if not data:
        return None
    extract = data.get("extract")
    if not extract or data.get("type") == "disambiguation":
        return None
    return str(extract).strip()


def _wikipedia_best_effort(question: str, language: str) -> Optional[str]:
    lang = _wiki_lang(language)
    title = _wikipedia_search_title(question, lang)
    if not title and lang != "en":
        title = _wikipedia_search_title(question, "en")
        lang = "en"
    if not title:
        return None
    summary = _wikipedia_summary(title, lang)
    if not summary and lang != "en":
        summary = _wikipedia_summary(title, "en")
    if not summary:
        return None
    return f"({title})\n\n{summary[:2800]}"


def _duckduckgo_instant(question: str) -> Optional[str]:
    q = urllib.parse.quote(question[:240])
    url = f"https://api.duckduckgo.com/?q={q}&format=json&no_html=1&skip_disambig=1"
    data = _http_json(url)
    if not data:
        return None
    abstract = (data.get("AbstractText") or "").strip()
    if abstract:
        src = (data.get("AbstractURL") or "").strip()
        if src:
            return f"{abstract}\n\nSource: {src}"
        return abstract
    # Related topics (first with text)
    for rt in data.get("RelatedTopics") or []:
        if isinstance(rt, dict) and rt.get("Text"):
            return str(rt["Text"]).strip()[:2000]
    return None


def complete_llm_prompt(prompt: str) -> str:
    """
    LLMs only (no Wikipedia). Order matters for speed and quotas:
    Groq / OpenAI / Ollama first — they do not block minutes on Gemini 429.
    Gemini last (free tier quota exhaustion is common).
    """
    p = (prompt or "").strip()
    if not p:
        return ""

    groq_out = _groq_chat(p)
    if not _is_bad_llm_response(groq_out):
        print("[llm] via Groq")
        return groq_out.strip()

    openai_out = _openai_compatible_chat(p)
    if not _is_bad_llm_response(openai_out):
        print("[llm] via OpenAI-compatible")
        return openai_out.strip()

    ollama_out = _ollama_chat(p)
    if not _is_bad_llm_response(ollama_out):
        print("[llm] via Ollama")
        return ollama_out.strip()

    gemini_out = ask_gemini(p)
    if not _is_bad_llm_response(gemini_out):
        print("[llm] via Gemini")
        return gemini_out.strip()

    return ""


def topic_summary_fallback(
    topic: str,
    subject: str,
    student_class: int,
    language: str,
) -> str:
    """Short summary from Wikipedia when no LLM is available."""
    t = (topic or "").strip()
    if not t:
        return "No topic given."
    wiki = _wikipedia_best_effort(t, language)
    if wiki:
        return _wrap_knowledge_fallback(
            wiki,
            subject=subject or "General",
            student_class=student_class,
            language=language,
        )
    ddg = _duckduckgo_instant(t)
    if ddg:
        return _wrap_knowledge_fallback(
            ddg,
            subject=subject or "General",
            student_class=student_class,
            language=language,
        )
    return (
        f"No summary found for “{t}”. Try a shorter topic name, check your internet, "
        "or add GROQ_API_KEY / GEMINI_API_KEY in backend/.env."
    )


def _wrap_knowledge_fallback(
    body: str,
    *,
    subject: str,
    student_class: int,
    language: str,
) -> str:
    lang_name = LANGUAGE_NAMES.get(language, "English")
    return (
        f"Here is a clear summary for Class {student_class} ({subject}). "
        f"It is based on Wikipedia / DuckDuckGo reference data. "
        f"(Target language for your app: {lang_name}.)\n\n"
        f"{body.strip()[:3200]}\n\n"
        "Tip: If this is not in your preferred language, use the Translate button on the page.\n"
        "Keep learning — you are doing great!"
    )


def answer_study_question(
    question: str,
    subject: str,
    student_class: int,
    language: str,
) -> str:
    """
    Produce a study answer using the first working provider, then public knowledge APIs.
    """
    q = (question or "").strip()
    if not q:
        return "Please type a question first."

    prompt = build_study_prompt(
        question=q,
        subject=subject or "General",
        student_class=student_class,
        language=language,
    )

    llm_out = complete_llm_prompt(prompt)
    if llm_out:
        print("[study_tutor] answer via LLM chain")
        return llm_out

    # No LLM — use free knowledge APIs (no API key)
    wiki = _wikipedia_best_effort(q, language)
    ddg = _duckduckgo_instant(q)
    parts = []
    if wiki:
        parts.append(wiki)
    if ddg and ddg not in (wiki or ""):
        parts.append(ddg)
    if parts:
        print("[study_tutor] answer via Wikipedia/DuckDuckGo fallback")
        return _wrap_knowledge_fallback(
            "\n\n---\n\n".join(parts),
            subject=subject or "General",
            student_class=student_class,
            language=language,
        )

    return (
        "I could not reach any AI service or online knowledge source.\n\n"
        "Please check your internet connection. For full AI answers, add **one** of these to `backend/.env` "
        "(all have free tiers):\n"
        "• `GEMINI_API_KEY` — https://aistudio.google.com/apikey\n"
        "• `GROQ_API_KEY` — https://console.groq.com/keys\n"
        "• `OPENAI_API_KEY` — https://platform.openai.com/api-keys\n"
        "Or run **Ollama** locally and set `OLLAMA_MODEL=llama3.2`.\n\n"
        "Then restart the backend and try again."
    )