"""Shared Gemini client."""

from functools import lru_cache

from google import genai

from krishi import config


@lru_cache(maxsize=1)
def client() -> genai.Client:
    return genai.Client(api_key=config.GEMINI_API_KEY or None)
