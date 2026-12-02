"""Environment-driven settings. Everything is read once at import time."""
import os

from dotenv import load_dotenv

load_dotenv()


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


# --- AI / speech providers ---
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-latest")
DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY", "")
DEEPGRAM_MODEL = os.getenv("DEEPGRAM_MODEL", "nova-3")
DEEPGRAM_LANGUAGE = os.getenv("DEEPGRAM_LANGUAGE", "multi")

# Microsoft Azure AI Speech (free F0 tier: 5 h/month real-time STT, 0.5M chars/month neural TTS).
AZURE_SPEECH_KEY = os.getenv("AZURE_SPEECH_KEY", "")
AZURE_SPEECH_REGION = os.getenv("AZURE_SPEECH_REGION", "centralindia")
# Languages the caller may speak (continuous language detection, max 10). Fewer = more accurate.
AZURE_LANGUAGES = [
    x.strip() for x in os.getenv("AZURE_LANGUAGES", "hi-IN,en-IN,mr-IN,gu-IN,pa-IN").split(",") if x.strip()
][:10]
# Optional voice overrides, e.g. "hi-IN=hi-IN-MadhurNeural,ta-IN=ta-IN-ValluvarNeural"
AZURE_VOICES = dict(
    pair.split("=", 1) for pair in os.getenv("AZURE_VOICES", "").split(",") if "=" in pair
)
AZURE_SILENCE_MS = _int("AZURE_SILENCE_MS", 800)

# Which providers to use. Default: Azure when a key is set, otherwise Deepgram / Silk.
STT_PROVIDER = (os.getenv("STT_PROVIDER") or ("azure" if AZURE_SPEECH_KEY else "deepgram")).strip().lower()
TTS_PROVIDER = (os.getenv("TTS_PROVIDER") or ("azure" if AZURE_SPEECH_KEY else "silk")).strip().lower()

SILK_ENDPOINT = os.getenv("SILK_ENDPOINT", "")
SILK_API_KEY = os.getenv("SILK_API_KEY", "")
SILK_VOICE_ID = os.getenv("SILK_VOICE_ID", "") or "muga"
SILK_SAMPLE_HZ = _int("SILK_SAMPLE_HZ", 24000)
# "roman": the TTS voice expects Hindi written in Latin script (Silk's Hindi voice does).
# "native": the TTS voice can read Devanagari / regional scripts directly.
# Azure voices read native scripts, so the default follows the TTS provider.
TTS_SCRIPT = (os.getenv("TTS_SCRIPT") or ("native" if TTS_PROVIDER == "azure" else "roman")).strip().lower()

# --- Data sources ---
DATAGOV_API_KEY = os.getenv("DATAGOV_API_KEY", "")

# --- Telephony ---
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "")
TWILIO_API_KEY = os.getenv("TWILIO_API_KEY", "")
TWILIO_API_SECRET = os.getenv("TWILIO_API_SECRET", "")
TWILIO_TWIML_APP_SID = os.getenv("TWILIO_TWIML_APP_SID", "")
TWILIO_PHONE_NUMBER = os.getenv("TWILIO_PHONE_NUMBER", "")
# Comma-separated E.164 numbers the outbound callback may dial. The first one is the default.
OUTBOUND_ALLOWED_NUMBERS = [
    n.strip() for n in os.getenv("OUTBOUND_ALLOWED_NUMBERS", "").split(",") if n.strip()
]
# Public hostname (no scheme) that Twilio reaches this server on, e.g. "krishi.example.com".
PUBLIC_HOST = (
    os.getenv("PUBLIC_HOST", "").replace("https://", "").replace("http://", "").rstrip("/")
)
# Check X-Twilio-Signature on webhooks and the media-stream handshake.
TWILIO_VALIDATE_SIGNATURE = _bool("TWILIO_VALIDATE_SIGNATURE", True)

# --- App security ---
# Shared secret required by /api/call/outbound and /api/voice/token (header X-Access-Code).
APP_ACCESS_CODE = os.getenv("APP_ACCESS_CODE", "")

# --- Storage ---
DB_PATH = os.getenv("DB_PATH", os.path.join(os.path.dirname(os.path.dirname(__file__)), "krishi.db"))

# --- Call behaviour ---
SESSION_TTL_SECONDS = _int("SESSION_TTL_SECONDS", 3600)
SILENCE_PROMPT_SECONDS = _int("SILENCE_PROMPT_SECONDS", 15)
SILENCE_HANGUP_SECONDS = _int("SILENCE_HANGUP_SECONDS", 45)
BARGE_IN_ENABLED = _bool("BARGE_IN_ENABLED", True)
# Interim words the caller must say while the bot talks before we stop the bot.
# Higher = fewer false interruptions from line echo / background noise.
BARGE_IN_MIN_WORDS = _int("BARGE_IN_MIN_WORDS", 2)
THINKING_FILLER_DELAY = float(os.getenv("THINKING_FILLER_DELAY", "1.5"))
