"""Compatibility entry point (`uvicorn app:app`, Vercel). The app lives in krishi.main."""

from krishi.main import app

__all__ = ["app"]
