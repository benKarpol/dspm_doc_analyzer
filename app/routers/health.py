"""Health endpoint."""

from fastapi import APIRouter, Depends

from app import __version__
from app.config import Settings, get_settings
from app.detectors import llm_status
from app.services import storage

router = APIRouter(tags=["Health"])


@router.get("/health", summary="Service, detector and storage status")
def health(settings: Settings = Depends(get_settings)):
    return {
        "status": "ok",
        "version": __version__,
        "detector": settings.detector,
        "ollama": llm_status(settings),
        "storage": storage.stats(settings),
        "retention_hours": settings.retention_hours,
        "auth_required": bool(settings.api_key),
    }
