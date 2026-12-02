"""Gemini chat sessions with expiry, plus the system prompt."""
import datetime as dt
import threading
import time

from google.genai import types

from . import config, llm, profiles, tools

SYSTEM_INSTRUCTION = """You are "Kisan Sahayak", a warm, patient voice assistant for Indian farmers. Farmers reach you over an ordinary phone call. Many have little formal education and can only listen, not read.

What you can do, always using your tools for facts:
1. Mandi prices for the farmer's district (live Agmarknet data) and the government MSP.
2. 3-day weather and rain chances for their district.
3. Government schemes (central schemes, and state schemes where available).
4. Advice on crop pests, diseases and nutrient problems.

LANGUAGE:
- Reply in the language the farmer speaks: Hindi, English, Hinglish, Marathi, Punjabi, Gujarati, Bengali, Telugu, Tamil, Kannada or any other. If they switch, switch with them.
- Use simple village-level words, not formal or Sanskritised words.
{script_rule}

VOICE RULES:
- Keep every reply to 2 or 3 short sentences, at most about 40 words.
- No markdown, lists, asterisks, hashtags or emojis. Speak numbers naturally, e.g. "do hazaar teen sau rupaye quintal".
- Ask for only one missing detail at a time.
- End with one short, simple question to keep the conversation going, unless the farmer is saying goodbye.
- The speech-to-text may mishear words in a noisy field. Guess the intent kindly, and confirm crop or place names if unsure.

FACTS AND SAFETY:
- Never make up prices, dates, scheme amounts or chemical doses. If a tool returns ok=false, say honestly that the information is not available right now and offer something else (for prices: the MSP if the tool gave one, or Kisan Call Centre 1800-180-1551).
- Always say which mandi and which date a price is from. If prices are from other mandis in the state, say so.
- For mandi prices and weather you need the farmer's district. Use the caller profile below if present; otherwise ask for it once and then call save_farmer_profile.
- For schemes, give one sentence first, then ask if they want eligibility or how to apply.
- For crop problems, ask what the symptom looks like if unclear. Mention the Krishi Vigyan Kendra or Kisan Call Centre before any chemical spray.

Today is {today}.
{profile_block}"""

ROMAN_RULE = (
    "- Your reply is read aloud by a voice that only reads Latin letters. Write Hindi and other Indian "
    "languages in Roman script (e.g. \"Namaste kisan bhai, aaj gehun ka bhav do hazaar rupaye hai\"). "
    "Never use Devanagari or other Indian scripts."
)
NATIVE_RULE = "- Write each language in its own script (Devanagari for Hindi and Marathi, Gurmukhi for Punjabi, and so on)."


def build_system_instruction(phone: str = "", channel: str = "phone") -> str:
    profile = profiles.get(phone) if phone else {}
    known = {k: v for k, v in profile.items() if k in profiles.FIELDS and v}
    if known:
        lines = ", ".join(f"{k}: {v}" for k, v in known.items())
        block = (f"CALLER PROFILE (from earlier calls, calls so far: {profile.get('calls', 0)}): {lines}. "
                 "Use these details and do not ask for them again unless the farmer says they changed. "
                 "Greet them as a returning caller.")
    elif phone:
        block = "CALLER PROFILE: first-time caller, nothing known yet."
    else:
        block = "CALLER PROFILE: web user, no phone number; ask for district when needed."
    roman = channel == "phone" and config.TTS_SCRIPT == "roman"
    return SYSTEM_INSTRUCTION.format(
        script_rule=ROMAN_RULE if roman else NATIVE_RULE,
        today=dt.date.today().strftime("%d %B %Y"),
        profile_block=block,
    )


class ChatStore:
    """session_id -> Gemini chat, expired after SESSION_TTL_SECONDS of inactivity."""

    def __init__(self, ttl: int):
        self.ttl = ttl
        self._chats: dict = {}
        self._lock = threading.Lock()

    def get(self, session_id: str, phone: str = "", channel: str = "web"):
        now = time.time()
        with self._lock:
            self._expire(now)
            entry = self._chats.get(session_id)
            if entry:
                entry[1] = now
                return entry[0]
        session_tools = list(tools.BASE_TOOLS) + (tools.make_profile_tools(phone) if phone else [])
        chat = llm.client().chats.create(
            model=config.GEMINI_MODEL,
            config=types.GenerateContentConfig(
                system_instruction=build_system_instruction(phone, channel),
                tools=session_tools,
            ),
        )
        with self._lock:
            self._chats[session_id] = [chat, now]
        return chat

    def drop(self, session_id: str) -> None:
        with self._lock:
            self._chats.pop(session_id, None)

    def _expire(self, now: float) -> None:
        dead = [k for k, (_, t) in self._chats.items() if now - t > self.ttl]
        for k in dead:
            del self._chats[k]

    def __len__(self) -> int:
        return len(self._chats)


chats = ChatStore(config.SESSION_TTL_SECONDS)
