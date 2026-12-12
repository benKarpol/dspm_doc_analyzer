"""FastAPI application entry point."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.config import get_settings
from app.routers import health, redact
from app.services import storage

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("pdf-redactor")


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    removed = storage.purge_expired(settings)
    log.info("detector=%s model=%s storage=%s expired_removed=%d",
             settings.detector, settings.ollama_model, settings.storage_path, removed)
    yield


app = FastAPI(
    title="PDF Redactor",
    version=__version__,
    description="Detect and permanently remove sensitive data from PDFs using validated patterns "
                "and an optional local LLM (Ollama).",
    lifespan=lifespan,
)

_origins = get_settings().cors_origins
if _origins:
    app.add_middleware(CORSMiddleware, allow_origins=list(_origins), allow_methods=["*"], allow_headers=["*"])

app.include_router(health.router)
app.include_router(redact.router)

UI_DIR = Path(__file__).parent / "static"
app.mount("/ui", StaticFiles(directory=UI_DIR, html=True), name="ui")


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/ui/")
