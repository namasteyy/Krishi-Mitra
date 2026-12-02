import os
import sys

# Deterministic config for tests: no real keys, no network.
for key in (
    "GEMINI_API_KEY",
    "DEEPGRAM_API_KEY",
    "DATAGOV_API_KEY",
    "SILK_ENDPOINT",
    "SILK_API_KEY",
    "TWILIO_ACCOUNT_SID",
    "TWILIO_AUTH_TOKEN",
    "TWILIO_PHONE_NUMBER",
    "PUBLIC_HOST",
):
    os.environ[key] = ""
os.environ["GEMINI_API_KEY"] = "test-key"
os.environ["APP_ACCESS_CODE"] = "secret-code"
os.environ["OUTBOUND_ALLOWED_NUMBERS"] = "+910000000001"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
