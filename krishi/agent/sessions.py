"""Gemini chat sessions, one per call or web session, expired after inactivity."""

import threading
import time

from google.genai import types

from krishi import config
from krishi.agent import llm, tools
from krishi.agent.prompts import build_system_instruction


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
