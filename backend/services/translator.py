# ============================================================
#   FILE: backend/services/translator.py
#   Handles text translation using deep-translator
# ============================================================

from deep_translator import GoogleTranslator

# ─────────────────────────────────────────────
#  SUPPORTED LANGUAGES
# ─────────────────────────────────────────────
SUPPORTED_LANGUAGES = {
    "en": "English",   "hi": "Hindi",     "ta": "Tamil",
    "te": "Telugu",    "bn": "Bengali",   "mr": "Marathi",
    "gu": "Gujarati",  "kn": "Kannada",   "ml": "Malayalam",
    "pa": "Punjabi",   "ur": "Urdu",      "or": "Odia",
}

# ─────────────────────────────────────────────
#  TRANSLATE TEXT
# ─────────────────────────────────────────────
def translate_text(text: str, target_lang: str = "hi",
                   source_lang: str = "auto") -> dict:
    """
    Translate text to target language.
    Returns dict with original, translated text and metadata.
    """
    if not text or not text.strip():
        return {
            "original":   text,
            "translated": text,
            "language":   target_lang,
            "success":    False,
            "error":      "Text is empty",
        }

    try:
        translated = GoogleTranslator(
            source=source_lang,
            target=target_lang,
        ).translate(text)

        return {
            "original":   text,
            "translated": translated,
            "language":   target_lang,
            "success":    True,
        }
    except Exception as e:
        print(f"[translator] Translation error: {e}")
        return {
            "original":   text,
            "translated": text,       # fallback to original
            "language":   target_lang,
            "success":    False,
            "error":      str(e),
        }

# ─────────────────────────────────────────────
#  TRANSLATE AI ANSWER
#  Used internally: translate English AI answer → student's language
# ─────────────────────────────────────────────
def translate_answer(answer: str, target_lang: str) -> str:
    """Translate an answer to target language. Returns original if fails."""
    if target_lang == "en":
        return answer
    result = translate_text(answer, target_lang=target_lang, source_lang="en")
    return result["translated"] if result["success"] else answer

# ─────────────────────────────────────────────
#  GET ALL SUPPORTED LANGUAGES
# ─────────────────────────────────────────────
def get_supported_languages() -> list:
    return [{"code": code, "name": name}
            for code, name in SUPPORTED_LANGUAGES.items()]