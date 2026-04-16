# ============================================================
#   FILE: backend/services/speech.py
#   Text-to-Speech (TTS) using gTTS
#   Note: SpeechRecognition (STT) removed — not used in project
# ============================================================

from gtts import gTTS
import base64
import io

# ─────────────────────────────────────────────
#  GTTS LANGUAGE CODE MAP
#  Some gTTS codes differ from our internal codes
# ─────────────────────────────────────────────
GTTS_LANG_MAP = {
    "en": "en",
    "hi": "hi",
    "ta": "ta",
    "te": "te",
    "bn": "bn",
    "mr": "mr",
    "gu": "gu",
    "kn": "kn",
    "ml": "ml",
    "pa": "pa",
    "ur": "ur",
    "or": "en",   # Odia not supported by gTTS → fallback English
}

# ─────────────────────────────────────────────
#  TEXT TO SPEECH
# ─────────────────────────────────────────────
def text_to_speech(text: str, language: str = "en") -> dict:
    """
    Convert text to speech audio.
    Returns dict with base64-encoded MP3 string.
    """
    if not text or not text.strip():
        return {"audio_base64": None, "success": False, "error": "Text is empty"}

    lang = GTTS_LANG_MAP.get(language, "en")

    try:
        tts          = gTTS(text=text, lang=lang, slow=False)
        audio_buffer = io.BytesIO()
        tts.write_to_fp(audio_buffer)
        audio_buffer.seek(0)
        audio_base64 = base64.b64encode(audio_buffer.read()).decode("utf-8")

        return {
            "audio_base64": audio_base64,
            "format":       "mp3",
            "language":     lang,
            "success":      True,
        }
    except Exception as e:
        print(f"[speech] TTS error: {e}")
        return {
            "audio_base64": None,
            "success":      False,
            "error":        str(e),
        }

# ─────────────────────────────────────────────
#  SUPPORTED TTS LANGUAGES
# ─────────────────────────────────────────────
TTS_SUPPORTED = {
    "en": "English",   "hi": "Hindi",     "ta": "Tamil",
    "te": "Telugu",    "bn": "Bengali",   "mr": "Marathi",
    "gu": "Gujarati",  "kn": "Kannada",   "ml": "Malayalam",
    "pa": "Punjabi",   "ur": "Urdu",
}

def get_tts_languages() -> list:
    return [{"code": code, "name": name} for code, name in TTS_SUPPORTED.items()]