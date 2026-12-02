"""Application factory.

    uvicorn krishi.main:app --reload

The phone pipeline needs a long-running server (WebSockets); see docs/deployment.md.
"""

import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

from krishi import __version__, config
from krishi.api import telephony, web
from krishi.telephony import call

log = logging.getLogger("krishi")


def _configure_logging() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def _warn_missing_config() -> None:
    required = {"GEMINI_API_KEY": config.GEMINI_API_KEY, "DATAGOV_API_KEY": config.DATAGOV_API_KEY}
    if config.STT_PROVIDER == "azure" or config.TTS_PROVIDER == "azure":
        required["AZURE_SPEECH_KEY"] = config.AZURE_SPEECH_KEY
    if config.STT_PROVIDER == "deepgram":
        required["DEEPGRAM_API_KEY"] = config.DEEPGRAM_API_KEY
    missing = [k for k, v in required.items() if not v]
    if missing:
        log.warning("Missing configuration: %s", ", ".join(missing))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _warn_missing_config()
    warmup = asyncio.create_task(call.prepare_fillers())
    yield
    warmup.cancel()


def create_app() -> FastAPI:
    _configure_logging()
    app = FastAPI(
        title="Krishi Mitra",
        version=__version__,
        description="Multilingual phone assistant for Indian farmers: mandi prices, weather, schemes, crop advice.",
        lifespan=lifespan,
    )
    app.include_router(web.router)
    app.include_router(telephony.router)
    return app


app = create_app()
